"""Side by side: every comparison laid out train by train, agreeing with the reports."""
from pathlib import Path
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def test_live_view_uses_only_public_engine_functions():
    """IMP-09: Side by side reaches the engines through their public functions only, so renaming a private helper in
    an engine cannot silently break it."""
    import ast
    src = Path(__file__).resolve().parents[1] / "rstools" / "sidebyside" / "adapters.py"
    private = [f"{node.module}.{a.name} (line {node.lineno})" for node in ast.walk(ast.parse(src.read_text("utf-8")))
               if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] in (
                   "rstools", "cwn_compare") and not node.module.startswith("rstools.sidebyside")
               for a in node.names if a.name.startswith("_") and not a.name.endswith("__")]   # (not __version__)
    assert not private, private


def test_live_cwn_matches_report_and_days(tmp_path):
    import test_compare as t
    from rstools.sidebyside.adapters import compute
    d = str(tmp_path)
    t.make(os.path.join(d, "a.xlsx"), t.BTN_ORIG, t.VIC_ORIG)
    b, v = t._upd_rows()
    t.make(os.path.join(d, "b.xlsx"), b, v)
    res = compute("cwn", {"a": [os.path.join(d, "a.xlsx")], "b": [os.path.join(d, "b.xlsx")]})
    by = {i.label: i for i in res.items}
    assert by["1A01BT"].state == "changed" and [r.cells for r in by["1A01BT"].rows if r.state == "changed"] == [
        ["Time", "05.23", "05.25"]]
    assert by["2C99BT"].state == "added" and by["2C08BT"].state == "removed"
    assert by["1G06BT"].state == "same"
    o = [list(r) for r in t.BTN_ORIG]
    o[2][1] = "FO"
    t.make(os.path.join(d, "c.xlsx"), o, t.VIC_ORIG)
    mon = compute("cwn", {"a": [os.path.join(d, "c.xlsx")], "b": [os.path.join(d, "c.xlsx")]}, days=[0])
    assert "2C02BT (FO)" not in {i.label for i in mon.items}           # the Friday train is left out


def test_live_cwn_highlights_extra_lines_as_the_comparison_judges_them(tmp_path):
    """Next-day working lines are compared as a set (order and units swapped between lines are not changes):
    Side by side highlights only the line that really differs, never lines that merely moved."""
    import test_compare as t
    from rstools.sidebyside.adapters import compute
    d = str(tmp_path)
    old = [list(r) for r in t.BTN_ORIG] + t._berth_rows([("Berth BI150 06+10MO (2)", "146"),
                                                         ("Berth BI149 06+10MO (1)", "147")])
    moved = [list(r) for r in t.BTN_ORIG] + t._berth_rows([("Berth BI149 06+10MO (1)", "146"),
                                                           ("Berth BI150 06+10MO (2)", "147"),
                                                           ("Berth BI151 07+00MO (3)", "148")])
    t.make(os.path.join(d, "a.xlsx"), old, t.VIC_ORIG)
    t.make(os.path.join(d, "b.xlsx"), moved, t.VIC_ORIG)
    res = compute("cwn", {"a": [os.path.join(d, "a.xlsx")], "b": [os.path.join(d, "b.xlsx")]})
    berth = next(i for i in res.items if i.label.startswith("5H61BT"))
    nw = [r for r in berth.rows if r.cells[0].startswith("Next-day working")]
    assert len(nw) == 3
    assert [r.cells[0] for r in nw if r.state == "changed"] == ["Next-day working 3"], \
        [(r.cells, r.state) for r in nw]
    # only re-ordered (units swapped between the lines): nothing highlighted at all
    same = [list(r) for r in t.BTN_ORIG] + t._berth_rows([("Berth BI149 06+10MO (1)", "146"),
                                                          ("Berth BI150 06+10MO (2)", "147")])
    t.make(os.path.join(d, "c.xlsx"), same, t.VIC_ORIG)
    res = compute("cwn", {"a": [os.path.join(d, "a.xlsx")], "b": [os.path.join(d, "c.xlsx")]})
    berth = next(i for i in res.items if i.label.startswith("5H61BT"))
    assert not [r for r in berth.rows if r.cells[0].startswith("Next-day") and r.state == "changed"]


def test_live_comparison_cwn_without_stored_data_is_explained(monkeypatch):
    from cwn_compare import engine, meta  # noqa: F401  (engine binds meta's names when first imported: imported
    from rstools.sidebyside import adapters     # before they are patched, so a later test's engine sees the real ones)
    monkeypatch.setattr(meta, "is_comparison_output", lambda path: True)
    monkeypatch.setattr(meta, "read_meta_file", lambda path: {"changes": []})
    try:
        adapters.model_of("x.xlsx")
    except ValueError as exc:
        assert "Compare the original CWNs" in str(exc)
    else:
        raise AssertionError("expected a plain error")


def test_live_timetables_and_lists(tmp_path):
    import openpyxl
    import test_timetable as tt
    from rstools.sidebyside.adapters import compute
    d = str(tmp_path)
    g, n = tt._books(d)
    res = compute("timetables", {"a": [g], "b": [n]})
    by = {i.label.split()[0]: i for i in res.items}
    assert by["1A04"].state == "removed" and by["1A01"].state == "same"
    assert by["1A03"].state == "issue"
    assert [r.cells[4] for r in by["1A03"].rows if r.state not in ("same", "muted")] == ["Time mismatch"]
    assert by["1A03"].rows[0].cells[0] == "Days run"                       # the days at the top
    assert res.columns == ["Location", "Arr/Dep", "NR", "GTR", "Result"]
    for v in (1, 2):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Headcode", "UID", "Days", "Origin", "Origin Dep"])
        ws.append(["1A00", "C10000", "SX", "Brighton", "06:00" if v == 1 else "06:05"])
        ws.append(["1A01", "C10001", "SX", "Brighton", "07:00"])
        wb.save(os.path.join(d, f"l{v}.xlsx"))
    lr = compute("lists", {"a": [os.path.join(d, "l1.xlsx")], "b": [os.path.join(d, "l2.xlsx")]})
    assert sorted(i.state for i in lr.items) == ["changed", "same"]


