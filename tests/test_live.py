"""Live View: every comparison laid out train by train, agreeing with the reports."""
from pathlib import Path
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


def test_live_view_uses_only_public_engine_functions():
    """IMP-09: Live View reaches the engines through their public functions only, so renaming a private helper in
    an engine cannot silently break it."""
    import ast
    src = Path(__file__).resolve().parents[1] / "rstools" / "live" / "adapters.py"
    private = [f"{node.module}.{a.name} (line {node.lineno})" for node in ast.walk(ast.parse(src.read_text("utf-8")))
               if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] in (
                   "rstools", "cwn_compare") and not node.module.startswith("rstools.live")
               for a in node.names if a.name.startswith("_") and not a.name.endswith("__")]   # (not __version__)
    assert not private, private


def test_live_cwn_matches_report_and_days(tmp_path):
    import test_compare as t
    from rstools.live.adapters import compute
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
    Live View highlights only the line that really differs, never lines that merely moved."""
    import test_compare as t
    from rstools.live.adapters import compute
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
    from cwn_compare import meta
    from rstools.live import adapters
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
    from rstools.live.adapters import compute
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
    from rstools.live.adapters import compute
    d = str(tmp_path)
    p = os.path.join(d, "p.pdf")
    tt.write_attune_pdf(p)
    res = compute("prints", {"a": [p], "b": [p]})
    assert {i.state for i in res.items} == {"same"} and len(res.items) == 2       # no false differences


def test_live_export_all_formats(tmp_path):
    import openpyxl
    import test_timetable as tt
    from rstools.live.adapters import compute
    from rstools.live.export import export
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
    """Big files are read in helper processes: every Live View reader must work there (a reader defined
    inside a function cannot be sent to a helper - this once broke the CWN Live View)."""
    import test_compare as t
    import test_timetable as tt
    from rstools.live import adapters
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
    from rstools.live.model import ADDED, CHANGED, PAIRED, REMOVED, SAME, LiveItem, LiveResult, LiveRow, view
    items = [LiveItem("1", "g", "1A01", SAME, "No change", [LiveRow(["x", "x"])]),
             LiveItem("2", "g", "1A02", CHANGED, "Time changed", [LiveRow(["0700", "0705"], CHANGED)], ["Time"]),
             LiveItem("3", "g", "1A03", REMOVED, "Missing", [LiveRow(["a", ""], REMOVED)]),
             LiveItem("4", "g", "1A04", ADDED, "Added", [LiveRow(["", "b"], ADDED)])]
    res = LiveResult("t", ["A", "B"], items)
    assert view(res) is res
    assert [i.label for i in view(res, ignore_source_only=True).items] == ["1A01", "1A02", "1A04"]
    paired = view(res, check=False)
    states = {i.label: i.state for i in paired.items}
    assert states == {"1A01": PAIRED, "1A02": PAIRED, "1A03": REMOVED, "1A04": ADDED}   # nothing lost
    changed = next(i for i in paired.items if i.label == "1A02")
    assert changed.notes == [] and all(r.state == SAME for r in changed.rows)
    assert [i.label for i in view(res, True, False).items] == ["1A01", "1A02", "1A04"]


def test_live_f3_prints_side_by_side():
    """Two Attune (F3) prints: laid out like the timetable comparison, with the train details on top and
    the prints' own details (platform, activity codes...) by each call; the report has the same layout."""
    import copy
    import openpyxl
    sys.path.insert(0, os.path.dirname(__file__))
    from test_timetable import ATTUNE, write_attune_pdf
    from rstools.live.adapters import compute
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
    from rstools.live.adapters import compute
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
    from rstools.live.adapters import compute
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
    """Section 4 and TPR documents, the Section 4 check, berthing charts and unit reports in the Live View, using
    the same engines as their tabs."""
    import test_timetable as tt
    from rstools.live.adapters import compute
    d = str(tmp_path)
    f = tt.write_rule_docs(d)
    s4 = compute("s4docs", {"a": [f["s4_old"]], "b": [f["s4_new"]]})
    by = {i.label: i for i in s4.items}
    mid = by["100.1 MID WEEK - Down and Up BLOCKED"]
    assert mid.state == "changed" and by["100.3 SUN/MON - BLOCKED"].state == "added"
    assert by["100.2 WEEK END - BLOCKED"].state == "removed"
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


