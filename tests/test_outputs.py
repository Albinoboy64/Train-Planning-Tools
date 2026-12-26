"""Output audit: every kind of output the app writes, made from synthetic inputs (some holding text that looks like a
formula), checked for what would make the file wrong or unsafe to open:

* the file is a valid workbook (its zip and XML parts read back);
* no cell is a live formula (text starting =, +, - or @ stays text);
* no control characters in any cell;
* links inside the workbook point at sheets that exist;
* no output overwrote another (each run makes a new file).
"""
import os
import re
import sys
import tempfile
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def check_workbook(path: str):
    import openpyxl
    assert os.path.getsize(path) > 0, path
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None, f"{path}: damaged part"
        for name in z.namelist():
            if name.endswith((".xml", ".rels")):
                import xml.etree.ElementTree as ET
                ET.fromstring(z.read(name))                     # every XML part parses
    wb = openpyxl.load_workbook(path)
    sheets = set(wb.sheetnames)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if c.value is None:
                    continue
                assert c.data_type != "f", f"{path} {ws.title}!{c.coordinate}: live formula {c.value!r}"
                if isinstance(c.value, str):
                    assert not _CONTROL.search(c.value), f"{path} {ws.title}!{c.coordinate}: control character"
                link = c.hyperlink
                if link is not None and link.location:
                    target = link.location.split("!")[0].strip("'")
                    assert target in sheets, f"{path} {ws.title}!{c.coordinate}: link to missing sheet {target}"
    return wb


def _sheet_names(path: str) -> list:
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True)
    try:
        return wb.sheetnames
    finally:
        wb.close()


def _values(path: str) -> dict:
    """{sheet: rows of cell values}, with the date and time stamps and the folder the run was in taken out."""
    import openpyxl
    from cwn_compare.meta import META_SHEET, read_meta_file
    folder = os.path.dirname(path)
    stamp = re.compile(r"\d{4}-\d\d-\d\d[ T]\d\d:\d\d(:\d\d)?|\d\d/\d\d/\d{4} \d\d:\d\d(:\d\d)?")
    out = {}
    for ws in openpyxl.load_workbook(path).worksheets:
        if ws.title == META_SHEET:              # a comparison's own data, compressed: compared as what it holds,
            import json                         # with its stamps (a round's 'created') taken out like the cells'
            text = json.dumps(read_meta_file(path), sort_keys=True).replace(json.dumps(folder)[1:-1], "<folder>")
            out[ws.title] = stamp.sub("<stamp>", text)
            continue
        rows = []
        for row in ws.iter_rows(values_only=True):
            rows.append([stamp.sub("<stamp>", str(v).replace(folder, "<folder>")) if v is not None else None
                         for v in row])
        out[ws.title] = rows
    return out