def test_live_prints(tmp_path):
    import test_timetable as tt
    from rstools.sidebyside.adapters import compute
    d = str(tmp_path)
    p = os.path.join(d, "p.pdf")
    tt.write_attune_pdf(p)
    res = compute("prints", {"a": [p], "b": [p]})
    assert {i.state for i in res.items} == {"same"} and len(res.items) == 2       # no false differences


def test_live_export_all_formats(tmp_path):
    import openpyxl
    import test_timetable as tt
    from rstools.sidebyside.adapters import compute
    from rstools.sidebyside.export import export
    d = str(tmp_path)
    g, n = tt._books(d)
    res = compute("timetables", {"a": [g], "b": [n]})
    items = [i for i in res.items if i.state != "same"]
    for ext in ("xlsx", "pdf", "docx"):
        path = os.path.join(d, f"export.{ext}")
        export(path, res, items, "Differences only", "")
        assert os.path.getsize(path) > 1000
    wb = openpyxl.load_workbook(os.path.join(d, "export.xlsx"))
    assert wb.sheetnames == ["What Was Compared", "Trains Listed", "Differences in Detail"]
    assert wb["Trains Listed"].max_row == len(items) + 1


def test_live_parallel_reading(tmp_path):
    """Big files are read in helper processes: every Side by side reader must work there (a reader defined
    inside a function cannot be sent to a helper - this once broke the CWN Side by side)."""
    import test_compare as t
    import test_timetable as tt
    from rstools.sidebyside import adapters
    from rstools.timetable import engine
    readers = [adapters.model_of, engine.read_attune_print]
    import pickle
    for r in readers:
        pickle.dumps(r)                                   # module-level: can go to a helper process
    d = str(tmp_path)
    t.make(os.path.join(d, "a.xlsx"), t.BTN_ORIG, t.VIC_ORIG)
    b, v = t._upd_rows()
    t.make(os.path.join(d, "b.xlsx"), b, v)
    g, n = tt._books(d)
    old, engine.PARALLEL_BYTES = engine.PARALLEL_BYTES, 0          # force the parallel path
    from rstools import filecache
    filecache.clear()
    try:
        cwn = adapters.compute("cwn", {"a": [os.path.join(d, "a.xlsx")], "b": [os.path.join(d, "b.xlsx")]})
        ttr = adapters.compute("timetables", {"a": [g], "b": [n]})
    finally:
        engine.PARALLEL_BYTES = old
    assert any(i.state == "changed" for i in cwn.items) and len(ttr.items) > 0
    assert not engine._sendable(lambda p: p) and engine._sendable(adapters.model_of)


def test_view_toggles_ignore_source_only_and_pair_without_checking():
    from rstools.sidebyside.model import ADDED, CHANGED, PAIRED, REMOVED, SAME, SideItem, SideResult, SideRow, view
    items = [SideItem("1", "g", "1A01", SAME, "No change", [SideRow(["x", "x"])]),
             SideItem("2", "g", "1A02", CHANGED, "Time changed", [SideRow(["0700", "0705"], CHANGED)], ["Time"]),
             SideItem("3", "g", "1A03", REMOVED, "Missing", [SideRow(["a", ""], REMOVED)]),
             SideItem("4", "g", "1A04", ADDED, "Added", [SideRow(["", "b"], ADDED)])]
    res = SideResult("t", ["A", "B"], items)
    assert view(res) is res
    assert [i.label for i in view(res, ignore_source_only=True).items] == ["1A01", "1A02", "1A04"]
    paired = view(res, check=False)
    states = {i.label: i.state for i in paired.items}
    assert states == {"1A01": PAIRED, "1A02": PAIRED, "1A03": REMOVED, "1A04": ADDED}   # nothing lost
    changed = next(i for i in paired.items if i.label == "1A02")
    assert changed.notes == [] and all(r.state == SAME for r in changed.rows)
    assert [i.label for i in view(res, True, False).items] == ["1A01", "1A02", "1A04"]
    placed = SideResult("t", ["A", "B"], [SideItem("5", "g", "c", CHANGED, "Clash", [], where=("BRGHTN",))])
    assert view(placed, check=False).items[0].where == ("BRGHTN",)   # user run L9: still marked on the map
    assert "items are paired" in view(placed, check=False, word="items").warnings[-1]


def test_live_f3_prints_side_by_side():
    """Two Attune (F3) prints: laid out like the timetable comparison, with the train details on top and
    the prints' own details (platform, activity codes...) by each call; the report has the same layout."""
    import copy
    import openpyxl
    sys.path.insert(0, os.path.dirname(__file__))
    from test_timetable import ATTUNE, write_attune_pdf
    from rstools.sidebyside.adapters import compute
    from rstools.timetable.engine import run
    new = copy.deepcopy(ATTUNE)
    rows = new[0]["rows"]
    rows[2] = ("HYWRDSH", "Haywards Heath", "05a52½", "05p54½", "05.53", "05.54", "2:00", "T", "5")
    rows[3] = ("ECROYDN", "East Croydon", "06a18½", "06.20", "06.19", "06.20", "1:30", "TW", "1")
    with tempfile.TemporaryDirectory() as d:
        a, b = os.path.join(d, "a.pdf"), os.path.join(d, "b.pdf")
        write_attune_pdf(a)
        write_attune_pdf(b, new)
        res = compute("prints", {"a": [a], "b": [b]})
        assert res.columns[:4] == ["Location", "Arr/Dep", "Original", "Updated"] and "Activity / details" in res.columns
        item = next(i for i in res.items if i.label.startswith("1H05"))
        assert item.state == "changed"
        top = [r.cells[0] for r in item.rows[:4]]
        assert top[:3] == ["Days run", "Train", "UID"] or top[:2] == ["Days run", "Train"]
        assert item.rows[0].cells[2:4] == ["SX", "SX"]
        hh = [r for r in item.rows if r.cells[0] == "Haywards Heath" or (r.cells[0] == "" and r.cells[1] == "Dep"
                                                                          and r.cells[2] == "05p53½")]
        assert hh[0].cells[5] == "4 → 5"                                    # platform on the location's first row
        dep = next(r for r in item.rows if r.cells[2] == "05p53½")
        assert dep.cells[3] == "05p54½" and dep.state == "changed" and "Time changed" in dep.cells[-1]
        ec = next(r for r in item.rows if r.cells[0] == "East Croydon")
        assert ec.cells[7] == "T → TW" and "Activity changed" in ec.cells[-1]
        out = run("prints", [a], [b], d, "f3", "xlsx").path
        ws = openpyxl.load_workbook(out)["Side by Side"]
        cells = [[c for c in r] for r in ws.iter_rows(min_row=2, values_only=True)]
        assert cells[0][0].startswith("1H05BS SX")                           # the train's own heading row
        assert any(r[0] == "Haywards Heath" and r[5] == "4 → 5" for r in cells)