def test_live_berthing_and_units(tmp_path, monkeypatch):
    import openpyxl
    import test_berthing as tb
    import test_statspack as ts
    from rstools.live.adapters import compute
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    old, new = str(tmp_path / "old.xlsx"), str(tmp_path / "new.xlsx")
    tb.make_chart(old)
    tb.make_chart(new)
    wb = openpyxl.load_workbook(new)
    wb["Brighton"]["D2"] = "4 387 0510"
    wb.save(new)
    res = compute("berthing", {"a": [old], "b": [new]})
    assert len(res.items) == 1 and res.items[0].state in ("changed", "added")
    assert res.items[0].group == "Brighton - Platform 1"                      # the location is named...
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
    from rstools.live import progress as P
    from rstools.live.export import export
    from rstools.live.model import LiveItem, LiveResult, LiveRow
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    a = LiveItem("k1", "G", "1A01", "same", "No change", [LiveRow(["Time", "0500", "0500"])])
    b = LiveItem("k2", "G", "1A02", "changed", "Time changed", [LiveRow(["Time", "0600", "0610"], "changed")])
    files = {"a": [str(tmp_path / "x.xlsx")], "b": [str(tmp_path / "y.xlsx")]}
    confirmed = {"k1": P.fingerprint(a), "k2": P.fingerprint(b)}
    path = P.autosave_path("cwn", files)
    assert P.save(path, "cwn", files, confirmed, {"check": True})
    back = P.load_auto("cwn", files)
    assert back is not None and back["confirmed"] == confirmed and back["mode"] == "cwn"
    b2 = LiveItem("k2", "G", "1A02", "changed", "Time changed", [LiveRow(["Time", "0600", "0615"], "changed")])
    kept, changed = P.reconcile(confirmed, [a, b2])
    assert kept == {"k1": confirmed["k1"]} and changed == {"k2"}
    assert P.comparison_id("cwn", files) != P.comparison_id("prints", files)
    bad = tmp_path / "bad.json"
    bad.write_text("{}")
    try:
        P.load(str(bad))
    except ValueError as exc:
        assert "not a Live View progress file" in str(exc)
    else:
        raise AssertionError("an unrelated file was loaded")
    out = str(tmp_path / "e.xlsx")
    export(out, LiveResult("t", ["Field", "Original", "Updated"], [a, b]), [a, b], "All", "", {"k1"})
    import openpyxl
    ws = openpyxl.load_workbook(out)["Trains Listed"]
    assert [ws.cell(r, 6).value for r in (2, 3)] == ["Yes", None]


def test_live_cwn_ignores_spacing_like_the_report(tmp_path):
    """Live CWN compares free text ignoring spacing, as Stock Tools does by default, and shows a changed
    Start/Call/Pass value as a row."""
    import test_compare as t
    from rstools.live.adapters import compute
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
    from rstools.live.adapters import compute
    timing, other = copy.deepcopy(ATTUNE), copy.deepcopy(ATTUNE)
    timing[0]["rows"][2] = ("HYWRDSH", "Haywards Heath", "05a52½", "05p54½", "05.53", "05.54", "1:00", "T", "4")
    other[1]["days"] = "SX"                                                     # the header: days run
    other[0]["rows"][3] = ("ECROYDN", "East Croydon", "06a18½", "06.20", "06.19", "06.20", "1:30", "TW", "1")
    with tempfile.TemporaryDirectory() as d:
        a, t, o = (os.path.join(d, f"{n}.pdf") for n in "ato")
        write_attune_pdf(a)
        write_attune_pdf(t, timing)
        write_attune_pdf(o, other)
        by = lambda res, head: next(i for i in res.items if i.label.startswith(head))          # noqa: E731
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