def every_output(d: str) -> list:
    """Make every kind of output the app writes into folder `d` from the synthetic inputs (made there too, each
    run): the paths of the outputs, in the same order each time."""
    import openpyxl
    import test_berthing as tb
    import test_compare as tc
    import test_stationbook as tsb
    import test_statspack as ts
    import test_timetable as tt
    outputs = []

    # CWN comparison, with formula-like and control-character text in the updated CWN
    from cwn_compare.engine import run as cwn_run
    from cwn_compare.options import Options
    o_p, u_p = os.path.join(d, "orig.xlsx"), os.path.join(d, "upd.xlsx")
    tc.make(o_p, tc.BTN_ORIG, tc.VIC_ORIG)
    btn, vic = tc._upd_rows()
    btn = [list(r) for r in btn]
    btn[0][4] = "=HYPERLINK(\"http://x\")"
    btn[1][4] = "-Brighton via Lewes"
    tc.make(u_p, btn, vic)
    res = cwn_run(Options(original=o_p, updated=u_p, output_dir=d, output_name="audit"))
    outputs += [v for v in res.values() if isinstance(v, str) and v.endswith(".xlsx")]

    # day variants in order
    from cwn_compare.reorder import reorder_cwn
    multi = os.path.join(d, "multi.xlsx")
    tc.make_multi_day(multi)
    outputs.append(reorder_cwn(multi, d)["path"])

    # a CWN checked against its XML, with many trains at the same time (5.0.57: their order changed run to run)
    import test_xmlcheck as txc
    from cwn_compare.xmlcheck import run as check_cwn
    outputs.append(check_cwn(*txc.trains_at_one_time(d), "", d)[0])

    # station book (with another operator merged in)
    from rstools import stationbook as SB
    x1, x2 = os.path.join(d, "sb.xml"), os.path.join(d, "sb2.xml")
    tsb.write_late_xml(x1)
    tsb.write_late_xml(x2, operator="XC")
    outputs.append(SB.make_book(x1, "Alpha", d, operator="GTR(TLGN)", day_types=["SX"], merge_xml=[x2])[0])

    # stats pack, its comparison and unit reports
    from rstools.statspack.engine import build_pack, unit_reports, write_pack
    plan = ts.setup_plan(d)
    outputs += write_pack(build_pack(plan, ts.opts(d, [0, 1]), "test")[0], ts.opts(d, [0, 1], output_name="sp"),
                          plan, "test")
    outputs += unit_reports(plan, ts.opts(d, [0, 1]), ["washes", "depots", "captive"], True)[0]

    # timing tools: documents, prints, lists, timetables
    from rstools.timetable.engine import run as tt_run
    f = tt.write_rule_docs(d)
    outputs.append(tt_run("s4docs", [f["s4_old"]], [f["s4_new"]], d).path)
    outputs.append(tt_run("tprs", [f["tpr_old"]], [f["tpr_new"]], d).path)
    pa, pb = os.path.join(d, "pa.pdf"), os.path.join(d, "pb.pdf")
    tt.write_attune_pdf(pa)
    tt.write_attune_pdf(pb)
    outputs.append(tt_run("prints", [pa], [pb], d, "pr").path)
    outputs.append(tt_run("prints", [pa], [pb], d, "pr", passenger_only=True).path)
    g, n = tt._books(d)
    outputs.append(tt_run("timetables", [g], [n], d).path)

    # Section 4 check (rule set read from a synthetic PDF), with a formula-like remark
    from rstools.timetable.section4 import run_check
    s4 = os.path.join(d, "s4f.pdf")
    tt.write_s4_pdf(s4, [("Alpha and Beta Jn 100.1", "MID WEEK", "0140 T-F to 0350 T-F BLOCKED", "=SUM(A1:A9)")])
    xml = os.path.join(d, "chk.xml")
    with open(xml, "w", encoding="utf-8") as fh:
        fh.write('<diagramExchange xmlns="http://www.tracsis.com/TTVP_Interface" version="1.0" plantype="L" '
                 'startdate="2026-12-13" enddate="2027-05-15"><trainList><train id="1A01XX" daysRun="NNNYYYYNN" '
                 'planType="L"><leg origin="AAA" dep="02:00:00" dest="BBB" arr="02:10:00"/></train></trainList>'
                 '<locationList><location tiploc="AAA" longDesc="Alpha"/><location tiploc="BBB" longDesc="Beta Jn"/>'
                 '</locationList></diagramExchange>')
    s4_out = run_check(xml, [s4], d)[0]
    outputs.append(s4_out)

    # berthing chart comparison
    from rstools.berthing import engine as berth
    old, new = os.path.join(d, "old_chart.xlsx"), os.path.join(d, "new_chart.xlsx")
    tb.make_chart(old)
    tb.make_chart(new)
    wb = openpyxl.load_workbook(new)
    wb["Brighton"]["D2"] = "4 387 0510"
    wb.save(new)
    r = berth.compare_charts(old, new, "FFFF00", d)
    outputs += [r.chart, r.report]

    # Live View export (with confirmations)
    from rstools.sidebyside.adapters import compute
    from rstools.sidebyside.export import export
    live = compute("s4docs", {"a": [f["s4_old"]], "b": [f["s4_new"]]})
    from rstools.sidebyside.export import export_path
    checked = compute("cwn_check", {"a": [os.path.join(d, "ties.xlsx")], "xa": [os.path.join(d, "ties.xml")], "xb": []})
    cx = export_path(os.path.join(d, "live check.xlsx"))
    export(cx, checked, checked.items, "All", "", set())
    outputs.append(cx)
    lx = export_path(os.path.join(d, "live.xlsx"))           # as the window does: never over an earlier export
    export(lx, live, live.items, "All", "", {live.items[0].key})
    outputs.append(lx)
    return outputs