def test_live_cwn_without_location_tabs_names_the_file(tmp_path):
    import openpyxl
    import test_compare as t
    from rstools.sidebyside.adapters import compute
    d = str(tmp_path)
    t.make(os.path.join(d, "a.xlsx"), t.BTN_ORIG, t.VIC_ORIG)
    wb = openpyxl.Workbook()
    wb.active["A1"] = "not a CWN"
    wb.save(os.path.join(d, "cover only.xlsx"))
    try:
        compute("cwn", {"a": [os.path.join(d, "a.xlsx")], "b": [os.path.join(d, "cover only.xlsx")]})
    except ValueError as exc:
        assert "updated CWN, cover only.xlsx" in str(exc)
    else:
        raise AssertionError("a CWN without location tabs was accepted")


def test_live_passenger_times_only():
    """'Passenger times only': passing times (and calls without a public time) leave the prints view and report, so
    a print that does not show the timing points is not flagged; times shown in one timetable only are hidden."""
    import copy
    import openpyxl
    from test_timetable import ATTUNE, _books, write_attune_pdf
    from rstools.sidebyside.adapters import compute
    from rstools.timetable.engine import run
    new = copy.deepcopy(ATTUNE)
    new[0]["rows"] = [r for r in new[0]["rows"] if r[0] != "KEYMERJ"]          # no timing point on this print
    with tempfile.TemporaryDirectory() as d:
        a, b = os.path.join(d, "a.pdf"), os.path.join(d, "b.pdf")
        write_attune_pdf(a)
        write_attune_pdf(b, new)
        full = compute("prints", {"a": [a], "b": [b]})
        pax = compute("prints", {"a": [a], "b": [b]}, passenger_only=True)
        assert next(i for i in full.items if i.label.startswith("1H05")).state == "changed"
        item = next(i for i in pax.items if i.label.startswith("1H05"))
        assert item.state == "same" and not any(r.cells[1] == "Pass" for r in item.rows)
        out = run("prints", [a], [b], d, "pax", "xlsx", passenger_only=True).path
        wb = openpyxl.load_workbook(out)
        assert wb["Summary"]["B5"].value == 0                              # no paired train with changes
        assert "Passenger times only" in wb["Notes"]["A2"].value
        g, n = _books(d)
        tt = compute("timetables", {"a": [g], "b": [n]}, passenger_only=True)
        assert not any("not compared" in r.cells[-1] for i in tt.items for r in i.rows)


def test_live_new_modes(tmp_path):
    """Section 4 and TPR documents, the Section 4 check, berthing charts and unit reports in Side by side, using
    the same engines as their tabs."""
    import test_timetable as tt
    from rstools.sidebyside.adapters import compute
    d = str(tmp_path)
    f = tt.write_rule_docs(d)
    s4 = compute("s4docs", {"a": [f["s4_old"]], "b": [f["s4_new"]]})
    by = {i.label: i for i in s4.items}
    mid = by["100.1 MID WEEK \u2013 Down and Up BLOCKED"]
    assert mid.state == "changed" and by["100.3 SUN/MON \u2013 BLOCKED"].state == "added"
    assert by["100.2 WEEK END \u2013 BLOCKED"].state == "removed"
    assert [r.cells[0] for r in mid.rows if r.state == "changed"] == ["Windows"]
    assert any(i.state == "changed" and i.group.endswith("Notes") for i in s4.items)         # an edited route note
    tpr = compute("tprs", {"a": [f["tpr_old"]], "b": [f["tpr_new"]]})
    assert {i.label: i.state for i in tpr.items if i.state != "same"}.get("Beta Jn") == "changed"
    x = os.path.join(d, "plan.xml")
    with open(x, "w", encoding="utf-8") as fh:
        fh.write('<diagramExchange xmlns="http://www.tracsis.com/TTVP_Interface" version="1.0" plantype="L" '
                 'startdate="2026-12-13" enddate="2027-05-15"><trainList>'
                 '<train id="1A01XX" daysRun="NNNYYYYNN" planType="L"><leg origin="AAA" dep="02:00:00" dest="BBB" '
                 'arr="02:10:00"/></train></trainList><locationList><location tiploc="AAA" longDesc="Alpha"/>'
                 '<location tiploc="BBB" longDesc="Beta Jn"/></locationList></diagramExchange>')
    chk = compute("s4check", {"xa": [x], "a": [f["s4_old"]]})
    assert any(i.group == "Clashes" and i.label.startswith("1A01XX") for i in chk.items), [i.label for i in chk.items]
    with open(x, encoding="utf-8") as fh:              # user run L17: rules older than the timetable, as Timing Tools
        later = fh.read().replace('startdate="2026-12-13" enddate="2027-05-15"',
                                  'startdate="2031-12-14" enddate="2032-05-15"')
    x2 = os.path.join(d, "later.xml")
    with open(x2, "w", encoding="utf-8") as fh:
        fh.write(later)
    stale = compute("s4check", {"xa": [x2], "a": [f["s4_old"]]})
    assert "may be out of date" in stale.warnings[0], stale.warnings