def test_live_berthing_cells_side_by_side(tmp_path, monkeypatch):
    """Each changed berth lists its cells side by side: changed, added and removed cells marked, unchanged ones in
    column order between them; berths with no difference are not listed. The export carries the rows."""
    import openpyxl
    import test_berthing as tb
    from rstools.live.adapters import compute
    from rstools.live.export import export
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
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
    assert [(i.group, i.label) for i in res.items] == [("Brighton - Platform 1", "Plat 1")]   # Hove Yard: no change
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


def test_live_window_geometry_falls_back_when_off_screen():
    from rstools.live.popout import fit_geometry, parse_geometry
    desk = (-1920, 0, 3286, 1080)                         # a monitor left of the main 1366 x 768 one
    assert parse_geometry("1200x800+-1900+10") == (1200, 800, -1900, 10)
    assert parse_geometry("rubbish") is None and parse_geometry("") is None
    assert fit_geometry("1200x800+-1900+10", desk, (1366, 768)) == "1200x800+-1900+10"    # on the left monitor
    assert fit_geometry("1200x800+100+50", desk, (1366, 768)) == "1200x800+100+50"
    default = fit_geometry("", desk, (1366, 768))
    assert default == "1326x688+20+26"                   # the default size, cut to fit the screen
    assert fit_geometry("1200x800+-1900+10", (0, 0, 1366, 768), (1366, 768)) == default   # that monitor is gone
    assert fit_geometry("1200x800+5000+10", desk, (1366, 768)) == default
    assert fit_geometry("100x80+10+10", desk, (1366, 768)) == default                     # too small to use
    assert fit_geometry("1200x800+100+-500", desk, (1366, 768)) == default                # title bar off the top


def test_live_view_pops_out_and_comes_back(tmp_path, monkeypatch):
    """The Live View moves into its own window keeping its comparison and selection, goes full screen and back,
    and returns to its tab; the window's place is kept in the settings."""
    import pytest
    tk = pytest.importorskip("tkinter")
    from rstools.live.model import LiveItem, LiveResult, LiveRow
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    from cwn_compare import gui
    try:
        app = gui.App()
    except tk.TclError:
        pytest.skip("no display")
    try:
        tab, win = app.live_tab, app.live_window
        app.notebook.select(app.live_page)                # the tab the user presses Pop out on
        app.update()
        items = [LiveItem("k1", "G", "1A01", "changed", "Time changed", [LiveRow(["Time", "0500", "0510"],
                                                                                 "changed")]),
                 LiveItem("k2", "G", "1A02", "changed", "Time changed", [LiveRow(["Time", "0600", "0610"],
                                                                                 "changed")])]
        tab._loaded(tab.mode(), LiveResult("t", ["Field", "Original", "Updated"], items), False, {}, None, {})
        app.update()
        before = tab.listv.get_children()
        assert len(before) == 2
        tab.listv.selection_set(before[-1])
        assert win.pop_out()
        app.update()
        assert win.out and tab.pop_btn.cget("text") == "Bring back"
        assert str(app.tk.call("wm", "title", str(win.holder))) == "Train Planning Tools - Live View"
        assert win.note.winfo_ismapped()
        # only the results are in the window: the task, files and Compare stay in the main window
        assert win.holder is tab.out_holder and tab.listv.winfo_toplevel() is not app
        assert tab.mode_box.winfo_toplevel() is app and tab.run_btn.winfo_toplevel() is app
        assert tab.listv.get_children() == before and tab.listv.selection() == (before[-1],)
        assert tab.full_btn.winfo_ismapped() and tab.top_cb.winfo_ismapped()
        win.toggle_fullscreen()
        app.update()
        win.toggle_fullscreen()
        assert not win.fullscreen
        win.set_on_top(True)
        assert app.opts.live_window_on_top
        win.set_on_top(False)
        app.tk.call("wm", "geometry", str(win.holder), "900x600+40+30")
        app.update()
        win.bring_back()
        app.update()
        assert not win.out and tab.winfo_ismapped() and not win.note.winfo_ismapped()
        assert tab.pop_btn.cget("text") == "Pop out" and not tab.full_btn.winfo_ismapped()
        assert tab.listv.get_children() == before
        assert app.opts.live_window.startswith("900x600")
        win.toggle()                                    # Ctrl+Shift+P does the same
        assert win.out
        win.toggle()
        assert not win.out
    finally:
        app._on_close(ask=False)


