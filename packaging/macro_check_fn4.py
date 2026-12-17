"""The STP macro workbook's function 4 (vba/ChartIssues.bas: the berthing chart's next-day workings, Attune's
notes checked against the berths) against the app's own check (rstools.berthing.nextday.work_out in 'attune' mode
and engine._mark_next): both run on the same STP XML and their summary and Notes lines compared.

    python packaging/macro_check_fn4.py PLAN.xml CHART.xlsx

The app is run as the macro runs, without the places of timing points or the ends of roads (the macro has
neither), so the app's 'Not at the London end...' and 'order' flags do not arise. The macros run in LibreOffice
(packaging/lo_vba.py): a pass shows the rules match, not that Excel runs them. Exit code 0 when the two agree, 1
when not, 2 when LibreOffice is missing."""
from __future__ import annotations

import os
import sys
import tempfile
from typing import List, Optional, Sequence

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def app_lines(xml_path: str) -> List[str]:
    """The app's summary line, then its Notes lines on next-day workings (without their heading)."""
    from rstools.berthing import engine, nextday, stays
    from rstools.berthing.xmlread import platform, read_xml
    x = read_xml(xml_path)
    best, trains = nextday.chosen([x])
    worked = nextday.work_out(best, trains, platform, mode="attune", places=nextday.Places({}, []), ends={})
    berthing = stays.build([x])
    berthing.warnings, berthing.notes = [], []
    engine._mark_next(berthing, worked, engine._names([x]))
    return berthing.warnings[-1:] + [n for n in berthing.notes if n != "Next-day workings:"]


def run_macro(xml_path: str, chart_path: str, folder: str) -> List[str]:
    """The macro's three answers, run in LibreOffice: ChartIssuesFor's, LastChartIssues' and LastChartMarks'."""
    import macro_check
    from cwn_compare import __version__
    from rstools import stpmacro
    os.makedirs(folder, exist_ok=True)
    data = stpmacro.write_data(folder)
    made = os.path.join(folder, "macro copy.xlsx")
    vba = os.path.dirname(stpmacro.modules()[0])
    mine = [os.path.join(vba, m + ".bas") for m in ("Common", "Front", "Trial", "Platforms", "ChartIssues")]
    said = macro_check.run_vba(mine,                       # (the modules this needs, not others' in progress)
                               [("Front", "SetUp", [__version__, data]),
                                ("ChartIssues", "ChartIssuesFor", [os.path.abspath(chart_path),
                                                                   os.path.abspath(xml_path), made]),
                                ("ChartIssues", "LastChartIssues", []),
                                ("ChartIssues", "LastChartMarks", [])], folder)
    return [str(x or "") for x in said[1:]]


def macro_lines(xml_path: str, chart_path: str, folder: str) -> List[str]:
    """The macro's summary and Notes lines (ChartIssues.LastChartIssues)."""
    done, said, _marks = run_macro(xml_path, chart_path, folder)
    if not done.startswith("Attune's"):
        return [f"(the macro did not finish: {done})"]
    return said.split("\n")


def check(xml_path: str, chart_path: str, folder: str) -> List[str]:
    """The differences between the app's and the macro's lines ([] when none)."""
    os.makedirs(folder, exist_ok=True)
    a, m = app_lines(xml_path), macro_lines(xml_path, chart_path, folder)
    out = []
    for i in range(max(len(a), len(m))):
        x = a[i] if i < len(a) else None
        y = m[i] if i < len(m) else None
        if x != y:
            out.append(f"line {i + 1}: app {x!r}, macro {y!r}")
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    import macro_check
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) != 2:
        print(__doc__)
        return 2
    if not macro_check.available():
        print("LibreOffice is not installed here, so the macros cannot be run.")
        return 2
    with tempfile.TemporaryDirectory(prefix="tpt-macro-fn4-") as folder:
        diffs = check(args[0], args[1], folder)
    print("The app and the macro agree" if not diffs else f"{len(diffs)} differences")
    for d in diffs[:20]:
        print("  " + d)
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main())