def test_live_berthing_and_units(tmp_path):
    import openpyxl
    import test_berthing as tb
    import test_statspack as ts
    from rstools.sidebyside.adapters import compute
    old, new = str(tmp_path / "old.xlsx"), str(tmp_path / "new.xlsx")
    tb.make_chart(old)
    tb.make_chart(new)
    wb = openpyxl.load_workbook(new)
    wb["Brighton"]["D2"] = "4 387 0510"
    wb.save(new)
    res = compute("berthing", {"a": [old], "b": [new]})
    assert len(res.items) == 1 and res.items[0].state in ("changed", "added")
    assert res.items[0].group == "Brighton \u2013 Platform 1"                      # the location is named...
    assert res.items[0].key == "Brighton|Plat 1"                          # ...the key (ticks) is as before
    lines = (ts.diagram("SX", 7, "MO", "700/0", [ts.move("BRGHTN", "", "1", "", "07.00", "1B03SX", "7(1)", 30.0, 30.0),
                                                  ts.act("EBOUSID", "4", "08+00", "WASH")], 30.0, 0.0)
             + ts.diagram("SX", 8, "TO", "700/0", [ts.move("EBOUSID", "", "1", "", "07+00", "5B04SX", "8(1)", 30.0,
                                                           30.0), ts.act("BRGHTN", "4", "08+00", "STABLD")], 0.0, 30.0))
    a, b = str(tmp_path / "a.docx"), str(tmp_path / "b.docx")
    ts.write_docx(a, lines)
    ts.write_docx(b, [ln.replace("WASH", "CET") for ln in lines])
    units = compute("units", {"ta": [a], "tb": [b]})
    assert any(i.state == "changed" for i in units.items), [(i.group, i.label, i.state) for i in units.items]


def test_live_progress_confirmations(tmp_path, monkeypatch):
    """Confirmations are kept against each train's fingerprint: saved and loaded, and a train that changes after it
    was confirmed loses its tick."""
    from rstools.sidebyside import progress as P
    from rstools.sidebyside.export import export
    from rstools.sidebyside.model import SideItem, SideResult, SideRow
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    a = SideItem("k1", "G", "1A01", "same", "No change", [SideRow(["Time", "0500", "0500"])])
    b = SideItem("k2", "G", "1A02", "changed", "Time changed", [SideRow(["Time", "0600", "0610"], "changed")])
    files = {"a": [str(tmp_path / "x.xlsx")], "b": [str(tmp_path / "y.xlsx")]}
    confirmed = {"k1": P.fingerprint(a), "k2": P.fingerprint(b)}
    path = P.autosave_path("cwn", files)
    assert P.save(path, "cwn", files, confirmed, {"check": True})
    back = P.load_auto("cwn", files)
    assert back is not None and back["confirmed"] == confirmed and back["mode"] == "cwn"
    b2 = SideItem("k2", "G", "1A02", "changed", "Time changed", [SideRow(["Time", "0600", "0615"], "changed")])
    kept, changed = P.reconcile(confirmed, [a, b2])
    assert kept == {"k1": confirmed["k1"]} and changed == {"k2"}
    assert P.comparison_id("cwn", files) != P.comparison_id("prints", files)
    assert os.path.dirname(path) == P.autosave_folder()
    bad = tmp_path / "bad.json"
    bad.write_text("{}")
    try:
        P.load(str(bad))
    except ValueError as exc:
        assert "not a Side by side progress file" in str(exc)
    else:
        raise AssertionError("an unrelated file was loaded")
    out = str(tmp_path / "e.xlsx")
    export(out, SideResult("t", ["Field", "Original", "Updated"], [a, b]), [a, b], "All", "", {"k1"})
    import openpyxl
    ws = openpyxl.load_workbook(out)["Trains Listed"]
    assert [ws.cell(r, 6).value for r in (2, 3)] == ["Yes", None]


def test_progress_files_unused_for_a_year_are_removed_but_never_the_open_one(tmp_path, monkeypatch):
    """Side by side's progress saved automatically (one file per comparison ever opened) is pruned: a file not saved
    or opened for a year goes, the comparison being opened never does, and opening one counts as using it."""
    import time

    from rstools.sidebyside import progress as P
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    year_ago = time.time() - (P.KEEP_DAYS + 1) * 86400
    files = {"a": [str(tmp_path / "x.xlsx")], "b": [str(tmp_path / "y.xlsx")]}
    other = {"a": [str(tmp_path / "old.xlsx")], "b": [str(tmp_path / "y.xlsx")]}
    recent = {"a": [str(tmp_path / "new.xlsx")], "b": [str(tmp_path / "y.xlsx")]}
    mine, old, new = P.autosave_path("cwn", files), P.autosave_path("cwn", other), P.autosave_path("cwn", recent)
    for path, which in ((mine, files), (old, other), (new, recent)):
        assert P.save(path, "cwn", which, {"k1": "v2:x"})
    for path in (mine, old):
        os.utime(path, (year_ago, year_ago))
    notes = os.path.join(P.autosave_folder(), "notes.txt")                 # (not a progress file: left alone)
    with open(notes, "w") as fh:
        fh.write("x")
    os.utime(notes, (year_ago, year_ago))
    back = P.load_auto("cwn", files)                                        # (opening this comparison...)
    assert back is not None and back["confirmed"] == {"k1": "v2:x"}         # (...keeps its file, though a year old,
    assert os.path.exists(mine) and os.path.getmtime(mine) > year_ago + 86400   # and counts as using it)
    assert not os.path.exists(old) and os.path.exists(new) and os.path.exists(notes)
    os.utime(mine, (year_ago, year_ago))
    assert P.prune(keep=mine) == 0 and os.path.exists(mine)                 # (the open comparison is never removed)
    assert P.prune() == 1 and not os.path.exists(mine)
    assert P.prune(folder=str(tmp_path / "missing")) == 0