def test_live_berthing_rows_stay_in_chart_column_order(tmp_path, monkeypatch):
    """An added cell goes in its own column's place, between the unchanged cells either side of it."""
    import openpyxl
    import test_berthing as tb
    from rstools.live.adapters import compute
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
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


def test_live_output_display_options(tmp_path, monkeypatch):
    """Layout, changed rows only, text size and the hidden train list work in the tab and the window, and are
    kept in the settings."""
    import pytest
    tk = pytest.importorskip("tkinter")
    from rstools.live.model import LiveItem, LiveResult, LiveRow
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    from cwn_compare import gui
    try:
        app = gui.App()
    except tk.TclError:
        pytest.skip("no display")
    try:
        tab = app.live_tab
        app.notebook.select(app.live_page)
        rows = [LiveRow(["Time", "0500", "0510"], "changed"), LiveRow(["Platform", "4", "4"], "same"),
                LiveRow(["Dest", "Hove", "Hove"], "same")]
        tab._loaded(tab.mode(), LiveResult("t", ["Field", "Original", "Updated"],
                                           [LiveItem("k1", "G", "1A01", "changed", "Time changed", rows),
                                            LiveItem("k2", "G", "1A02", "changed", "Time changed", rows)]),
                    False, {}, None, {})
        app.update()
        tab.listv.selection_set("k1")
        app.update()
        assert len(tab.detail.get_children()) == 3
        # IMP-15: the kind of change is a mark shown first, not only a colour
        assert str(tab.detail.tk.splitlist(tab.detail.cget("displaycolumns"))[0]) == "mark"
        assert [tab.detail.item(i, "values")[-1] for i in tab.detail.get_children()] == ["~", "", ""]
        tab.changed_only.set(True)
        tab._display_changed()
        assert [tab.detail.item(i, "values")[0] for i in tab.detail.get_children()] == ["Time"]
        assert app.opts.live_changed_only
        tab.changed_only.set(False)
        tab._display_changed()
        assert len(tab.detail.get_children()) == 3
        # text size: its own font, within limits
        from tkinter import font
        before = font.nametofont("LiveText", tab).cget("size")
        tab.set_zoom(2)
        assert font.nametofont("LiveText", tab).cget("size") > before and app.opts.live_zoom == 2
        tab.set_zoom(99)
        assert tab.zoom == 5 and not tab.bigger_btn.instate(["!disabled"])
        tab.set_zoom(0)
        assert font.nametofont("LiveText", tab).cget("size") == before
        tab.set_display_ratio(2.0)                       # popped out on a display with twice the scaling
        assert font.nametofont("LiveText", tab).cget("size") >= before * 2 - 1
        tab.set_display_ratio(1.0)
        # layout: stacked, then side by side again; the selection stays
        tab.layout_box.set("Stacked")
        tab._layout_picked()
        app.update()
        assert str(tab.pane.cget("orient")) == "vertical" and app.opts.live_layout == "stacked"
        assert tab.listv.selection() == ("k1",)
        tab.layout_box.set("Side by side")
        tab._layout_picked()
        assert str(tab.pane.cget("orient")) == "horizontal"
        # hide the list: details only, Previous / Next still move through the trains
        tab.list_hidden.set(True)
        tab._list_visibility()
        app.update()
        assert str(tab.left) not in [str(p) for p in tab.pane.panes()] and app.opts.live_list_hidden
        tab.step(1)
        assert tab.listv.selection() == ("k2",)
        tab.list_hidden.set(False)
        tab._list_visibility()
        assert str(tab.left) in [str(p) for p in tab.pane.panes()]
    finally:
        app._on_close(ask=False)