def test_every_output_is_valid_and_safe(tmp_path, monkeypatch):
    import openpyxl
    d = str(tmp_path)
    monkeypatch.setenv("LOCALAPPDATA", os.path.join(d, "appdata"))
    outputs = every_output(d)
    s4_out = next(p for p in outputs if "Clashes" in _sheet_names(p))
    assert len(outputs) == len(set(outputs)), "an output overwrote another"
    for path in outputs:
        assert path.endswith(".xlsx") and os.path.isfile(path), path
        check_workbook(path)
    # the formula-like text survives as text
    clash = openpyxl.load_workbook(s4_out)["Clashes"]
    assert any(c.value == "=SUM(A1:A9)" for row in clash.iter_rows() for c in row)


def test_numbers_stored_as_text_are_not_flagged_in_the_schema_order():
    """Headcodes, platforms and diagram numbers are text on purpose: every saved tab turns off Excel's 'number
    stored as text' flag, placed after the page set-up and before drawings, tables and extensions."""
    from rstools.xlsave import ignore_text_numbers
    base = ('<worksheet><sheetData><row r="2"><c r="C2"/></row><row r="30"><c r="AB30"/></row></sheetData>'
            '<pageMargins/><pageSetup/>{tail}</worksheet>')
    for tail in ("", '<drawing r:id="rId1"/>', '<tableParts count="1"/>', "<extLst/>"):
        out = ignore_text_numbers(base.format(tail=tail))
        assert out.count("<ignoredErrors") == 1 and 'sqref="A1:AB30"' in out
        assert out.index("<pageSetup/>") < out.index("<ignoredErrors") < out.index(tail or "</worksheet>")
    already = base.format(tail='<ignoredErrors><ignoredError sqref="A1" formula="1"/></ignoredErrors>')
    assert ignore_text_numbers(already) == already
    dim = '<worksheet><dimension ref="A1:K9"/><sheetData/></worksheet>'
    assert 'sqref="A1:K9"' in ignore_text_numbers(dim)


def test_saved_workbooks_carry_the_flag_and_still_open():
    import zipfile

    import openpyxl
    from rstools.xlsave import save_workbook
    with tempfile.TemporaryDirectory() as d:
        wb = openpyxl.Workbook()
        wb.active["A1"] = "14"
        wb.active.auto_filter.ref = "A1:A1"
        p = os.path.join(d, "t.xlsx")
        save_workbook(wb, p)
        with zipfile.ZipFile(p) as z:
            xml = z.read("xl/worksheets/sheet1.xml").decode()
        assert xml.count("numberStoredAsText") == 1 and xml.index("<ignoredErrors") > xml.index("</sheetData>")
        assert openpyxl.load_workbook(p).active["A1"].value == "14"


def test_every_writer_never_overwrites_an_existing_output(tmp_path):
    """TEST-33: every output made a second time into the same folder gets a new name ('... (2)'), and the outputs
    already there are left exactly as they were (the Live export included, LOW-50)."""
    import hashlib
    from pathlib import Path
    d = str(tmp_path)
    first = every_output(d)
    sums = {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in first}
    second = every_output(d)
    assert not set(first) & set(second), sorted(set(first) & set(second))
    assert all(os.path.isfile(p) for p in second)
    assert all(hashlib.sha256(Path(p).read_bytes()).hexdigest() == s for p, s in sums.items())
    assert sum(1 for p in second if " (2)" in os.path.basename(p)) >= len(second) - 2   # (named afresh by time)


def test_outputs_are_deterministic(tmp_path, monkeypatch):
    """TEST-34: the same inputs give the same cells (date stamps aside) run after run, and in another process
    with another hash seed (nothing depends on set or dict order that changes between runs). Each run has a
    fresh data folder, as a first run does (a stats pack's first run lists the stabling places it adds there)."""
    import json
    import subprocess
    from rstools import branding, filecache
    a, b, c = (str(tmp_path / x) for x in "abc")
    for folder in (a, b, c):
        os.makedirs(os.path.join(folder, "appdata"))

    def run(folder):
        monkeypatch.setenv("LOCALAPPDATA", os.path.join(folder, "appdata"))
        branding._chosen.clear()
        filecache.clear()
        return [_values(p) for p in every_output(folder)]
    first = run(a)
    assert first == run(b)
    here = os.path.dirname(os.path.abspath(__file__))

    def fresh(folder, seed):
        """every_output in a new process (nothing left by earlier tests) with this hash seed."""
        code = ("import json, sys; sys.path[:0] = [%r, %r]; import test_outputs as t; "
                "print(json.dumps([t._values(p) for p in t.every_output(%r)], default=str))"
                % (here, os.path.dirname(here), folder))
        env = dict(os.environ, PYTHONHASHSEED=seed, LOCALAPPDATA=os.path.join(folder, "appdata"))
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, cwd=folder,
                             check=True)
        return json.loads(out.stdout.strip().splitlines()[-1])
    d = str(tmp_path / "d")
    os.makedirs(os.path.join(d, "appdata"))
    # both in fresh processes: settings earlier tests left in this one are not the app's
    assert fresh(c, "1") == fresh(d, "2")