def test_live_cwn_ignores_spacing_like_the_report(tmp_path):
    """Live CWN compares free text ignoring spacing, as Stock Tools does by default, and shows a changed
    Start/Call/Pass value as a row."""
    import test_compare as t
    from rstools.sidebyside.adapters import compute
    d = str(tmp_path)
    t.make(os.path.join(d, "a.xlsx"), t.BTN_ORIG, t.VIC_ORIG)
    rows = [list(r) for r in t.BTN_ORIG]
    rows[0][4] = "Victoria "                                  # trailing space only
    rows[2][14] = "P"
    t.make(os.path.join(d, "b.xlsx"), rows, t.VIC_ORIG)
    res = compute("cwn", {"a": [os.path.join(d, "a.xlsx")], "b": [os.path.join(d, "b.xlsx")]})
    by = {i.label: i for i in res.items}
    assert by["1A01BT"].state == "same"
    assert any(r.state == "changed" and r.cells[1:] == ["S", "P"] for r in by["2C02BT"].rows), by["2C02BT"].rows


def test_live_prints_status_names_the_kind_of_change_and_header_timing_checks():
    import copy
    sys.path.insert(0, os.path.dirname(__file__))
    from test_timetable import ATTUNE, write_attune_pdf
    from rstools.sidebyside.adapters import compute
    timing, other = copy.deepcopy(ATTUNE), copy.deepcopy(ATTUNE)
    timing[0]["rows"][2] = ("HYWRDSH", "Haywards Heath", "05a52½", "05p54½", "05.53", "05.54", "1:00", "T", "4")
    other[1]["days"] = "SX"                                                     # the header: days run
    other[0]["rows"][3] = ("ECROYDN", "East Croydon", "06a18½", "06.20", "06.19", "06.20", "1:30", "TW", "1")
    with tempfile.TemporaryDirectory() as d:
        a, t, o = (os.path.join(d, f"{n}.pdf") for n in "ato")
        write_attune_pdf(a)
        write_attune_pdf(t, timing)
        write_attune_pdf(o, other)
        by = lambda res, head: next(i for i in res.items if i.label.startswith(head))
        res = compute("prints", {"a": [a], "b": [t]})
        assert by(res, "1H05").status == "Timing change" and by(res, "1H05").state == "changed"
        res = compute("prints", {"a": [a], "b": [t]}, timing=False)                 # timing not checked
        assert by(res, "1H05").state == "same" and by(res, "1H05").status == "No change"
        assert any("Not checked: timing" in n for n in res.warnings)
        grey = [r for r in by(res, "1H05").rows if "Time changed" in r.cells[-1]]
        assert grey and all(r.state == "muted" for r in grey)                       # still shown, in grey
        res = compute("prints", {"a": [a], "b": [o]})
        assert by(res, "1H05").status == "Activity change"
        assert by(res, "5H07").status == "Days run change"
        res = compute("prints", {"a": [a], "b": [o]}, header=False)
        assert by(res, "5H07").state == "same" and by(res, "1H05").status == "Activity change"


def test_live_berthing_cells_side_by_side(tmp_path):
    """Each changed berth lists its cells side by side: changed, added and removed cells marked, unchanged ones in
    column order between them; berths with no difference are not listed. The export carries the rows."""
    import openpyxl
    import test_berthing as tb
    from rstools.sidebyside.adapters import compute
    from rstools.sidebyside.export import export
    old, new = str(tmp_path / "old.xlsx"), str(tmp_path / "new.xlsx")
    tb.make_chart(old)
    tb.make_chart(new)
    wb = openpyxl.load_workbook(old)
    wb["Brighton"]["D2"], wb["Brighton"]["E2"] = "4 387 0510", "4 377 0600"
    wb.save(old)
    wb = openpyxl.load_workbook(new)
    wb["Brighton"]["D2"], wb["Brighton"]["F2"] = "4 387 0520", "4 387 0700"
    wb.save(new)
    res = compute("berthing", {"a": [old], "b": [new]})
    assert [(i.group, i.label) for i in res.items] == [("Brighton \u2013 Platform 1", "Plat 1")]  # Hove Yard: no change
    item = res.items[0]
    assert item.state == "changed" and item.status == "3 cells: 1 changed, 1 added, 1 removed"
    assert [(r.cells, r.state) for r in item.rows] == [
        (["FRI FINISH", "4 387 0000", "4 387 0000"], "same"),
        (["SAT START", "4 387 0510", "4 387 0520"], "changed"),
        (["SAT FINISH", "4 377 0600", ""], "removed"),
        (["SUN START", "", "4 387 0700"], "added")]
    assert res.columns == ["Column", "Original chart", "Updated chart"]
    out = str(tmp_path / "live.xlsx")
    export(out, res, res.items, "All", "")
    text = " ".join(str(c) for ws in openpyxl.load_workbook(out) for r in ws.iter_rows(values_only=True) for c in r)
    assert "4 387 0520" in text and "4 387 0700" in text and "4 377 0600" in text
    import shutil
    copy = shutil.copy(old, str(tmp_path / "copy.xlsx"))
    same = compute("berthing", {"a": [old], "b": [copy]})                 # unchanged charts: nothing listed
    assert same.items == [] and same.warnings == ["No differences between the charts."]