def test_live_window_geometry_needs_a_real_monitor():
    """Monitors of different sizes leave parts of the desktop no monitor shows: a window saved there is not
    reopened there (its title bar would be out of reach)."""
    from rstools.live.popout import fit_geometry
    desk = (0, -400, 3286, 1480)                          # a tall monitor right of a 1366 x 768 laptop screen
    monitors = [(0, 0, 1366, 768), (1366, -400, 3286, 1080)]
    default = fit_geometry("", desk, (1366, 768), monitors)
    assert fit_geometry("1000x700+100+-300", desk, (1366, 768), monitors) == default     # above the laptop
    assert fit_geometry("1000x700+1500+-300", desk, (1366, 768), monitors) == "1000x700+1500+-300"


def test_live_new_round_on_a_comparison_cwn(tmp_path):
    """'Add a new round': only what changed since the earlier comparison's updated CWN is shown."""
    import test_compare as t
    from cwn_compare.engine import run
    from cwn_compare.options import Options
    from rstools.live.adapters import compute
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
    from rstools.errors import LiveError
    with pytest.raises(LiveError, match="not a comparison CWN"):
        compute("cwn_round", {"a": [a], "b": [c]})


def test_live_berthing_round_and_capacity(tmp_path, monkeypatch):
    import copy
    import test_berthing as tb
    import test_statspack as ts
    from rstools.berthing import engine
    from rstools.live.adapters import compute
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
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


def _live_app(tmp_path, monkeypatch):
    import pytest
    tk = pytest.importorskip("tkinter")
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    from cwn_compare import gui
    try:
        return gui.App()
    except tk.TclError:
        pytest.skip("no display")


def _show(tab, files, keys=("k1", "k2")):
    """A CWN comparison of `files` shown in the tab, as when a run ends."""
    from rstools.live.model import LiveItem, LiveResult, LiveRow
    tab.mode_box.show("cwn")
    tab._mode_changed()
    for k, v in files.items():
        tab.vars[k].set(v[0])
    items = [LiveItem(k, "G", k.upper(), "changed", "Time changed", [LiveRow(["Time", "0500", "0510"], "changed")])
             for k in keys]
    tab._loaded("cwn", LiveResult("t", ["Field", "Original", "Updated"], items), False, {}, None, files)


