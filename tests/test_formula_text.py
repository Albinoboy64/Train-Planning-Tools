"""TEST-06: text that looks like a formula ('=', '+', '-', '@' at the start) fed into every reader and carried through
every writer stays text.

Each test makes a synthetic input of one kind (a CWN, platform workings, an Attune XML, a TRENT print, train
prints, a VPT, a CIF, train lists, timetable books, Section 4 and TPR documents, a berthing chart, a track diagram
book), puts formula-like text where the input holds free text (a place name, a destination, a note), runs the tool
that reads it and checks every output it writes:

* an Excel output holds no live formula and no control character (test_outputs.check_workbook), and the text is
  there as text, exactly as it was written;
* a Word output is a valid document holding the text; a PDF output is a valid PDF.

The settings CSVs are covered by test_hostile.py; the output audit in test_outputs.py covers a CWN's destination
and a Section 4 remark.
"""
import os
import sys
import zipfile

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_outputs import check_workbook  # noqa: E402

# the four starts Excel (or a CSV import) would treat as a formula, each as text a real file could hold
EQ, PLUS, MINUS, AT = "=HYPERLINK(1)", "+SUM(1,1)", "-Lewes", "@SUM(A1)"
EVIL = (EQ, PLUS, MINUS, AT)


@pytest.fixture(autouse=True)
def _data_folder(tmp_path, monkeypatch):
    """Each test has its own data folder (settings, learnt names), as a first run does."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools import branding, filecache
    branding._chosen.clear()
    filecache.clear()


def _texts(path: str) -> list:
    """Every text in an output: the cells of a workbook (checked first for live formulas and control characters),
    the paragraphs and table cells of a Word document, or nothing for a PDF (checked to be a PDF that reads)."""
    if path.endswith(".xlsx"):
        wb = check_workbook(path)
        return [c.value for ws in wb.worksheets for row in ws.iter_rows() for c in row if isinstance(c.value, str)]
    if path.endswith(".docx"):
        import xml.etree.ElementTree as ET
        with zipfile.ZipFile(path) as z:
            assert z.testzip() is None, path
            root = ET.fromstring(z.read("word/document.xml"))
        w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
        return ["".join(t.text or "" for t in p.iter(w + "t")) for p in root.iter(w + "p")]
    assert path.endswith(".pdf"), path
    from pypdf import PdfReader
    with open(path, "rb") as fh:
        assert fh.read(5) == b"%PDF-", path
    assert len(PdfReader(path).pages) >= 1
    return []


def _holds(path: str, *wanted: str, start: bool = False):
    """The output is valid and safe, and (Excel and Word) holds each wanted text: as a whole cell (or paragraph)
    if start, else within one."""
    texts = _texts(path)
    if path.endswith(".pdf"):
        return
    for w in wanted:
        found = [t for t in texts if (t.startswith(w) if start else w in t)]
        assert found, f"{os.path.basename(path)}: {w!r} not found"


def _as_text(path: str) -> str:
    """Store a workbook's '='-text as text, as a real file holds it (typed with a leading apostrophe, or exported
    as text): openpyxl would otherwise save it as a live formula, which has no value to read."""
    wb = openpyxl.load_workbook(path)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if c.data_type == "f":
                    c.data_type = "s"
    wb.save(path)
    return path


def _swap(path: str, *pairs):
    """Replace text in a text input (an XML), each (old, new) pair at least once."""
    from pathlib import Path
    text = Path(path).read_text(encoding="utf-8")
    for old, new in pairs:
        assert old in text, old
        text = text.replace(old, new)
    Path(path).write_text(text, encoding="utf-8")


def _outputs(result) -> list:
    """The output files in a tool's result (a path, a list of paths, or an object or dict holding them)."""
    if isinstance(result, str):
        return [result]
    if isinstance(result, dict):
        vals = list(result.values())
    elif isinstance(result, (list, tuple)):
        vals = list(result)
    else:
        vals = [getattr(result, k, None) for k in ("path", "chart", "report", "cwn", "out")]
    out = []
    for v in vals:
        if isinstance(v, str) and os.path.splitext(v)[1] in (".xlsx", ".docx", ".pdf") and os.path.isfile(v):
            out.append(v)
        elif isinstance(v, (list, tuple)):
            out += _outputs(v)
    return out


# --- CWNs and platform workings ---------------------------------------------------------------------------------