def test_live_berthing_rows_stay_in_chart_column_order(tmp_path):
    """An added cell goes in its own column's place, between the unchanged cells either side of it."""
    import openpyxl
    import test_berthing as tb
    from rstools.sidebyside.adapters import compute
    old, new = str(tmp_path / "old.xlsx"), str(tmp_path / "new.xlsx")
    tb.make_chart(old)
    tb.make_chart(new)
    for path, extra in ((old, {}), (new, {"L2": "4 387 0700"})):
        wb = openpyxl.load_workbook(path)
        wb["Brighton"]["H2"] = "4 387 0900"
        for ref, text in extra.items():
            wb["Brighton"][ref] = text
        wb.save(path)
    rows = compute("berthing", {"a": [old], "b": [new]}).items[0].rows
    heads = [r.cells[0] for r in rows]
    assert heads == ["FRI FINISH", "MON START", "WED START"], heads
    assert [r.state for r in rows] == ["same", "same", "added"]


def test_live_new_round_on_a_comparison_cwn(tmp_path):
    """'Add a new round': only what changed since the earlier comparison's updated CWN is shown."""
    import test_compare as t
    from cwn_compare.engine import run
    from cwn_compare.options import Options
    from rstools.sidebyside.adapters import compute
    d = str(tmp_path)
    a, b, c = (os.path.join(d, n) for n in ("a.xlsx", "b.xlsx", "c.xlsx"))
    t.make(a, t.BTN_ORIG, t.VIC_ORIG)
    btn, vic = t._upd_rows()
    t.make(b, btn, vic)
    first = run(Options(original=a, updated=b, output_dir=d, output_name="round1"))
    btn2 = [list(r) for r in btn]
    btn2[0][3] = "5"                                     # 1A01BT platform changed in round 2 only
    t.make(c, btn2, vic)
    res = compute("cwn_round", {"a": [first["cwn"]], "b": [c]})
    changed = {i.label for i in res.items if i.state != "same"}
    assert changed == {"1A01BT"}, changed                # round 1's changes are not shown again
    import pytest
    from rstools.errors import SideError
    with pytest.raises(SideError, match="not a comparison CWN"):
        compute("cwn_round", {"a": [a], "b": [c]})
    for mode in ("cwn", "cwn_round"):                    # user run L17: refused as the updated CWN, as Stock Tools
        with pytest.raises(SideError, match="is a comparison CWN made by this app"):
            compute(mode, {"a": [first["cwn"] if mode == "cwn_round" else a], "b": [first["cwn"]]})


def test_live_berthing_round_and_capacity(tmp_path, monkeypatch):
    import copy
    import test_berthing as tb
    import test_statspack as ts
    from rstools.berthing import engine
    from rstools.sidebyside.adapters import compute
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    trains, diagrams = tb.base_plan()
    (tmp_path / "plan.xml").write_text(tb.xml(trains, diagrams))
    trains, diagrams = tb.base_plan(arrive="02:10:00")
    (tmp_path / "plan2.xml").write_text(tb.xml(trains, diagrams))
    tb.make_chart(str(tmp_path / "chart.xlsx"))
    first = engine.generate([str(tmp_path / "plan.xml")], str(tmp_path / "chart.xlsx"), str(tmp_path))
    res = compute("berth_round", {"a": [first.chart], "xa": [str(tmp_path / "plan.xml")],
                                  "xb": [str(tmp_path / "plan2.xml")]})
    assert [i.key for i in res.items] == ["Brighton|Plat 1"]             # the berth add_round highlights
    assert any(r.cells[2] == "4 387 02+10" for r in res.items[0].rows)
    same = compute("berth_round", {"a": [first.chart], "xa": [str(tmp_path / "plan.xml")],
                                   "xb": [str(tmp_path / "plan.xml")]})
    assert not same.items

    new = ts.setup_plan(str(tmp_path))
    old = copy.deepcopy(new)
    old.trent.diagrams = [x for x in old.trent.diagrams if not (x.depot == "BI" and 0 in x.days)]
    from rstools.statspack import engine as sp
    monkeypatch.setattr(sp, "load_plan", lambda inputs, log=None, **k: old if inputs.xml == "old.xml" else new)
    seats = {"kind": "Corridor", "groups": {"Corridor": "Brighton Main Line (East Croydon - Brighton)"},
             "corridor_dir": "both", "journey": ["", ""], "week": True, "window": False, "from": "07:00",
             "to": "10:00", "station": "", "direction": "both", "seating": True, "standing": True}
    cap = compute("capacity", {"xa": ["old.xml"], "ta": ["old.docx"], "xb": ["new.xml"], "tb": ["new.docx"]},
                  seats=seats)
    assert any(i.state == "added" and "1A02BI" in i.label for i in cap.items), [(i.group, i.label, i.state)
                                                                                for i in cap.items]
    seats["groups"] = {"Corridor": "Brighton Main Line (East Croydon \u2013 Brighton)"}      # (its name since 5.0.36)
    now = compute("capacity", {"xa": ["old.xml"], "ta": ["old.docx"], "xb": ["new.xml"], "tb": ["new.docx"]},
                  seats=seats)
    assert now.title == cap.title and [i.key for i in now.items] == [i.key for i in cap.items]


def _show(tab, files, keys=("k1", "k2")):
    """A CWN comparison of `files` shown in the tab, as when a run ends."""
    from rstools.sidebyside.model import SideItem, SideResult, SideRow
    tab.mode_box.show("cwn")
    tab._mode_changed()
    for k, v in files.items():
        tab.vars[k].set(v[0])
    items = [SideItem(k, "G", k.upper(), "changed", "Time changed", [SideRow(["Time", "0500", "0510"], "changed")])
             for k in keys]
    tab._loaded("cwn", SideResult("t", ["Field", "Original", "Updated"], items), False, {}, None, files)