def test_output_cell_types(tmp_path):
    """TEST-35: headcodes, platforms and diagram numbers are text ('0510' keeps its leading zero), miles and counts
    are numbers, and times keep a time format (LOW-02)."""
    import datetime
    import openpyxl
    import test_compare as tc
    from cwn_compare.engine import run
    from cwn_compare.options import Options
    d = str(tmp_path)
    o_p, u_p = os.path.join(d, "o.xlsx"), os.path.join(d, "u.xlsx")
    btn = [list(r) for r in tc.BTN_ORIG]
    btn[6][8] = "0510"                                     # a diagram number with a leading zero, as text
    tc.make(o_p, btn, tc.VIC_ORIG)
    wb = openpyxl.load_workbook(o_p)
    row = next(r[0].row for r in wb["BTN"].iter_rows(min_row=3) if r[0].value == "2C08BT")   # cancelled below
    wb["BTN"].cell(row, 3, datetime.time(7, 9)).number_format = "hh:mm"        # a time held as a time
    wb.save(o_p)
    upd = [list(r) for r in btn[:7]]
    upd[0][2] = "05.25"
    tc.make(u_p, upd, tc.VIC_ORIG)
    res = run(Options(original=o_p, updated=u_p, output_dir=d, output_name="types"))
    ws = openpyxl.load_workbook(res["cwn"])["BTN"]
    rows = {r[0].value: r for r in ws.iter_rows(min_row=3) if r[0].value}
    assert all(isinstance(r[0].value, str) for r in rows.values())                    # headcodes
    assert rows["1W07BT"][8].value == "0510" and rows["1W07BT"][3].value == "6"       # diagram, platform: text
    assert rows["2C08BT"][2].is_date and rows["2C08BT"][2].value == datetime.time(7, 9)
    import test_statspack as ts
    from rstools.statspack.engine import build_pack, write_pack
    plan = ts.setup_plan(d)
    pack = write_pack(build_pack(plan, ts.opts(d, [0]), "t")[0], ts.opts(d, [0], output_name="types"), plan, "t")[0]
    book = openpyxl.load_workbook(pack)
    miles = book["Mileage by Unit"]                          # row 1 the title, row 2 the headings
    numbers = [c.value for row in miles.iter_rows(min_row=3) for c in row[1:4] if c.value not in (None, "")]
    assert numbers and all(isinstance(v, (int, float)) for v in numbers), numbers[:6]
    service = [r for r in book["Service Miles"].iter_rows(min_row=3) if r[0].value and r[1].value]
    assert service and all(isinstance(r[0].value, str) for r in service)              # headcodes
    assert all(r[3].is_date and ":" in r[3].number_format for r in service)          # departures: a time format


def test_stats_pack_titles_use_an_en_dash(tmp_path):
    """Output wording (owner's choice 14, 4.37): ' - ' used as a dash in a Stats Pack sheet's title is an en dash
    ('Fleet – Monday', 'Depot returns and swaps – summary'); the tab names are unchanged (the comparison reads them)."""
    import openpyxl
    import test_statspack as ts
    from rstools.statspack.engine import build_pack, unit_reports, write_pack
    d = str(tmp_path)
    plan = ts.setup_plan(d)
    pack = write_pack(build_pack(plan, ts.opts(d, [0, 1]), "t")[0], ts.opts(d, [0, 1], output_name="dash"), plan,
                      "t")[0]
    units = unit_reports(plan, ts.opts(d, [0, 1]), ["washes", "depots", "captive"], True)[0][0]
    for path, title in ((pack, "Fleet – Monday"), (units, "Depot returns and swaps – summary")):
        book = openpyxl.load_workbook(path)
        titles = [str(ws.cell(1, 1).value) for ws in book.worksheets]
        assert title in titles and not any(" - " in t for t in titles), titles
    assert "MO Fleet" in _sheet_names(pack)