def test_cwn_comparison_and_reorder(tmp_path):
    """Formula-like destinations and notes in both CWNs: the comparison's CWN and its report (each format), and
    the day-variants tidy, keep them as text."""
    import test_compare as tc
    from cwn_compare.engine import run
    from cwn_compare.options import Options
    from cwn_compare.reorder import reorder_cwn
    d = str(tmp_path)
    o_p, u_p = os.path.join(d, "o.xlsx"), os.path.join(d, "u.xlsx")
    btn = [list(r) for r in tc.BTN_ORIG]
    btn[0][4], btn[1][4] = EQ, PLUS
    _as_text(tc.make(o_p, btn, tc.VIC_ORIG) or o_p)
    upd, vic = tc._upd_rows()
    upd = [list(r) for r in upd]
    upd[0][4], upd[1][4], upd[2][4] = EQ, MINUS, AT          # one kept, one changed to '-', one to '@'
    _as_text(tc.make(u_p, upd, vic) or u_p)
    for fmt in ("xlsx", "docx", "pdf"):
        res = run(Options(original=o_p, updated=u_p, output_dir=d, output_name=f"f-{fmt}", report_format=fmt))
        outs = _outputs(res)
        assert any(p.endswith("." + fmt) for p in outs), outs
        for p in outs:
            _holds(p, MINUS, AT)
            if p.endswith(".xlsx") and "Report" not in p:
                _holds(p, EQ, start=True)              # the unchanged destination, exactly as it was
    multi = os.path.join(d, "multi.xlsx")
    tc.make_multi_day(multi)
    wb = openpyxl.load_workbook(multi)
    wb["BTN"]["E3"] = EQ                                     # a destination in the CWN being tidied
    wb.save(multi)
    _as_text(multi)
    _holds(reorder_cwn(multi, d)["path"], EQ, start=True)


def test_platform_workings_compared_and_berthing(tmp_path):
    """Formula-like destinations in platform workings: compared like a CWN, and the berthing arrangements."""
    import workings_fixture as wf
    from cwn_compare.engine import run
    from cwn_compare.options import Options
    from cwn_compare.workings_berthing import add_berthing
    d = str(tmp_path)

    def evil(tab, rows):
        rows[0]["dest"], rows[2]["dest"] = EQ, (AT if tab == "MO" else PLUS)
        return rows
    o_p = _as_text(wf.make(os.path.join(d, "ow.xlsx"), edit=evil))
    def changed(tab, rows):
        return [dict(r, dest=MINUS) if r.get("id") == "1L04" else r for r in evil(tab, rows)]
    u_p = _as_text(wf.make(os.path.join(d, "uw.xlsx"), edit=changed))
    res = run(Options(original=o_p, updated=u_p, output_dir=d, output_name="wk"))
    for p in _outputs(res):
        _holds(p, MINUS)
    _holds(res["cwn"], EQ, start=True)
    _holds(add_berthing(u_p, out_dir=d).chart, EQ, start=True)


# --- Attune XML: station book, berthing chart, Stats Pack -------------------------------------------------------

def test_attune_xml_station_book(tmp_path):
    import test_stationbook as tsb
    from rstools import stationbook as SB
    d = str(tmp_path)
    x = os.path.join(d, "sb.xml")
    tsb.write_late_xml(x)
    _swap(x, ('longDesc="Beta"', f'longDesc="{EQ}"'))
    outs = _outputs(SB.make_book(x, "Alpha", d, operator="GTR(TLGN)", day_types=["SX"]))
    assert outs
    for p in outs:
        _holds(p, EQ)


def test_attune_xml_and_layout_notes_in_a_berthing_chart(tmp_path):
    import test_berthing as tb
    from rstools.berthing import engine
    d = tmp_path
    trains, diagrams = tb.base_plan()
    (d / "plan.xml").write_text(tb.xml(trains, diagrams))
    tb.make_chart(str(d / "chart.xlsx"))
    wb = openpyxl.load_workbook(d / "chart.xlsx")
    wb["Brighton"]["D10"] = PLUS                                  # a note on the layout
    wb["Brighton"]["D11"] = AT
    wb.save(d / "chart.xlsx")
    r = engine.generate([str(d / "plan.xml")], str(d / "chart.xlsx"), str(d), "", EQ)   # and the issue name
    for p in _outputs(r):
        _holds(p, PLUS, AT, start=True)
    old, new = str(d / "c1.xlsx"), str(d / "c2.xlsx")
    tb.make_chart(old)
    tb.make_chart(new)
    wb = openpyxl.load_workbook(new)
    wb["Brighton"]["D2"] = MINUS
    wb.save(new)
    r = engine.compare_charts(old, new, "FFFF00", str(d))
    _holds(r.chart, MINUS, start=True)
    _texts(r.report)