def test_progress_saves_are_written_in_order_and_bad_files_refused(tmp_path):
    """LOW-43: saves made one after another are written in that order; LOW-44: a progress file with the wrong
    types is refused (or its bad parts left out), not a TypeError."""
    import json
    from rstools.sidebyside import progress as P
    path = str(tmp_path / "p.json")
    s = P.Saver()
    for n in range(20):
        s.save(path, "cwn", {"a": ["x"]}, {f"k{n}": "f"})
    s.close()
    assert P.load(path)["confirmed"] == {"k19": "f"}
    bad = tmp_path / "bad.json"
    bad.write_text(json.dumps({"kind": "live_progress", "changed": 5, "mode": 3, "files": "x", "confirmed": []}))
    got = P.load(str(bad))
    assert (got["changed"], got["mode"], got["files"], got["confirmed"]) == ([], "", {}, {})


def test_live_parity_counts(tmp_path):
    """MED-15 / MED-16 / TEST-36: Side by side compares two plans' stats with the Stats Pack tab's days, fleets and
    mileage flag, matching rows as the report does: it marks as many cells as the report lists differences, and
    the mileage rises the report flags are issues."""
    import test_statspack as ts
    from rstools.sidebyside.adapters import compute
    from rstools.sidebyside.model import ISSUE
    from rstools.statspack.compare import CompareOptions
    from rstools.statspack.engine import PackOptions, compare_plans
    d = str(tmp_path)
    old, new = ts.setup_plan(d, "old"), ts.setup_plan(d, "new", extra_miles=5.0)
    files = {"xa": [os.path.join(d, "old.xml")], "ta": [os.path.join(d, "old.docx")],
             "xb": [os.path.join(d, "new.xml")], "tb": [os.path.join(d, "new.docx")]}

    def marked(res):
        return sum(1 if i.state in ("added", "removed") else sum(r.state in ("changed", ISSUE) for r in i.rows)
                   for i in res.items)
    for days, flag in (([0], 2.0), ([0, 1], None)):
        o = PackOptions(days=days, operators={"SNGX", "TLGN"}, fleets={"377/4"}, output_dir=d,
                        output_name=f"cmp{len(days)}", compare=CompareOptions(flag_miles=flag))
        _p, _w, n = compare_plans(old, new, o, "test")
        res = compute("sp_plans", files, pack={"days": days, "operators": ["SNGX", "TLGN"], "fleets": ["377/4"],
                                               "flag_miles": flag})
        assert marked(res) == n > 0
        groups = {i.group.split(" \u2013 ")[0] for i in res.items}
        assert groups == ({"MO"} if days == [0] else {"Week", "MO", "TO"})          # only the days ticked
        assert not any("700/0" in i.label for i in res.items if "Mileage by Unit" in i.group)   # fleets ticked
        assert any(i.state == ISSUE and "up by more than 2 miles" in i.status for i in res.items) == bool(flag)
    plain = compute("sp_plans", files)                                                # nothing narrowed: as before
    assert {i.group.split(" \u2013 ")[0] for i in plain.items} == {"Week", "MO", "TO"}
    assert any("700/0" in i.label for i in plain.items if "Mileage by Unit" in i.group)


def test_unticked_timing_rows_are_greyed_in_timetables(tmp_path):
    """LOW-39: with timing differences unticked, a timetable train's time rows are greyed (as on train prints),
    not coloured as changes."""
    import test_timetable as tt
    from rstools.sidebyside.adapters import compute
    d = str(tmp_path)
    g, n = tt._books(d)
    res = compute("timetables", {"a": [g], "b": [n]}, timing=False)
    by = {i.label.split()[0]: i for i in res.items}
    assert by["1A03"].state == "same"
    assert not [r for r in by["1A03"].rows if r.state == "changed"]
    assert any(r.cells[4] == "Time mismatch" and r.state == "muted" for r in by["1A03"].rows)


def test_live_step_in_check_by_eye_mode():
    """MED-17 / TEST-32: Next and Previous visit every listed train when differences are not checked (PAIRED) or
    the list shows trains with no differences; with differences checked they skip to the next difference."""
    from rstools.sidebyside.model import step_target
    keys = ["a", "b", "c", "d"]
    diff = {"a": "same", "b": "changed", "c": "same", "d": "added"}
    assert step_target(keys, diff, "b", 1) == "d" and step_target(keys, diff, "d", 1) == "b"
    assert step_target(keys, diff, "b", -1) == "d"
    assert step_target(keys, diff, "a", 1, every=True) == "b" and step_target(keys, diff, "b", 1, every=True) == "c"
    paired = dict.fromkeys(keys, "paired")
    assert step_target(keys, paired, "", 1) == "a" and step_target(keys, paired, "a", -1) == "d"
    assert step_target(keys, dict.fromkeys(keys, "same"), "c", 1) == "d"       # 'Unchanged' filter
    assert step_target([], {}, "", 1) is None


def test_live_export_type_name_and_labels_and_repeated_keys(tmp_path):
    """LOW-50: an export is Excel, PDF or Word whatever ending is typed, and never written over an existing file;
    LOW-51: a paired train shows 'Paired (check by eye)'; LOW-53: two items with one key are both listed."""
    import openpyxl
    from rstools.sidebyside.export import export, export_path
    from rstools.sidebyside.model import SideItem, SideResult, SideRow, PAIRED
    (tmp_path / "x.xlsx").write_bytes(b"keep")
    assert export_path(str(tmp_path / "x.xlsx")) == str(tmp_path / "x (2).xlsx")
    assert export_path(str(tmp_path / "x.csv")) == str(tmp_path / "x.csv.xlsx")
    assert export_path(str(tmp_path / "y.PDF")) == str(tmp_path / "y.pdf")
    assert (tmp_path / "x.xlsx").read_bytes() == b"keep"
    rows = [SideRow(["Time", "0500", "0500"])]
    res = SideResult("t", ["Field", "Original", "Updated"],
                     [SideItem("k", "G", "1A01", PAIRED, "Paired", rows),
                      SideItem("k", "G", "1A01", "same", "x", rows)])
    assert [i.key for i in res.items] == ["k", "k#2"]
    out = export_path(str(tmp_path / "e.xlsx"))
    export(out, res, res.items, "All", "")
    ws = openpyxl.load_workbook(out)["Trains Listed"]
    assert ws.cell(2, 3).value == "Paired (check by eye)"


