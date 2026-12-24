"""The STP macro workbook's function 5 (vba/Platforms.bas: check platform workings) against the app's own
(cwn_compare.workings_check): each run on the same files, and the summary and every finding with the platform cell
it marks compared, so the VBA copy of a rule cannot drift from the app's.

    python packaging/macro_check_fn5.py WORKINGS.xlsx [WORKINGS.xlsx ...] [--out FOLDER]

The macros run in LibreOffice (packaging/macro_check.py), the PC having no Excel: a pass shows the macros' rules
match the app's, not that Excel runs them (that is the owner's test on the work PC). Real files give counts only;
the outputs stay in --out (default: a temporary folder, removed after). Exit code 0 when the two agree on every
file, 1 when not, 2 when LibreOffice is missing."""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from typing import TYPE_CHECKING, List, Optional, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _p in (ROOT, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from macro_check import available, run_vba  # noqa: E402

if TYPE_CHECKING:
    from cwn_compare import workings_check


def _app_findings(app: workings_check.Checked) -> List[Tuple[str, ...]]:
    """The app's findings, as the macro's PlatformsLastFindings gives them: its Platform Checks rows, each with the
    tab and row of the platform cell it marked ('' where that cell has no note of it). The cell comes from the
    finding's own day and row: a headcode that runs on several days has the same note on each."""
    import openpyxl
    from cwn_compare.model import parse_workbook
    from cwn_compare.workings_berthing import day_tabs
    wb = openpyxl.load_workbook(app.path)
    rows = [tuple("" if v is None else str(v) for v in row[:7])
            for row in wb["Platform Checks"].iter_rows(min_row=4, values_only=True) if row[0] and row[3]]
    tabs = day_tabs(parse_workbook(wb))
    out: List[Tuple[str, ...]] = []
    for r, f in zip(rows, app.findings, strict=True):
        sm = tabs[f.day]
        note = wb[sm.title].cell(f.row, sm.cols["plat"]).comment
        marked = note is not None and f"{r[3]}: {r[6]}" in note.text.strip().splitlines()
        out.append(r + ((sm.title, str(f.row)) if marked else ("", "")))
    return out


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
                                        ("Platforms", "PlatformsLastFindings", [])], folder)
    diffs: List[str] = []
    first = str(said[1]).split("\n")[0]
    if first != app.summary:
        diffs.append(f"summary: app '{app.summary}', macro '{first}'")
    nothing = [[x for x in lines if x.startswith("Nothing was checked")]
               for lines in (app.unchecked, str(said[1]).split("\n"))]
    if nothing[0] != nothing[1]:
        diffs.append(f"nothing checked: app {nothing[0]}, macro {nothing[1]}")
    mine = [tuple(x.split("\t")) for x in str(said[2] or "").splitlines() if x]
    theirs = _app_findings(app)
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