def test_live_load_progress_during_slow_run_keeps_previous_autosave(tmp_path, monkeypatch):
    """HIGH-07 / TEST-30: progress loaded for another comparison is never written into the autosave of the one on
    screen while its run is slow; Load progress is refused during a run."""
    import time as _t
    from rstools.live import gui_tab, progress as P
    app = _live_app(tmp_path, monkeypatch)
    try:
        tab = app.live_tab
        fa = {"a": [str(tmp_path / "a1.xlsx")], "b": [str(tmp_path / "a2.xlsx")]}
        fb = {"a": [str(tmp_path / "b1.xlsx")], "b": [str(tmp_path / "b2.xlsx")]}
        _show(tab, fa)
        tab.toggle_confirmed("k1")
        tab._autosave()
        before = Path(P.autosave_path("cwn", fa)).read_bytes()
        saved = str(tmp_path / "other.json")
        assert P.save(saved, "cwn", fb, {"k1": "x", "k2": "y"}, {"mode": "cwn"})
        told = []
        monkeypatch.setattr(gui_tab.messagebox, "showinfo", lambda *a, **k: told.append(a))
        monkeypatch.setattr(gui_tab.filedialog, "askopenfilename", lambda **k: saved)
        tab.running = True                                      # Load progress during a run: refused
        tab.load_progress()
        assert told and tab.confirmed.keys() == {"k1"}
        tab.running = False
        monkeypatch.setattr(tab, "run", lambda refresh=False: None)     # the new run is slow: not finished yet
        tab.load_progress()
        assert set(tab.confirmed) == {"k1", "k2"}
        _t.sleep(1.0)
        app.update()
        tab._saver.close()
        assert Path(P.autosave_path("cwn", fa)).read_bytes() == before
        assert not __import__("os").path.exists(P.autosave_path("cwn", fb))
        _show(tab, fb, keys=("k1", "k2", "k3"))                 # the run ends: the loaded ticks, saved for B
        tab._autosave()
        assert set(P.load_auto("cwn", fb)["confirmed"]) <= {"k1", "k2"}
    finally:
        app._on_close(ask=False)


def test_task_change_within_debounce(tmp_path, monkeypatch):
    """MED-19 / TEST-30: a tick made just before the task is changed is saved for the comparison it was made on,
    not under the new task's id."""
    from rstools.live import progress as P
    app = _live_app(tmp_path, monkeypatch)
    try:
        tab = app.live_tab
        fa = {"a": [str(tmp_path / "a1.xlsx")], "b": [str(tmp_path / "a2.xlsx")]}
        _show(tab, fa)
        tab.toggle_confirmed("k2")                              # the save is still waiting (0.8 s)...
        tab.mode_box.show("cwn_round")
        tab._mode_changed()                                     # ...when the task is changed
        tab._saver.close()
        assert set(P.load_auto("cwn", fa)["confirmed"]) == {"k2"}
        assert P.load_auto("cwn_round", fa) is None
    finally:
        app._on_close(ask=False)


def test_progress_saves_are_written_in_order_and_bad_files_refused(tmp_path):
    """LOW-43: saves made one after another are written in that order; LOW-44: a progress file with the wrong
    types is refused (or its bad parts left out), not a TypeError."""
    import json
    from rstools.live import progress as P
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


def test_live_parity_counts(tmp_path, monkeypatch):
    """MED-15 / MED-16 / TEST-36: Live View compares two plans' stats with the Stats Pack tab's days, fleets and
    mileage flag, matching rows as the report does: it marks as many cells as the report lists differences, and
    the mileage rises the report flags are issues."""
    import test_statspack as ts
    from rstools.live.adapters import compute
    from rstools.live.model import ISSUE
    from rstools.statspack.compare import CompareOptions
    from rstools.statspack.engine import PackOptions, compare_plans
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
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
        groups = {i.group.split(" - ")[0] for i in res.items}
        assert groups == ({"MO"} if days == [0] else {"Week", "MO", "TO"})          # only the days ticked
        assert not any("700/0" in i.label for i in res.items if "Mileage by Unit" in i.group)   # fleets ticked
        assert any(i.state == ISSUE and "up by more than 2 miles" in i.status for i in res.items) == bool(flag)
    plain = compute("sp_plans", files)                                                # nothing narrowed: as before
    assert {i.group.split(" - ")[0] for i in plain.items} == {"Week", "MO", "TO"}
    assert any("700/0" in i.label for i in plain.items if "Mileage by Unit" in i.group)


# every comparison task on the other tabs has a Live View task (IMP-10); the others make or change a file, so
# there is nothing to compare side by side, or (batch) compare whole folders, which Live View does not do
_LIVE_TASK = {"compare": "cwn", "cumulative": "cwn_round", "berth_compare": "berthing", "berth_round": "berth_round",
              "plans": "sp_plans", "packs": "sp_packs", "units": "units", "seats": "capacity", "section4": "s4check"}
