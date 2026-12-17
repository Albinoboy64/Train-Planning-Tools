"""The STP macro workbook's functions against the app's own (the STP macro plan's macro check): each function run
by the macro and by the app on the same files, and what each found compared, so the VBA copy of a rule cannot
drift from the app's.

    python packaging/macro_check.py WORKINGS.xlsx [WORKINGS.xlsx ...] [--out FOLDER]

Today it checks the platform workings check (vba/Platforms.bas against cwn_compare.workings_check): the summary,
and every finding with the platform cell it marks. It runs the macros in LibreOffice
(packaging/lo_vba.py), the PC having no Excel: a pass shows the macros' rules match the app's, not that Excel runs
them (that is the owner's test on the work PC). Real files give counts only; the outputs stay in --out (default: a
temporary folder, removed after). Exit code 0 when the two agree on every file, 1 when not, 2 when LibreOffice is
missing."""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from typing import Dict, List, Optional, Sequence, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
LO_PYTHON = r"C:\Program Files\LibreOffice\program\python.exe"
HERE = os.path.dirname(os.path.abspath(__file__))


def available() -> bool:
    return os.path.isfile(LO_PYTHON)


def run_vba(modules: Sequence[str], calls: Sequence[Tuple[str, str, Sequence]], folder: str,
            convert: Sequence[str] = (), timeout: float = 600) -> List:
    """The calls' results, run in LibreOffice with `modules` loaded (lo_vba.py); RuntimeError when it fails."""
    job = os.path.join(folder, "job.json")
    with open(job, "w", encoding="utf-8") as fh:
        json.dump({"modules": list(modules), "calls": [list(c) for c in calls], "convert": list(convert),
                   "profile": os.path.join(folder, "lo-profile")}, fh)
    done = subprocess.run([LO_PYTHON, os.path.join(HERE, "lo_vba.py"), job], capture_output=True, text=True,
                          timeout=timeout)
    lines = [x for x in done.stdout.splitlines() if x.startswith("{")]
    if not lines:
        raise RuntimeError(f"LibreOffice gave no result: {done.stderr.strip()[-500:]}")
    got = json.loads(lines[-1])
    if got["error"]:
        raise RuntimeError(got["error"])
    return got["results"]


def _app_findings(path: str) -> List[Tuple[str, ...]]:
    """The app's findings, as the macro's LastFindings gives them: its Platform Checks rows, each with the tab and
    row of the platform cell it marked (the cell whose note starts with the finding)."""
    import openpyxl
    wb = openpyxl.load_workbook(path)
    rows = [tuple("" if v is None else str(v) for v in row[:7])
            for row in wb["Platform Checks"].iter_rows(min_row=4, values_only=True) if row[0] and row[3]]
    notes: Dict[str, Tuple[str, str]] = {}
    for sheet in wb.worksheets:
        for row in sheet.iter_rows():
            for c in row:
                if c.comment is not None:
                    for line in c.comment.text.strip().splitlines():
                        notes.setdefault(line, (sheet.title, str(c.row)))
    return [r + notes.get(f"{r[3]}: {r[6]}", ("", "")) for r in rows]


def check_workings(path: str, folder: str) -> List[str]:
    """The differences between the app's and the macro's platform workings check of one file ([] when none): the
    summary, and each finding with the cell it marks. LibreOffice's VBA support does not name sheets or keep notes
    in the copy it saves, so the copy itself is Excel's to check (the owner's test on the work PC)."""
    from cwn_compare import __version__, workings_check
    from rstools import stpmacro
    os.makedirs(folder, exist_ok=True)
    app = workings_check.run(path, folder)
    made = os.path.join(folder, "macro copy.xlsx")
    said = run_vba(stpmacro.modules(), [("Front", "SetUp", [__version__, stpmacro.write_data(folder)]),
                                        ("Platforms", "CheckWorkings", [os.path.abspath(path), made]),
                                        ("Platforms", "LastFindings", [])], folder)
    diffs: List[str] = []
    first = str(said[1]).split("\n")[0]
    if first != app.summary:
        diffs.append(f"summary: app '{app.summary}', macro '{first}'")
    mine = [tuple(x.split("\t")) for x in str(said[2] or "").splitlines() if x]
    theirs = _app_findings(app.path)
    for i in range(max(len(mine), len(theirs))):
        a = theirs[i] if i < len(theirs) else None
        m = mine[i] if i < len(mine) else None
        if a != m:
            diffs.append(f"finding {i + 1}: app {a}, macro {m}")
    return diffs


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("workings", nargs="+", help="platform workings to check with both")
    ap.add_argument("--out", default="", help="keep the outputs in this folder (outside the repository)")
    a = ap.parse_args(argv)
    if not available():
        print("LibreOffice is not installed here, so the macros cannot be run.")
        return 2
    folder = a.out or tempfile.mkdtemp(prefix="tpt-macro-check-")
    bad = 0
    try:
        for i, path in enumerate(a.workings, start=1):
            diffs = check_workings(path, os.path.join(folder, str(i)))
            print(f"File {i}: " + ("the app and the macro agree" if not diffs else f"{len(diffs)} differences"))
            for d in diffs[:20]:
                print("  " + d)
            bad += bool(diffs)
    finally:
        if not a.out:
            shutil.rmtree(folder, ignore_errors=True)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