def test_attune_xml_and_trent_print_in_a_stats_pack(tmp_path):
    """Formula-like place names in the XML and a formula-like route in the TRENT print, through the pack (each
    format), its comparison and the unit reports."""
    import test_statspack as ts
    from rstools.statspack.compare import compare_pack_files
    from rstools.statspack.engine import PlanInputs, build_pack, load_plan, unit_reports, write_pack
    d = str(tmp_path)
    x, w = os.path.join(d, "p.xml"), os.path.join(d, "p.docx")
    ts.write_xml(x)
    _swap(x, *((f'longDesc="{place}"', f'longDesc="{bad}"') for place, bad in
               (("London Victoria", EQ), ("Brighton", MINUS), ("Haywards Heath", AT))))
    lines = [ln.replace("1(1)                                ", "+1(1)                               ")
             for ln in ts.plan_lines()]
    ts.write_docx(w, lines)
    plan = load_plan(PlanInputs(x, w))
    packs = []
    for fmt in ("xlsx", "docx", "pdf"):
        o = ts.opts(d, [0, 1], output_name=f"sp-{fmt}", fmt=fmt)
        outs = write_pack(build_pack(plan, o, "t")[0], o, plan, "t")
        packs += [p for p in outs if p.endswith(".xlsx")]
        for p in outs:
            _holds(p, EQ)
    outs = unit_reports(plan, ts.opts(d, [0, 1]), ["washes", "depots", "captive"], True)[0]
    assert outs
    for p in outs:
        _holds(p, EQ, MINUS)
    ts.write_docx(w, [ln.replace("40.00", "41.00") for ln in lines])
    plan2 = load_plan(PlanInputs(x, w))
    o2 = ts.opts(d, [0, 1], output_name="sp2")
    second = [p for p in write_pack(build_pack(plan2, o2, "t")[0], o2, plan2, "t") if p.endswith(".xlsx")]
    out = os.path.join(d, "spc.xlsx")
    compare_pack_files(packs[0], second[0], out)
    _holds(out, EQ)


# --- Timing Tools: prints, VPTs, lists, timetable books, documents -----------------------------------------------

def _evil_attune():
    import copy

    import test_timetable as tt
    trains = copy.deepcopy(tt.ATTUNE)
    rows = trains[0]["rows"]
    rows[2] = (rows[2][0], EQ) + rows[2][2:]               # Haywards Heath
    rows[4] = (rows[4][0], AT) + rows[4][2:]               # London Victoria
    return trains


def _evil_prints(d: str):
    """Two Attune prints (PDF) of the same trains with formula-like place names; the second train calls a
    minute later at the first such place."""
    import test_timetable as tt
    a, b = os.path.join(d, "a.pdf"), os.path.join(d, "b.pdf")
    tt.write_attune_pdf(a, _evil_attune())
    changed = _evil_attune()
    row = changed[0]["rows"][2]
    changed[0]["rows"][2] = row[:3] + ("05p54½", row[4], "05.54") + row[6:]
    tt.write_attune_pdf(b, changed)
    return a, b


def test_train_prints_and_vpts(tmp_path):
    """Formula-like place names in two Attune prints (PDF), compared in each format and checked against a VPT;
    a VPT with formula-like location codes."""
    import copy

    import test_timetable as tt
    from rstools.timetable.engine import run
    d = str(tmp_path)
    a, b = _evil_prints(d)
    for fmt in ("xlsx", "docx", "pdf"):
        _holds(run("prints", [a], [b], d, f"pr-{fmt}", fmt=fmt).path, EQ, AT)
    v1, v2 = os.path.join(d, "a.vpt"), os.path.join(d, "b.vpt")
    one = tt.vpt_1h05()
    for p in one["points"]:
        if p["tip"] == "HYWRDSH":
            p["tip"] = "=HYW"
    tt.write_vpt(v1, [one])
    two = copy.deepcopy(one)
    two["points"][3]["dep"] += 60
    tt.write_vpt(v2, [two])
    _holds(run("prints", [v1], [v2], d, "vpt").path, "=HYW")
    _holds(run("prints", [a], [v2], d, "mixed").path, EQ)


def test_train_lists_excel_and_csv(tmp_path):
    """Formula-like origins and destinations in two Attune train lists, one an Excel export and one a CSV."""
    import csv

    from rstools.timetable.engine import run
    d = str(tmp_path)
    head = ["Headcode", "UID", "Days", "Origin", "Origin Dep", "Destination", "Class"]
    rows = [["1A01", "C10001", "SX", EQ, "06:10", PLUS, "377"],
            ["1A02", "C10002", "SX", "Brighton", "06:20", AT, "377"]]
    wb = openpyxl.Workbook()
    wb.active.append(["Attune export"])
    wb.active.append(head)
    for r in rows:
        wb.active.append(r)
    wb.save(os.path.join(d, "l1.xlsx"))
    _as_text(os.path.join(d, "l1.xlsx"))
    rows[1][5] = MINUS
    with open(os.path.join(d, "l2.csv"), "w", newline="", encoding="utf-8") as fh:
        csv.writer(fh).writerows([head] + rows)
    for fmt in ("xlsx", "docx"):
        _holds(run("lists", [os.path.join(d, "l1.xlsx")], [os.path.join(d, "l2.csv")], d, f"li-{fmt}",
                   fmt=fmt).path, AT, MINUS)


