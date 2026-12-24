"""The STP macro workbook's function 6 (vba/RsidRules.bas: check RSIDs) against the app's own (rstools.rsid): each run
on the same files, and the summary and every issue (level, issue, train, days, RSID and words) compared, so the VBA
copy of a rule cannot drift from the app's.

    python packaging/macro_check_fn6.py FILE [FILE ...] [--earlier FILE] [--out FOLDER]

FILE is a VPT export or an RSID list (.csv or .xlsx). The macros run in LibreOffice (packaging/macro_check.py), the
PC having no Excel: a pass shows the macro's rules match the app's, not that Excel runs them (that is the owner's
test on the work PC). Real files give counts only; the outputs stay in --out (default: a temporary folder, removed
after). Exit code 0 when the two agree on every file, 1 when not, 2 when LibreOffice is missing."""
from __future__ import annotations

import argparse
import os
import shutil
import sys
import tempfile
from typing import List, Optional, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
for _p in (ROOT, HERE):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from macro_check import available, run_vba  # noqa: E402


def app_issues(path: str, earlier: str = "") -> Tuple[str, List[Tuple[str, ...]], List[str]]:
    """The app's summary, issues (as the macro's RsidsLastFindings gives them) and what it says could not be read."""
    from rstools import rsid
    trains = rsid.read(path)
    before = rsid.read(earlier) if earlier else []
    rsid._brands(trains)
    rsid._brands(before)
    issues = rsid.check(trains, before, rsid.Context(rsid.groups(), rsid.Places()))
    warned = [w.removeprefix("Warning: ") for w in
              rsid.unread_words(trains) + rsid.unread_words(before, " in the earlier timetable")]
    if not any(t.plan != "C" and t.passenger and t.brand in rsid.KNOWN for t in trains):
        warned.insert(0, "Nothing was checked: there is no GTR passenger train in the file.")
    return rsid.summary(trains, issues), [(i.level, i.kind, i.train.train, rsid.days_words(i.train.days),
                                           i.train.code(), i.text) for i in issues], warned


def check_file(path: str, folder: str, earlier: str = "") -> List[str]:
    """The differences between the app's and the macro's RSID check of one file ([] when none)."""
    from cwn_compare import __version__
    from rstools import stpmacro
    os.makedirs(folder, exist_ok=True)
    summary, theirs, warned = app_issues(path, earlier)
    made = os.path.join(folder, "macro RSID check.xlsx")
    said = run_vba(stpmacro.modules(), [("Front", "SetUp", [__version__, stpmacro.write_data(folder)]),
                                        ("RsidRules", "RsidCheck", [os.path.abspath(path),
                                                                os.path.abspath(earlier) if earlier else "", made]),
                                        ("RsidRules", "RsidsLastFindings", [])], folder)
    diffs: List[str] = []
    first = str(said[1]).split("\n")[0]
    if first != summary:
        diffs.append(f"summary: app '{summary}', macro '{first}'")
    lines = str(said[1]).split("\n")[1:-1]
    if lines != warned:
        diffs.append(f"could not be read: app {warned}, macro {lines}")
    mine = [tuple(x.split("\t")) for x in str(said[2] or "").splitlines() if x]
    for i in range(max(len(mine), len(theirs))):
        a = theirs[i] if i < len(theirs) else None
        m = mine[i] if i < len(mine) else None
        if a != m:
            diffs.append(f"issue {i + 1}: app {a}, macro {m}")
    return diffs


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("files", nargs="+", help="VPT exports or RSID lists to check with both")
    ap.add_argument("--earlier", default="", help="an earlier timetable's VPT or RSID list, for each")
    ap.add_argument("--out", default="", help="keep the outputs in this folder (outside the repository)")
    a = ap.parse_args(argv)
    if not available():
        print("LibreOffice is not installed here, so the macros cannot be run.")
        return 2
    folder = a.out or tempfile.mkdtemp(prefix="tpt-macro-check-")
    bad = 0
    try:
        for i, path in enumerate(a.files, start=1):
            diffs = check_file(path, os.path.join(folder, str(i)), a.earlier)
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