_NOT_LIVE = {"batch": "two folders of CWNs: compare a pair in Live View",
             "work_berth": "makes a file", "add_others": "makes a file", "reorder": "makes a file",
             "berth_make": "makes a file", "berth_blank": "makes a file", "station": "makes a file",
             "create": "makes a file", "mileage": "makes a file"}


def test_every_comparison_task_has_a_live_view_task():
    """IMP-10: a task added to a tab must be given a Live View task (rstools.live.adapters.MODE_GROUPS) or be named
    here with the reason it has none, so Live View cannot silently fall behind the reports."""
    from cwn_compare.gui import STOCK_TASKS
    from rstools.live.adapters import MODE_GROUPS
    from rstools.statspack.gui_tab import TASK_GROUPS as STATS
    from rstools.timetable.gui_tab import TASK_GROUPS as TIMING
    live = {m for _g, tasks in MODE_GROUPS for m, _label in tasks}
    tasks = [m for m, _l in STOCK_TASKS] + [m for _g, ts in STATS + TIMING for m, _l in ts]
    for task in tasks:
        assert task in _NOT_LIVE or _LIVE_TASK.get(task, task) in live, f"{task}: no Live View task"
    assert set(_LIVE_TASK.values()) | {t for t in tasks if t not in _NOT_LIVE and t not in _LIVE_TASK} <= live


def test_unticked_timing_rows_are_greyed_in_timetables(tmp_path):
    """LOW-39: with timing differences unticked, a timetable train's time rows are greyed (as on train prints),
    not coloured as changes."""
    import test_timetable as tt
    from rstools.live.adapters import compute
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
    from rstools.live.model import step_target
    keys = ["a", "b", "c", "d"]
    diff = {"a": "same", "b": "changed", "c": "same", "d": "added"}
    assert step_target(keys, diff, "b", 1) == "d" and step_target(keys, diff, "d", 1) == "b"
    assert step_target(keys, diff, "b", -1) == "d"
    assert step_target(keys, diff, "a", 1, every=True) == "b" and step_target(keys, diff, "b", 1, every=True) == "c"
    paired = dict.fromkeys(keys, "paired")
    assert step_target(keys, paired, "", 1) == "a" and step_target(keys, paired, "a", -1) == "d"
    assert step_target(keys, dict.fromkeys(keys, "same"), "c", 1) == "d"       # 'Unchanged' filter
    assert step_target([], {}, "", 1) is None


def test_live_window_steps_by_eye_and_has_its_own_stop(tmp_path, monkeypatch):
    """MED-17, MED-18, LOW-40, LOW-41, LOW-42: by eye, Next goes to every train; popped out, the window has a
    status line, progress and Stop, Esc there stops a run, and F3 works; a run of an earlier task leaves the status
    'Ready'; the detail columns follow the text size."""
    from rstools.live.model import LiveItem, LiveResult, LiveRow
    app = _live_app(tmp_path, monkeypatch)
    try:
        tab, win = app.live_tab, app.live_window
        app.notebook.select(app.live_page)
        rows = [LiveRow(["Time", "0500", "0500"], "same")]
        items = [LiveItem(f"k{i}", "G", f"1A0{i}", "same", "No change", rows) for i in range(3)]
        tab.check_var.set(False)
        tab._loaded(tab.mode(), LiveResult("t", ["Field", "Original", "Updated"], items), False, {}, None, {})
        app.update()
        tab.filter_box.set("All")
        tab._fill_list()
        app.update()
        tab.listv.selection_set("k0")
        tab.step(1)
        assert tab.listv.selection() == ("k1",)
        # the detail column widths follow A+ (LOW-41)
        tab.listv.selection_set("k1")
        app.update()
        before = int(tab.detail.column("c0", "width"))
        tab.set_zoom(4)
        app.update()
        assert int(tab.detail.column("c0", "width")) > before
        tab.set_zoom(0)
        assert win.pop_out()
        app.update()
        assert tab.pop_strip.winfo_ismapped() and tab.pop_stop.instate(["disabled"])
        app.notebook.select(0)                                   # the main window shows another tab (LOW-42)
        app.update()
        tab._f3(1)
        assert tab.listv.selection() == ("k2",)
        tab.running = True                                       # Esc in the window stops a run (MED-18)
        stopped = []
        monkeypatch.setattr(tab, "stop_run", lambda *_a: stopped.append(1))
        win._escape()
        assert stopped
        tab.running = False
        tab.status.configure(text="Comparing...")
        assert tab.pop_status.cget("text") == "Comparing..."
        tab._loaded("prints" if tab.mode() != "prints" else "cwn", LiveResult("t", ["F"], []), False, {}, None, {})
        assert tab.status.cget("text").startswith("Ready") and tab.pop_status.cget("text").startswith("Ready")
        win.bring_back()
        app.update()
        assert not tab.pop_strip.winfo_ismapped()
    finally:
        app._on_close(ask=False)