def test_detail_columns_sized_for_most_values_not_the_longest():
    """UI audit C5: one long value no longer widens its column (and pushes the next one across the pane); the
    last column, which takes the spare width anyway, still fits its longest value. The window measures the texts
    chosen in its own font (characters differ in width)."""
    from rstools.sidebyside.listing import typical_texts
    texts = ["8 chars."] * 28 + ["x" * 60, "y" * 70]
    assert typical_texts("Timetable", texts) == ["Timetable", "8 chars."]
    assert typical_texts("Detail", texts, last=True)[:2] == ["Detail", "y" * 70]
    assert typical_texts("Item", []) == ["Item"]
    mixed = ["WWWW", "iiii", "ab"] * 4
    assert set(typical_texts("Item", mixed)[1:]) == {"WWWW", "iiii", "ab"}      # several kept: widths differ


def test_live_tpr_check_shows_the_checks_notes(monkeypatch):
    """The TPR check's notes (headways not checked, PDFs read) are Side by side's notes too, as Timing Tools logs them;
    the report's 'Not checked' sheet is not named, as Side by side has none."""
    from rstools.sidebyside import adapters
    from rstools.timetable import engine, tprcheck
    res = tprcheck.TPRResult([], [], ["A-B"], [], 3, 0, ["Read 1 PDF."])
    monkeypatch.setattr(engine, "compare_files", lambda *a, **k: res)
    got = adapters.tpr_check("p.xml", ["t.pdf"], lambda _m: None)
    assert got.warnings[0] == "Read 1 PDF." and "not checked." in got.warnings[1]
    assert not any("Not checked" in w for w in got.warnings)


def test_the_merge_check_in_side_by_side_takes_the_vpt_and_lists_the_near_misses(tmp_path, monkeypatch):
    """The day merge check's VPT and near misses moved into the merge check (stage 1 of the plan to 5.0): Side by
    side's merge check takes the same plan's VPT and has a Nearly the same item for each pair one thing apart."""
    import test_daymerge as td
    from rstools.sidebyside import choices
    from rstools.sidebyside.adapters import MODE_GROUPS, compute
    from rstools.statspack import merges as M
    monkeypatch.setattr(M, "_crew_turns", lambda: [])
    live = dict(t for _g, group in MODE_GROUPS for t in group)
    assert "daymerge" not in live
    xml, vpt = td.write_xml(tmp_path / "p.xml"), td.write_vpt(tmp_path / "p.vpt")
    files, problem = choices.files_for_run("sp_merges", {"xa": xml, "tb": vpt, "xb": ""})
    assert problem == "" and files == {"xa": [xml], "tb": [vpt]}
    plain = compute("sp_merges", {"xa": [xml]})
    by = {(i.group, i.label): i for i in plain.items}
    assert by[("Train merges", "1A01XX")].status == "Could be one TWThO version"
    assert by[("Nearly the same", "1A02XX (train)")].status == "Differs only in platforms"
    both = compute("sp_merges", files)
    assert [i.status for i in both.items if i.group == "Train merges"] == ["Could be one TWO version"]
    assert "1A01XX (train)" in {i.label for i in both.items if i.group == "Nearly the same"}


def test_audit5_fuzz_a_progress_file_nested_too_deeply_is_refused_plainly(tmp_path):
    """Audit 5 fuzz, live progress: JSON nested past Python's decoder (RecursionError) gives load's own ValueError."""
    import pytest

    from rstools.sidebyside import progress as P
    path = tmp_path / "progress.json"
    path.write_text("[" * 200_000 + "]" * 200_000, encoding="utf-8")
    with pytest.raises(ValueError) as got:
        P.load(str(path))
    assert str(got.value) == "The progress file could not be read. Choose a progress file saved by Side by side."


def _marked_rows(tmp_path, change, **kw):
    """The rows Side by side marks on 1A01BT (two coupled units) and 2U08BT (one unit) after `change(rows)`."""
    import test_compare as t
    from rstools.sidebyside.adapters import compute
    a, b = str(tmp_path / "a.xlsx"), str(tmp_path / "b.xlsx")
    t.make(a, t.BTN_ORIG, t.VIC_ORIG)
    rows = [list(r) for r in t.BTN_ORIG]
    change(rows)
    t.make(b, rows, t.VIC_ORIG)
    items = {i.label: i for i in compute("cwn", {"a": [a], "b": [b]}, **kw).items}
    assert items["1N04CT"].state == "same"
    return {k: [r.cells for r in items[k].rows if r.state == "changed"] for k in ("1A01BT", "2U08BT")}


def test_the_first_units_changes_are_marked_on_the_main_row(tmp_path):
    """5.0.55: a change to the first (or only) unit is on the train's main row, where only the unit diagram's was
    marked: the train was listed as changed with nothing coloured."""
    def stock(rows):
        rows[0][5] = "(700/0"                      # the first of 1A01BT's two units
        rows[5][5] = "377/4"                       # 2U08BT's only unit
    assert _marked_rows(tmp_path, stock) == {"1A01BT": [["Unit / stock", "(377/4", "(700/0"]],
                                             "2U08BT": [["Unit / stock", "387/3", "377/4"]]}

    def berths(rows):
        rows[0][7] = "BTN"
        rows[5][6] = "LVR"
    assert _marked_rows(tmp_path, berths) == {"1A01BT": [["PM berth", "XBI", "BTN"]],
                                              "2U08BT": [["AM berth", "", "LVR"]]}

    def second(rows):
        rows[1][5] = "(700/0"                      # the other unit has a row of its own, as before
    got = _marked_rows(tmp_path, second)
    assert [c[0] for c in got["1A01BT"]] == ["Unit"] and "700/0" in got["1A01BT"][0][2] and not got["2U08BT"]