def test_timetable_books_and_checks_against_prints_and_lists(tmp_path):
    """Formula-like notes and station names in the GTR and Network Rail timetable books; a print and a list
    checked against a timetable."""
    import test_timetable as tt
    from rstools.timetable.engine import run
    d = str(tmp_path)
    g, n = tt._books(d)
    for path in (g, n):
        wb = openpyxl.load_workbook(path)
        ws = wb.worksheets[0]
        for row in ws.iter_rows():
            for c in row:
                if c.value == "East Croydon" or c.value == "East Croydon (ECR)":
                    c.value = EQ
                if c.value == "A":
                    c.value = AT                                  # a train's note (Network Rail)
        wb.save(path)
        _as_text(path)
    for fmt in ("xlsx", "docx"):
        _holds(run("timetables", [g], [n], d, f"tt-{fmt}", fmt=fmt).path, EQ)
    pr = os.path.join(d, "p.pdf")
    tt.write_attune_pdf(pr, _evil_attune())
    gtr = os.path.join(d, "g2.xlsx")
    tt._gtr_from(_evil_attune(), gtr, edit=lambda n, name, role, v: "0555" if name == EQ and role == "dep" else v)
    _as_text(gtr)
    _holds(run("print_tt", [pr], [gtr], d, "ptt").path, EQ)


def test_section4_and_tpr_documents(tmp_path):
    """Formula-like text in Section 4 rows and a TPR note, compared in each format."""
    import test_timetable as tt
    from rstools.timetable.engine import run
    d = str(tmp_path)
    s4a, s4b = os.path.join(d, "s4a.pdf"), os.path.join(d, "s4b.pdf")
    tt.write_s4_pdf(s4a, [("Alpha and Beta Jn 100.1", "MID WEEK", "0140 T-F to 0350 T-F BLOCKED", EQ)])
    tt.write_s4_pdf(s4b, [("Alpha and Beta Jn 100.1", "MID WEEK", "0140 T-F to 0420 T-F BLOCKED", PLUS)])
    for fmt in ("xlsx", "docx"):
        _holds(run("s4docs", [s4a], [s4b], d, f"s4-{fmt}", fmt=fmt).path, PLUS)
    ta, tb_ = os.path.join(d, "ta.pdf"), os.path.join(d, "tb.pdf")
    tt.write_tpr_pdf(ta, tt.TPR_ROWS, note=f"{AT} trains must not be timed within 3 minutes.")
    tt.write_tpr_pdf(tb_, tt.TPR_ROWS_NEW, note=f"{MINUS} trains must not be timed within 4 minutes.")
    _holds(run("tprs", [ta], [tb_], d, "tpr").path, MINUS)


# --- other operators' trains (CIF), the Live View export ---------------------------------------------------------

def test_other_operators_cif_names(tmp_path):
    """Formula-like place names in another operator's CIF (its TIPLOC names), added to platform workings: the
    trains' destinations and origins are text."""
    import others_fixture as of
    import workings_fixture as wf
    from cwn_compare.other_trains import add_other_trains
    d = str(tmp_path)
    cif = of.make_cif(os.path.join(d, "se.cif"), [
        of.schedule("Y10001", "2T80", "1111100", "SE", [("BROMLYS", "", "2300", ""), ("VICTRIC", "2350", "", "3")]),
        of.schedule("Y10002", "1T05", "1111100", "SE", [("VICTRIC", "", "0540", "3"), ("BROMLYS", "0620", "", "")]),
    ], {"VICTRIC": "London Victoria", "BROMLYS": EQ})
    r = add_other_trains(wf.make(os.path.join(d, "w.xlsx"), "victoria"), [cif], d)
    texts = _texts(r.chart)
    assert any(t.upper() == EQ.upper() for t in texts), "the CIF's name is not in the workings"


def test_live_view_export_of_prints(tmp_path):
    """The Live View's comparison of two prints with formula-like names, exported to Excel."""
    from rstools.live.adapters import compute
    from rstools.live.export import export, export_path
    d = str(tmp_path)
    a, b = _evil_prints(d)
    live = compute("prints", {"a": [a], "b": [b]})
    out = export_path(os.path.join(d, "live.xlsx"))
    export(out, live, live.items, "All", PLUS, {live.items[0].key})      # with a formula-like 'Find' text
    _holds(out, EQ, PLUS)
