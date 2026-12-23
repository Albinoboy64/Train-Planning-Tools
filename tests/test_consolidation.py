"""Batch 11 of the audit (finished in 3.42.36): consolidation. Synthetic data only."""
import os
import re
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------------ LOW-09: one batch folder check
def test_batch_folders_are_checked_in_one_place(tmp_path):
    from cwn_compare.batch import BatchError, check_folders
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    check_folders(str(tmp_path / "a"), str(tmp_path / "b"))
    for a, b, says in ((tmp_path / "nope", tmp_path / "b", "could not be found"),
                       (tmp_path / "a", tmp_path / "nope", "updated"),
                       (tmp_path / "a", tmp_path / "a" / ".." / "a", "the same folder"),
                       ("", tmp_path / "b", "Choose the folder")):
        with pytest.raises(BatchError, match=says):
            check_folders(str(a) if a else "", str(b))


# ------------------------------------------------------------------ LOW-10: limits in the batch helpers
def test_a_batch_helper_uses_the_limits_in_force(monkeypatch):
    from cwn_compare import batch, engine
    from cwn_compare.options import Options
    from rstools import limits
    monkeypatch.setattr(engine, "run", lambda o: {"xlsx": limits.get("CSV_MAX_BYTES")})
    try:
        assert batch._one(Options(), {**limits.current(), "CSV_MAX_BYTES": 12345}) == {"xlsx": 12345}
    finally:
        limits.reload()


# ------------------------------------------------------------------ LOW-14: day-variant pop-ups
def test_a_varies_pop_up_holds_only_characters_a_workbook_can(tmp_path):
    import openpyxl
    from cwn_compare.reorder import Varies, _add_validations, _write_varies
    wb = openpyxl.Workbook()
    ws = wb.active
    dvs: dict = {}
    _write_varies(ws["A1"], Varies("Plat\x01 1", "Plat\x02form", [("Plat\x03 1", "MO"), ("Plat 2", "TO")]), dvs)
    _add_validations(ws, dvs)
    path = tmp_path / "out.xlsx"
    wb.save(path)                                      # a control character would make the file invalid
    dv = openpyxl.load_workbook(path).active.data_validations.dataValidation[0]
    assert openpyxl.load_workbook(path).active["A1"].value == "Plat 1"
    assert "\x02" not in dv.promptTitle and "\x03" not in dv.prompt and "\x03" not in dv.formula1


# ------------------------------------------------------------------ IMP-08: rstools does not import cwn_compare
def test_rstools_workbook_helpers_do_not_import_cwn_compare():
    """rstools.xlsave (and rstools.cells, which it uses) work without the CWN tools."""
    import re
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rstools")
    for name in ("xlsave.py", "cells.py"):
        with open(os.path.join(root, name), encoding="utf-8") as fh:
            assert not re.search(r"^\s*(from|import) cwn_compare", fh.read(), re.M), name
    from cwn_compare import model, reorder
    from rstools import cells
    assert model.cell_text is cells.cell_text and reorder.MARKER == model.MARKER == cells.MARKER == "▾"


# ------------------------------------------------------------------ IMP-04: one Attune train / leg reader
def test_the_three_attune_readers_read_the_file_through_one_reader(tmp_path, monkeypatch):
    """The station book, the berthing chart and the Stats Pack take their trains, legs, locations and diagrams
    from rstools.attune_xml.records, one walk of the file each, and build their own views from it."""
    from test_stationbook import write_xml

    from rstools import attune_xml as AX
    from rstools.berthing import xmlread
    from rstools.stationbook import plan_from_records, read_plan
    from rstools.statspack import attune
    xml = tmp_path / "plan.xml"
    write_xml(xml)
    xml.write_text(re.sub(r'<train id="(\w+)"', r'<train id="\1" trainKey="K\1"', xml.read_text(encoding="utf-8")),
                   encoding="utf-8")
    walks = []
    real = AX.walk
    monkeypatch.setattr(AX, "walk", lambda p: walks.append(p) or real(p))
    plan, berth, stats = read_plan(str(xml)), xmlread.read_xml(str(xml)), attune.parse_attune_xml(str(xml))
    assert len(walks) == 3
    recs = list(AX.records(str(xml)))
    assert plan_from_records(str(xml), recs) == plan
    assert xmlread.from_records(str(xml), recs) == berth
    assert attune.from_records(str(xml), recs) == stats
    assert {k for k, _ in recs} == {"meta", "train", "location", "diagram"}
    assert sorted(plan.trains) == sorted(stats.trains) == sorted({t.id for t in berth.trains.values()})
    assert [d.key for d in plan.diagrams] == [d.key for d in berth.diagrams] == [d.key for d in stats.unit_diagrams]
    for hc, versions in plan.trains.items():                # the same times past midnight in every view
        assert [c.dep for c in versions[0].calls[:-1]] == [leg.dep for leg in stats.trains[hc][0].legs]
    for name in ("stationbook.py", "berthing/xmlread.py", "statspack/attune.py"):
        src = (Path(AX.__file__).parent / name).read_text(encoding="utf-8")
        assert "walk(" not in src and "UnitDiagramParser" not in src, name
