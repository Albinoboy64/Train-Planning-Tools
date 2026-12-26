"""A CWN checked against the Attune XML (cwn_compare.xmlcheck, features plan phase 7): the CWN made from a made-up XML
has no differences, and each change made to it is found once and nothing else is."""
import json
import os
import subprocess
import sys

import openpyxl
import pytest

from cwn_compare import fromxml as FX
from cwn_compare import xmlcheck as X
from rstools.sidebyside.model import ADDED, CHANGED, SAME
from test_berthing import WEEKDAYS, diagram, train, xml as plan
from test_cwn_build import FRI, MON_TO_THU, a_cwn_to_check, make_smoke


def files(folder, changes=()):
    make_smoke(str(folder))
    os.remove(folder / "cwncheck.xlsx")
    cwn = a_cwn_to_check(str(folder), changes)
    return cwn, str(folder / "cwnbuild.xml"), str(folder / "cwnbuild.vpt")


def test_the_xmls_own_cwn_has_no_differences(tmp_path):
    cwn, xml, vpt = files(tmp_path)
    for v in (vpt, ""):
        got = X.survey(cwn, xml, v)
        assert got.found == [] and got.entries and got.trains > 1
        assert X.summary(got) == f"No differences: {got.trains} trains checked."
    assert any("LOC (S, C or P) was not compared" in n for n in got.notes)       # (without the VPT)


def test_each_change_to_the_cwn_is_found(tmp_path):
    """Found on the days its row runs (FSX: the FO version of 1A02BS is as the XML has it)."""
    cwn, xml, vpt = files(tmp_path, (("BTN", "05.20", "05.21"), ("WRTHING", "3", "4")))
    got = X.survey(cwn, xml, vpt)
    assert [(d.tab, d.train, d.at, sorted(d.days), d.what, d.field, d.cwn, d.xml) for d in got.found] == [
        ("BTN", "1A02BS", "05.21", [0, 1, 2, 3], "Time", "Time", "05.21", "05.20"),
        ("WRTHING", "1A02BS (berths)", "05.40", [0, 1, 2, 3, 4], "Platform", "Platform", "4", "3")]


def test_what_the_xml_does_not_hold_is_not_a_difference(tmp_path):
    """The AM column, a diagram's letter, (via ...) in FROM and a note typed in TRENT."""
    cwn, xml, vpt = files(tmp_path)
    wb = openpyxl.load_workbook(cwn)
    ws = wb["BTN"]
    heads = [c.value for c in ws[2]]
    row = next(r for r in range(3, ws.max_row + 1) if ws.cell(r, 1).value == "1A02BS")
    ws.cell(row, heads.index("AM") + 1).value = "BTN"
    diag = next(i for i, h in enumerate(heads, 1) if str(h).upper().startswith("DIAG"))
    ws.cell(row, diag).value = str(ws.cell(row, diag).value).replace("1", "1A")
    ws.cell(row, heads.index("FROM") + 1).value += " (via Lewes)"
    wb.save(cwn)
    assert X.survey(cwn, xml, vpt).found == []


def test_a_train_only_one_has_is_named(tmp_path):
    cwn, xml, vpt = files(tmp_path, (("BTN", "1A02BS", "1Z99BS"),))
    kinds = {(d.tab, d.train, d.what) for d in X.survey(cwn, xml, vpt).found}
    assert ("BTN", "1Z99BS", X.NOT_IN_XML) in kinds
    assert any(tab == "BTN" and train == "1A02BS" and what in (X.NOT_IN_CWN, X.NOT_HERE_CWN)
               for tab, train, what in kinds)


def test_the_workbook_and_side_by_side_say_the_same(tmp_path):
    from rstools.sidebyside.adapters import compute
    cwn, xml, vpt = files(tmp_path, (("BTN", "05.20", "05.21"),))
    out = tmp_path / "out"
    out.mkdir()
    path, text, res = X.run(cwn, xml, vpt, str(out))
    assert os.path.basename(path) == "cwncheck – checked against the XML.xlsx" and text.startswith(
        f"{len(res.found)} difference")
    wb = openpyxl.load_workbook(path)
    assert wb.sheetnames == ["Summary", "By Train", "Differences", "Notes"]
    rows = [r for r in wb["Differences"].iter_rows(values_only=True) if r[0] == "BTN"]
    assert len(rows) == len(res.found) and ("05.21", "05.20") in {r[-2:] for r in rows}
    side = compute("cwn_check", {"a": [cwn], "xa": [xml], "xb": [vpt]})
    assert side.columns == ["Field", "The XML has", "The CWN has"]
    changed = [i for i in side.items if i.state != SAME]
    assert [i.state for i in changed] == [CHANGED] * len(changed) and changed[0].group == "BTN"
    assert any(r.cells[1:] == ["05.20", "05.21"] and r.state == CHANGED for r in changed[0].rows)
    assert ADDED not in {i.state for i in side.items}


