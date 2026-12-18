"""The STP macro workbook's function 3 (missing activities, vba/Missing.bas) against the app's own
(rstools.berthing.activities), for tests/test_stpmacro_fn3.py and real files from the command line.

The app's side is run as its next-day workings list runs it (engine's for_parts: activities.check with Attune's
next-day workings and the berthing rules' facilities, then across_versions), with no TPR or rule book chosen and
without the ends of roads (the macro has neither; the chart check, function 4, is compared the same way). The two
are compared row by row (the Activities sheet's columns) and by their summary, and the lines the berthing chart
marks (engine._mark_activities) as sets. The macro runs in LibreOffice (packaging/lo_vba.py), so what is compared
is what the macro reports (Missing.MissingLastFindings, MissingLastChartNotes), not the copies LibreOffice saves."""
from __future__ import annotations

import os
import sys
from typing import List, Optional, Sequence, Tuple

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)


def _app_run(xml_path: str):
    """The app's findings for one XML, as for_parts gives them, and what it needs to mark a chart."""
    from rstools.berthing import activities as A
    from rstools.berthing import engine, nextday, rules, sets
    from rstools.berthing.xmlread import platform, read_xml
    x = read_xml(xml_path)
    best, trains = nextday.chosen([x])
    road = A.road_finder(trains)
    worked = nextday.work_out(best, trains, platform, mode="attune", places=nextday.Places({}, []), ends={})
    checker = rules.prepare([], [x], sets.base_layout("SNGX"), table=engine._table())
    found, cars_of = checker.facilities, checker.cars_of
    parts = [("Whole timetable", A.tidy(A.check(best, worked.links, road, found, cars_of)
                                        + A.wash_timing(best, road, found, cars_of, dict(x.locations)))),
             ("Across versions", A.across_versions(list(x.diagrams), road, found))]
    return x, worked, checker, parts


def app_side(xml_path: str) -> Tuple[List[Tuple[str, ...]], str]:
    """The app's rows (as the Activities sheet has them) and summary."""
    from rstools.berthing import activities as A
    x, _worked, _checker, parts = _app_run(xml_path)
    rows, _fills = A.rows(parts, dict(x.locations))
    return [tuple(str(v) for v in r) for r in rows], A.summary(parts)


def app_chart_lines(xml_path: str) -> List[str]:
    """The Notes lines the app's chart gives the missing activities it marks (engine._mark_activities)."""
    from rstools.berthing import activities as A
    from rstools.berthing import engine, stays
    x, worked, checker, _parts = _app_run(xml_path)
    berthing = stays.build([x])
    berthing.links = list(worked.links)
    return engine._mark_activities([x], None, berthing, dict(A.COLOURS), checker)


def macro_side(xml_path: str, cwn_path: str, folder: str, chart_path: str = "") -> List[str]:
    """The macro's answers, run in LibreOffice after the workbook's SetUp: MissingFor's, MissingLastFindings's,
    MissingLastCwnMarks', MissingLastChartNotes' and MissingLastChartFills' (its files saved in FOLDER/out)."""
    return macro_runs([(xml_path, cwn_path, chart_path, os.path.join(folder, "out"))], folder)[0]


def macro_runs(jobs: Sequence[Tuple[str, str, str, str]], folder: str) -> List[List[str]]:
    """macro_side's answers for each (XML, CWN or '', chart or '', output folder), in one LibreOffice run: the
    workbook set up once and the function run in turn, as a planner would on the same workbook."""
    import macro_check
    from cwn_compare import __version__
    from rstools import stpmacro
    os.makedirs(folder, exist_ok=True)
    calls = [("Front", "SetUp", [__version__, stpmacro.write_data(folder)])]
    for xml_path, cwn_path, chart_path, out in jobs:
        os.makedirs(out, exist_ok=True)
        paths = [os.path.abspath(xml_path), os.path.abspath(chart_path) if chart_path else "",
                 os.path.abspath(cwn_path) if cwn_path else "", os.path.abspath(out)]
        calls += [("Missing", "MissingFor", paths), ("Missing", "MissingLastFindings", []),
                  ("Missing", "MissingLastCwnMarks", []), ("Missing", "MissingLastChartNotes", []),
                  ("Missing", "MissingLastChartFills", [])]
    said = [str(v or "") for v in macro_check.run_vba(stpmacro.modules(), calls, folder)[1:]]
    return [said[5 * i:5 * i + 5] for i in range(len(jobs))]


def check(xml_path: str, folder: str, cwn_path: str = "", chart_path: str = "",
          said: Optional[List[str]] = None) -> List[str]:
    """The differences between the app's and the macro's missing activities for one XML ([] when none); `said`:
    the macro's answers when already run (macro_runs)."""
    rows_a, summary_a = app_side(xml_path)
    done, listed, _marks, notes, _fills = said or macro_side(xml_path, cwn_path, folder, chart_path)
    rows_m = [tuple(x.split("\t")) for x in listed.splitlines() if x]
    diffs: List[str] = []
    first = done.split("\n")[0]
    if first != (summary_a or "No activities are missing from the diagrams."):
        diffs.append(f"summary: app '{summary_a}', macro '{first}'")
    for i in range(max(len(rows_a), len(rows_m))):
        a = rows_a[i] if i < len(rows_a) else None
        m = rows_m[i] if i < len(rows_m) else None
        if a != m:
            diffs.append(f"row {i + 1}: app {a}, macro {m}")
    if chart_path:
        lines_a = sorted(app_chart_lines(xml_path))
        lines_m = sorted(x for x in notes.split("\n") if x)
        diffs += [f"chart: app only '{x}'" for x in lines_a if x not in lines_m]
        diffs += [f"chart: macro only '{x}'" for x in lines_m if x not in lines_a]
    return diffs


def main(argv: Optional[Sequence[str]] = None) -> int:
    """python packaging/macro_check_fn3.py XML FOLDER [CWN [CHART]]: the differences, if any; exit code 1 when there
    are."""
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) not in (2, 3, 4):
        print(__doc__.split("\n\n")[0])
        return 2
    sys.path.insert(0, HERE)
    diffs = check(args[0], args[1], args[2] if len(args) > 2 else "", args[3] if len(args) > 3 else "")
    print("The app and the macro agree" if not diffs else f"{len(diffs)} differences")
    for d in diffs[:20]:
        print("  " + d)
    return 1 if diffs else 0


if __name__ == "__main__":
    sys.exit(main())