def test_live_export_type_name_and_labels_and_repeated_keys(tmp_path):
    """LOW-50: an export is Excel, PDF or Word whatever ending is typed, and never written over an existing file;
    LOW-51: a paired train shows 'Paired (check by eye)'; LOW-53: two items with one key are both listed."""
    import openpyxl
    from rstools.live.export import export, export_path
    from rstools.live.model import LiveItem, LiveResult, LiveRow, PAIRED
    (tmp_path / "x.xlsx").write_bytes(b"keep")
    assert export_path(str(tmp_path / "x.xlsx")) == str(tmp_path / "x (2).xlsx")
    assert export_path(str(tmp_path / "x.csv")) == str(tmp_path / "x.csv.xlsx")
    assert export_path(str(tmp_path / "y.PDF")) == str(tmp_path / "y.pdf")
    assert (tmp_path / "x.xlsx").read_bytes() == b"keep"
    rows = [LiveRow(["Time", "0500", "0500"])]
    res = LiveResult("t", ["Field", "Original", "Updated"],
                     [LiveItem("k", "G", "1A01", PAIRED, "Paired", rows),
                      LiveItem("k", "G", "1A01", "same", "x", rows)])
    assert [i.key for i in res.items] == ["k", "k#2"]
    out = export_path(str(tmp_path / "e.xlsx"))
    export(out, res, res.items, "All", "")
    ws = openpyxl.load_workbook(out)["Trains Listed"]
    assert ws.cell(2, 3).value == "Paired (check by eye)"


def test_detail_columns_sized_for_most_values_not_the_longest():
    """UI audit C5: one long value no longer widens its column (and pushes the next one across the pane); the
    last column, which takes the spare width anyway, still fits its longest value."""
    from rstools.live.listing import detail_width
    lengths = [8] * 28 + [60, 70]
    assert detail_width("Timetable", lengths) == 9                     # the heading is the widest of the rest
    assert detail_width("Item", lengths) == 8
    assert detail_width("Detail", lengths, last=True) == 70
    assert detail_width("Item", []) == 4


def test_confirm_is_offered_only_with_a_train_picked(tmp_path, monkeypatch):
    """Confirm (Space) is greyed out until there is a train to confirm, and again once the list is cleared."""
    app = _live_app(tmp_path, monkeypatch)
    try:
        tab = app.live_tab
        assert tab.confirm_btn.instate(["disabled"])
        _show(tab, {"a": [str(tmp_path / "a1.xlsx")], "b": [str(tmp_path / "a2.xlsx")]})
        app.update()
        assert tab.listv.selection() and tab.confirm_btn.instate(["!disabled"])
        tab._clear()
        assert tab.confirm_btn.instate(["disabled"])
    finally:
        app._on_close(ask=False)