def trains_at_one_time(folder):
    """(a CWN, its XML): twelve trains leaving Brighton at 05:20, each with another unit on Fridays, with every
    Worthing platform changed in the CWN and its Monday to Thursday rows' days written another way ('MTWThO', not
    'FSX')."""
    os.makedirs(folder, exist_ok=True)
    trains, diagrams = [], []
    for n in (7, 3, 11, 1, 9, 5, 12, 2, 8, 4, 10, 6):
        tid = f"1A{n:02}BS"
        trains.append(train(tid, str(n), [("BRGHTN", "05:20:00", "WRTHING", "05:40:00", "2", "3")], WEEKDAYS))
        for num, days in ((n, MON_TO_THU), (50 + n, FRI)):
            diagrams.append(diagram(num, "387/3", [("BRGHTN", "05:20:00", "WRTHING", "05:40:00", tid, str(n), [])],
                                    "Stabld", days))
    xml = os.path.join(folder, "ties.xml")
    with open(xml, "w", encoding="utf-8") as fh:
        fh.write(plan(trains, diagrams, start="2026-12-13", end="2027-05-15"))
    cwn = FX.create_cwn(xml, "", "", "SX", "2026-12-14", str(folder), "ties")["path"]
    wb = openpyxl.load_workbook(cwn)
    for ws in wb.worksheets[1:]:
        for row in ws.iter_rows(min_row=3):
            for c in row:
                if c.value == "FSX":
                    c.value = "MTWThO"
                elif c.value in ("2", "3") and c.column == 4:
                    c.value = "9"
    wb.save(cwn)
    return cwn, xml


SAY_ORDER = """import json, sys
sys.path[:0] = [%r, %r]
from cwn_compare import xmlcheck as X
from rstools.sidebyside.adapters import compute
got = X.survey(%r, %r)
side = compute("cwn_check", {"a": [%r], "xa": [%r], "xb": []})
print(json.dumps([[(d.tab, d.train, d.at, sorted(d.days)) for d in got.found], [i.key for i in got.entries],
                  [i.key for i in side.items]]))"""


def test_trains_at_the_same_time_keep_one_order(tmp_path):
    """5.0.57: trains at the same time were listed in a set's order, another in each run (and so with each hash seed);
    they are in the order of their IDs, in the report and side by side alike."""
    cwn, xml = trains_at_one_time(str(tmp_path / "in"))
    here = os.path.dirname(os.path.abspath(__file__))
    code = SAY_ORDER % (here, os.path.dirname(here), cwn, xml, cwn, xml)
    said = []
    for seed in "123":
        env = dict(os.environ, PYTHONHASHSEED=seed)
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, check=True)
        said.append(json.loads(out.stdout.strip().splitlines()[-1]))
    assert said[0] == said[1] == said[2]
    found, entries, side = said[0]
    assert entries == side
    monday = [train for tab, train, _at, days in found if tab == "BTN" and 0 in days]
    assert monday == [f"1A{n:02}BS" for n in range(1, 13)]


def test_files_that_cannot_be_checked_are_refused(tmp_path):
    cwn, xml, _vpt = files(tmp_path)
    with pytest.raises(X.CwnCheckError, match="could not be found"):
        X.survey(str(tmp_path / "gone.xlsx"), xml)
    trains = [train("1A02BS", "2", [("BRGHTN", "05:20:00", "WRTHING", "05:40:00", "2", "3")], WEEKDAYS)]
    bare = tmp_path / "bare.xml"
    other = [diagram(1, "387/3", [("BRGHTN", "05:20:00", "HOVE", "05:25:00", "1A03BS", "2", [])], "Stabld", WEEKDAYS)]
    bare.write_text(plan(trains, other, start="2026-12-13", end="2027-05-15"))
    with pytest.raises(X.CwnCheckError, match="has no unit diagrams for most trains"):
        X.survey(cwn, str(bare))
