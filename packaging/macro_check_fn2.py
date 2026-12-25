"""The STP macro workbook's function 2 (berthing arrangements on platform workings, vba/Berthing.bas) against the
app's own (cwn_compare.workings_berthing.add_berthing): both run on the same workings and STP XML, and what each
wrote compared.

    python packaging/macro_check_fn2.py WORKINGS.xlsx [--xml PLAN.xml] [--out FOLDER]

Compared: the summary, every line of each day tab's berthing section (its row, columns, label and text, read back
from the app's saved copy and as the macro reports writing it), and the lines to check (the app's log lines that
start CHECK:, Note: or DIFFERENT:). The macros run in LibreOffice (packaging/lo_vba.py, as packaging/macro_check.py
runs them); LibreOffice's own saved copy is not compared, as it drops sheet names and notes. Real files give counts
only; the outputs stay in --out (default: a temporary folder, removed after)."""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from typing import List, Optional, Sequence, Tuple

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for _p in (ROOT, os.path.join(ROOT, "packaging")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import macro_check  # noqa: E402

KEPT = ("CHECK:", "Note:", "DIFFERENT:")
# the app's note of which date split's diagrams were used: the macro leaves it out (the owner's choice, 25 Dec 2026)
APP_ONLY = "Note: The timetable has date splits: "


def modules() -> List[str]:
    """Every module the workbook is made with (stpmacro.modules), as Excel compiles them all."""
    from rstools import stpmacro
    return stpmacro.modules()


def _app_sections(path: str) -> List[Tuple[str, ...]]:
    """Each day tab's section lines in a saved copy: (tab, row, label column, label, text column, text, note), the
    text as its cell has it (the app's reader takes out the second space between two units)."""
    import openpyxl
    from cwn_compare.model import parse_workbook
    from cwn_compare.workings_berthing import day_tabs
    wb = openpyxl.load_workbook(path)
    model = parse_workbook(wb)
    out: List[Tuple[str, ...]] = []
    for day in sorted(day_tabs(model), key=lambda d: list(model.sheets).index(day_tabs(model)[d].key)):
        sm = day_tabs(model)[day]
        for e in sm.footer:
            if e["label"].endswith("Berthing Arrangements:-"):
                continue
            cell = wb[sm.title].cell(e["r"], e["col"])
            noted = cell.comment.text if cell.comment else ""
            out.append((sm.title.strip(), str(e["r"]), str(e["lcol"]), e["label"], str(e["col"]),
                        str(cell.value or ""), noted))
    return out


def check(workings: str, folder: str, xml: str = "") -> List[str]:
    """The differences between the app's and the macro's berthing arrangements for one workings file ([] when
    none)."""
    return check_many([(workings, xml)], folder)[0]


def check_many(jobs: Sequence[Tuple[str, str]], folder: str) -> List[List[str]]:
    """check() for each (workings, XML or '') in one LibreOffice run (each job in its own numbered folder)."""
    calls = []
    for i, (workings, xml) in enumerate(jobs, start=1):
        sub = os.path.join(folder, str(i))
        os.makedirs(sub, exist_ok=True)
        calls += [("Berthing", "BerthingFor", [os.path.abspath(workings), os.path.abspath(xml) if xml else "",
                                               os.path.join(sub, "macro copy.xlsx")]),
                  ("Berthing", "BerthingLastSections", []), ("Berthing", "BerthingLastLog", [])]
    os.makedirs(folder, exist_ok=True)
    got = macro_check.run_vba(modules(), calls, folder)
    return [_compare(workings, xml, os.path.join(folder, str(i)), got[3 * i - 3:3 * i])
            for i, (workings, xml) in enumerate(jobs, start=1)]


def _compare(workings: str, xml: str, folder: str, got: List) -> List[str]:
    """The app's berthing arrangements for one file against the macro's answers (BerthingFor's, BerthingLastSections',
    BerthingLastLog's)."""
    from cwn_compare import workings_berthing
    said: List[str] = []
    diffs: List[str] = []
    try:
        app = workings_berthing.add_berthing(workings, [xml] if xml else [], folder, "app copy", said.append)
    except workings_berthing.WorkingsError as exc:              # the macro must refuse it in the same words
        if str(got[0] or "") != str(exc):
            diffs.append(f"refused: app '{exc}', macro '{got[0]}'")
        return diffs
    app_log = [x for x in said if x.startswith(KEPT) and not x.startswith(APP_ONLY)]
    first = str(got[0] or "").split("\n")[0]
    # (the macro lists them below its summary)
    wanted = app.summary.replace("(each is listed under Details)", "(listed below)")
    if first != wanted:
        diffs.append(f"summary: app '{wanted}', macro '{first}'")
    look = " ".join(app.look).replace("marked CHECK under Details", "marked CHECK below")
    if look and look not in str(got[0] or "").split("\n"):
        diffs.append(f"to look at: app '{look}', macro '{got[0]}'")
    mine = [tuple(x.split("\t")) for x in str(got[1] or "").splitlines() if x]
    theirs = _app_sections(app.chart)
    for i in range(max(len(mine), len(theirs))):
        a = theirs[i] if i < len(theirs) else None
        m = mine[i] if i < len(mine) else None
        if a != m:
            diffs.append(f"section line {i + 1}: app {a}, macro {m}")
    log = [x for x in str(got[2] or "").splitlines() if x]
    for i in range(max(len(log), len(app_log))):
        a2 = app_log[i] if i < len(app_log) else None
        m2 = log[i] if i < len(log) else None
        if a2 != m2:
            diffs.append(f"log line {i + 1}: app {a2!r}, macro {m2!r}")
    return diffs


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("workings", nargs="+", help="platform workings to add berthing to with both")
    ap.add_argument("--xml", default="", help="the STP XML for the siding roads")
    ap.add_argument("--out", default="", help="keep the outputs in this folder (outside the repository)")
    a = ap.parse_args(argv)
    if not macro_check.available():
        print("LibreOffice is not installed here, so the macros cannot be run.")
        return 2
    folder = a.out or tempfile.mkdtemp(prefix="tpt-macro-fn2-")
    bad = 0
    try:
        for i, diffs in enumerate(check_many([(w, a.xml) for w in a.workings], folder), start=1):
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
