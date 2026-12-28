"""Synthetic Stats Pack tests (no real plan data needed).

Builds a tiny TRENT VehicleLayout29 print (.docx) and Attune XML, then runs every Stats Pack mode.
Run with:  python -m pytest tests
"""
from pathlib import Path
import json
import os
import sys
import tempfile
import zipfile

import pytest
from xml.sax.saxutils import escape

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.statspack.compare import compare_pack_files, read_pack
from rstools.statspack.engine import (LoadedPlan, PackOptions, PlanInputs, compare_plans, build_pack,
                                      StatsPackError, day_availability, load_plan, write_pack)
from rstools.statspack.trent import TrentData, TrentFormatError, parse_vehicle_layout

HEADER = "     {dep} {num:<4}{days:<7}LTP    FROM - 13/12/2026   UNTIL - 15/05/2027" + " " * 32 + "FLEET   :{fleet}"
COLS = "              AP  DP Arr    Dep                    Route                                         Mileage"


def move(loc, ap, dp, arr, dep, head, route, cum, miles):
    return f"     {loc:<8}{ap:>3} {dp:>3} {arr:<5}  {dep:<5}  {head:<6}{'':21}{route:<36}{cum:>7.2f} {miles:>6.2f}"


def act(loc, ap, arr, what):
    return f"     {loc:<8}{ap:>3}     {arr:<5}{'':18}{what}"


def diagram(dep, num, days, fleet, rows, loaded, empty):
    return ([HEADER.format(dep=dep, num=num, days=days, fleet=fleet), "", "", COLS, ""] + rows +
            ["", "", f"   Mileage:  (Loaded)  {loaded:.2f}   (Empty)   {empty:.2f}   (Total)  {loaded + empty:.2f}",
             "", ""])


def plan_lines(extra_miles=0.0):
    a = diagram("BI", 1, "MO", "377/4", [
        move("BRHM", "", "1", "", "05+00", "5A01BI", "1(1)", 10.0, 10.0),
        move("HYWRDSH", "2", "2", "05+30", "05.40", "1A02BI", "1(1)", 50.0 + extra_miles, 40.0 + extra_miles),
        act("VICTRIC", "15", "06.40", "STABLD"),
    ], 40.0 + extra_miles, 10.0)
    b = diagram("HE", 7, "MO", "700/0", [
        move("VICTRIC", "", "9", "", "07.00", "1B03SX", "7(1)", 30.0, 30.0),
        act("BRGHTN", "4", "08.00", "STABLD"),
    ], 30.0, 0.0)
    c = diagram("BI", 1, "TO", "377/4", [
        move("BRHM", "", "1", "", "05+00", "5A01BI", "1(1)", 10.0, 10.0),
        move("HYWRDSH", "2", "2", "05+30", "05.40", "1A02BI", "1(1)", 50.0, 40.0),
        act("VICTRIC", "15", "06.40", "STABLD"),
    ], 40.0, 10.0)
    return a + b + c


def write_docx(path, lines):
    body = "".join(f'<w:p><w:r><w:t xml:space="preserve">{escape(t)}</w:t></w:r></w:p>' if t else "<w:p/>"
                   for t in lines)
    doc = ('<?xml version="1.0" encoding="utf-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/'
           f'wordprocessingml/2006/main"><w:body>{body}</w:body></w:document>')
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/></Types>')
        z.writestr("word/document.xml", doc)


def write_xml(path):
    def train(tid, mask, legs):
        return (f'<train id="{tid}" trainKey="1" validFrom="2026-12-14" validUntil="2027-05-14" daysRun="{mask}" '
                f'planType="L">' + "".join(legs) + "</train>")
    xml = ('<diagramExchange version="1.0" plantype="L" xmlns="http://www.tracsis.com/TTVP_Interface"><trainList>'
           + train("5A01BI", "NNYYNNNNN", ['<leg origin="BRHM" dep="05:00:00" dest="HYWRDSH" arr="05:30:00"/>'])
           + train("1A02BI", "NNYYNNNNN", ['<leg origin="HYWRDSH" dep="05:40:00" dest="GTWK" arr="05:50:00"/>',
                                           '<leg origin="GTWK" dep="05:52:00" dest="ECROYDN" arr="06:10:00" '
                                           'arrStopType="P"/>',
                                           '<leg origin="ECROYDN" dep="06:10:00" dest="VICTRIC" arr="06:40:00" '
                                           'depStopType="P"/>'])
           + train("1B03SX", "NNYNNNNNN", ['<leg origin="VICTRIC" dep="07:00:00" dest="BRGHTN" arr="08:00:00"/>'])
           + '</trainList><locationList>'
           + "".join(f'<location tiploc="{t}" longDesc="{d}"/>' for t, d in
                     (("BRHM", "Bognor Regis"), ("HYWRDSH", "Haywards Heath"), ("GTWK", "Gatwick Airport"),
                      ("ECROYDN", "East Croydon"), ("VICTRIC", "London Victoria"), ("BRGHTN", "Brighton")))
           + '</locationList></diagramExchange>')
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(xml)


def setup_plan(folder, name="a", extra_miles=0.0):
    x, d = os.path.join(folder, f"{name}.xml"), os.path.join(folder, f"{name}.docx")
    write_xml(x)
    write_docx(d, plan_lines(extra_miles))
    return load_plan(PlanInputs(x, d))


def opts(folder, days, **kw):
    return PackOptions(days=days, operators={"SNGX", "TLGN"}, fleets=None, output_dir=folder, **kw)


def tab(path, name):
    return dict(read_pack(path))[name]


def test_parse_trent():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.docx")
        write_docx(p, plan_lines())
        data = parse_vehicle_layout(p)
        assert len(data.diagrams) == 3
        assert data.days() == {0, 1}
        assert data.fleets() == {"377/4", "700/0"}


def test_rejects_other_layout():
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "t.docx")
        write_docx(p, ["DIAGRAM : 1   BI   MO", "some other print"])
        try:
            parse_vehicle_layout(p)
        except TrentFormatError as exc:
            assert "VehicleLayout29" in str(exc)
        else:
            raise AssertionError("other TRENT layouts must be rejected")


def test_single_day_pack():
    with tempfile.TemporaryDirectory() as d:
        plan = setup_plan(d)
        o = opts(d, [0], output_name="mo")
        per_day, warnings = build_pack(plan, o, "test")
        paths = write_pack(per_day, o, plan, "test")
        assert [os.path.basename(p) for p in paths] == ["mo.xlsx"]
        miles = tab(paths[0], "Service Miles")
        heads = [r.cells[0] for r in miles.rows if r.kind == "body"]
        assert sorted(heads) == ["1A02BI", "1B03SX", "5A01BI"]
        unit = {r.cells[0]: r.cells for r in tab(paths[0], "Mileage by Unit").rows}
        assert unit["377/4"][1:4] == [10, 40, 50]           # empty, in service, total
        assert unit["700/0"][3] == 30
        # operator split: TLGN only keeps the HE depot diagram
        o2 = PackOptions(days=[0], operators={"TLGN"}, fleets=None, output_dir=d, output_name="tl")
        per_day, _w = build_pack(plan, o2, "test")
        unit = {r.cells[0] for r in per_day[0][1][5].rows if r.kind == "body"}
        assert unit == {"700/0"}


def test_fleet_missing_from_the_table_is_reported_once():
    """A fleet with no car count makes the vehicle totals unknown (???, as TRACS-RS); the run says which fleet
    and why, once for the whole pack rather than day by day."""
    with tempfile.TemporaryDirectory() as d:
        x, p = os.path.join(d, "a.xml"), os.path.join(d, "a.docx")
        write_xml(x)
        write_docx(p, [line.replace(":700/0", ":999/9") for line in plan_lines()])
        plan = load_plan(PlanInputs(x, p))
        per_day, warnings = build_pack(plan, opts(d, [0, 1]), "test")
        unit = {r.cells[0]: r.cells for t in per_day[0][1] if t.name == "Vehicle Mileage by Service Code"
                for r in t.rows}
        assert unit["999/9"][1:] == [None, None, None] and unit["377/4"][3] == 50 * 4
        said = [w for w in warnings if "999/9" in w]
        assert len(said) == 1 and "fleet table" in said[0] and "???" in said[0]
        plain = build_pack(setup_plan(d, "b"), opts(d, [0, 1]), "test")[1]
        assert not [w for w in plain if "fleet table" in w or "MAINT" in w]


def test_maint_diagrams_count_in_miles_but_have_no_vehicles():
    """MAINT diagrams (runs to and from maintenance; the owner's choice in 4.35.11) count in the unit miles and
    times, add nothing to the vehicle figures (no row there, and the totals stay known), and the run says so
    once."""
    with tempfile.TemporaryDirectory() as d:
        x, p = os.path.join(d, "a.xml"), os.path.join(d, "a.docx")
        write_xml(x)
        write_docx(p, [line.replace(":700/0", ":MAINT") for line in plan_lines()])
        plan = load_plan(PlanInputs(x, p))
        per_day, warnings = build_pack(plan, opts(d, [0, 1]), "test")
        tabs = {t.name: {r.cells[0]: r.cells for r in t.rows} for t in per_day[0][1]}
        assert "MAINT" in tabs["Mileage by Unit"] and tabs["Mileage by Unit"]["MAINT"][3]
        assert "MAINT" not in tabs["Vehicle Mileage by Service Code"]
        assert "MAINT" not in tabs["Mileage by Vehicle"]
        assert tabs["Vehicle Mileage by Service Code"]["377/4"][3] == 50 * 4
        assert all(None not in r[1:] for r in tabs["Vehicle Mileage by Service Code"].values())
        said = [w for w in warnings if "MAINT" in w]
        assert len(said) == 1 and "no vehicles" in said[0] and "???" not in said[0]


def test_xml_reader_edge_cases():
    """A public time printed before midnight for a working time just after it keeps its own clock time
    (23:59; public times are only shown, never added up); a location without a code is not stored under
    ''; washes and notes inside a <coupled> element (another diagram's) are not counted for this diagram."""
    from rstools.statspack.attune import parse_attune_xml
    xml = ('<diagramExchange version="1.0" plantype="L" xmlns="http://www.tracsis.com/TTVP_Interface"><trainList>'
           '<train id="5A01BI" daysRun="NNYNNNNNN" planType="L">'
           '<leg origin="BRHM" dep="00:00:30" depPub="23:59:00" dest="HYWRDSH" arr="00:30:00" arrPub="00:30:00"/>'
           '<leg origin="HYWRDSH" dep="00:40:00" dest="BRGHTN" arr="01:00:00"/></train></trainList>'
           '<locationList><location tiploc="BRHM" longDesc="Barnham"/><location longDesc="No code"/></locationList>'
           '<unitDiagramList><unitDiagram id="1" type="L" daysrun="NNYNNNNNN"><depot id="BI"/><details>'
           '<diagMovement legno="1"><journey origin="BRHM" dep="00:00:30" dest="BRGHTN" arr="01:00:00">'
           '<coupled position="2"><diagram id="9"/><depot id="SU"/><activity id="WASH"/><text>other</text></coupled>'
           '</journey></diagMovement><diagStatic legno="2"><activity id="WASH"/><text>own note</text></diagStatic>'
           '</details></unitDiagram></unitDiagramList></diagramExchange>')
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "x.xml")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(xml)
        data = parse_attune_xml(p)
    leg = data.trains["5A01BI"][0].legs[0]
    assert leg.dep == 30 and leg.dep_pub == 23 * 3600 + 59 * 60   # shown as 23:59, never a negative time
    assert data.trains["5A01BI"][0].legs[1].dep == 40 * 60
    assert "" not in data.locations and data.locations["BRHM"] == "Barnham"
    unit = data.unit_diagrams[0]
    assert unit.depot == "BI" and unit.activities == {"WASH": 1} and unit.notes == ["own note"]


def test_merged_and_split_week():
    with tempfile.TemporaryDirectory() as d:
        plan = setup_plan(d)
        assert day_availability(plan, [0, 1, 2]) == ["Not in the TRENT print or the XML: Wed."]
        # (5.0.36, UXT-6: a line a day, ten of them for two plans)
        assert day_availability(plan, range(7)) == ["Not in the TRENT print or the XML: Wed to Sun."]
        assert day_availability(plan, [0, 2, 3]) == ["Not in the TRENT print or the XML: Wed and Thu."]
        assert day_availability(plan, [2, 4, 6]) == ["Not in the TRENT print or the XML: Wed, Fri and Sun."]
        monday = LoadedPlan(TrentData("a.docx", [t for t in plan.trent.diagrams if 1 not in t.days], []),
                            plan.attune, [])
        assert day_availability(monday, range(4)) == ["Not in the TRENT print: Tue.",
                                                      "Not in the TRENT print or the XML: Wed and Thu."]
        o = opts(d, [0, 1], output_name="wk")
        per_day, _w = build_pack(plan, o, "test")
        merged = write_pack(per_day, o, plan, "test")
        names = [n for n, _t in read_pack(merged[0])]
        assert "Mileage by Unit" in names and "MO Mileage by Unit" in names and "TO Mileage by Unit" in names
        unit = {r.cells[0]: r.cells for r in tab(merged[0], "Mileage by Unit").rows}
        assert unit["377/4"][3] == 100                      # MO + TO
        o.output = "days"
        split = write_pack(per_day, o, plan, "test")
        assert sorted(os.path.basename(p) for p in split) == ["wk MO.xlsx", "wk TO.xlsx"]
        o.output = "totals"
        totals = write_pack(per_day, o, plan, "test")
        names = [n for n, _t in read_pack(totals[0])]
        assert "Mileage by Unit" in names and not any(n.startswith(("MO ", "TO ")) for n in names)


def test_compare_plans_and_packs():
    with tempfile.TemporaryDirectory() as d:
        old, new = setup_plan(d, "old"), setup_plan(d, "new", extra_miles=5.0)
        paths, _w, n = compare_plans(old, new, opts(d, [0], output_name="cmp"), "test")
        assert n > 0
        diffs = tab_rows(paths[0], "Differences")
        assert any(r[0] == "Mileage by Unit" and r[1] == "377/4" and r[5] == "+5" for r in diffs)
        # same plan twice -> no differences
        _p, _w, n = compare_plans(old, old, opts(d, [0], output_name="same"), "test")
        assert n == 0
        # pack-file comparison
        a = write_pack(build_pack(old, opts(d, [0]), "test")[0], opts(d, [0], output_name="pa"), old, "test")[0]
        b = write_pack(build_pack(new, opts(d, [0]), "test")[0], opts(d, [0], output_name="pb"), new, "test")[0]
        out = os.path.join(d, "packs.xlsx")
        assert compare_pack_files(a, b, out) > 0
        assert compare_pack_files(a, a, os.path.join(d, "same2.xlsx")) == 0


def test_bad_files_and_mileage_check():
    from rstools.statspack.engine import StatsPackError
    with tempfile.TemporaryDirectory() as d:
        plan = setup_plan(d)
        assert not plan.warnings
        bad_xml = os.path.join(d, "bad.xml")
        with open(bad_xml, "w") as fh:
            fh.write('<diagramExchange xmlns="http://www.tracsis.com/TTVP_Interface"><trainList><train id="1A01"')
        for xml, docx in ((bad_xml, plan.trent.path), (plan.attune.path, bad_xml)):
            try:
                load_plan(PlanInputs(xml, docx))
            except StatsPackError:
                pass
            else:
                raise AssertionError("unreadable files must give a clear error")
        broken = os.path.join(d, "broken.docx")
        with zipfile.ZipFile(broken, "w") as z:
            z.writestr("word/document.xml", "<w:document")
        try:
            parse_vehicle_layout(broken)
        except TrentFormatError:
            pass
        else:
            raise AssertionError("a damaged .docx must give a clear error")
        # a print whose rows don't add up to the printed total is flagged
        lines = plan_lines()
        lines = [ln.replace("(Total)  50.00", "(Total)  80.00") for ln in lines]
        short = os.path.join(d, "short.docx")
        write_docx(short, lines)
        assert any("do not add up" in w for w in parse_vehicle_layout(short).warnings)


def test_coupled_across_depots():
    """TRENT gives coupled units by diagram number only; the partner may be at another depot."""
    from rstools.statspack.fleet import FleetTable
    from rstools.statspack.model import build_day
    from rstools.statspack.stats import build_tables
    lines = (diagram("BI", 1, "MO", "377/4", [
                 move("BRHM", "", "1", "", "05+00", "5A01BI", "1(1)", 10.0, 10.0),
                 move("HYWRDSH", "2", "2", "05+30", "05.40", "1A02BI", "1(1)\\312(2)", 50.0, 40.0),
                 act("VICTRIC", "15", "06.40", "STABLD")], 40.0, 10.0)
             + diagram("SU", 312, "MO", "377/3", [
                 move("HYWRDSH", "", "2", "", "05.40", "1A02BI", "1(1)\\312(2)", 40.0, 40.0),
                 act("VICTRIC", "15", "06.40", "STABLD")], 40.0, 0.0))
    with tempfile.TemporaryDirectory() as d:
        x, p = os.path.join(d, "a.xml"), os.path.join(d, "a.docx")
        write_xml(x)
        write_docx(p, lines)
        plan = load_plan(PlanInputs(x, p))
        model = build_day(plan.trent, plan.attune, FleetTable.load(), 0, {"SNGX", "TLGN"})
        part = next(pt for t in model.trains if t.headcode == "1A02BI" for pt in t.parts)
        assert part.formation == ("BI1", "SU312")
        forms = {r.cells[0] for r in next(t for t in build_tables(model, {}) if t.name == "Mileage by Formation").rows}
        assert "377/3+377/4" in forms and not any("?" in f for f in forms)


def test_comparison_options():
    from rstools.statspack.compare import CompareOptions
    with tempfile.TemporaryDirectory() as d:
        old, new = setup_plan(d, "old"), setup_plan(d, "new", extra_miles=5.0)
        o = opts(d, [0], output_name="trim", compare=CompareOptions(changed_tabs_only=True, changed_rows_only=True))
        path = compare_plans(old, new, o, "test")[0][0]
        rows = tab_rows(path, "Summary")
        summary = {r[0]: r for r in rows if r[0] and r[0].startswith("Unit miles")}
        assert summary["Unit miles \u2013 total"][3] == "+5", summary              # (an en dash since 4.37)
        names = [n for n, _t in read_pack(path)]
        assert "Mileage by Unit" in names and "Vehicle Counts at Stops" not in names    # unchanged tab left out
        unit = tab(path, "Mileage by Unit")
        assert [r.cells[0] for r in unit.rows] == ["377/4", "Total"]                  # unchanged 700/0 row hidden


def test_a_comparison_can_mark_only_what_changed():
    """Highlight only what changed (4.37.31): a changed figure bold in a darker shade, with no fill."""
    import openpyxl
    from rstools.statspack.compare import CompareOptions
    from rstools.statspack.xlsxw import HIGHLIGHT
    from rstools.richmark import shade
    with tempfile.TemporaryDirectory() as d:
        old, new = setup_plan(d, "old"), setup_plan(d, "new", extra_miles=5.0)
        for words in (False, True):
            o = opts(d, [0], output_name=f"words{words}", compare=CompareOptions(only_changed=words))
            ws = openpyxl.load_workbook(compare_plans(old, new, o, "test")[0][0])["Mileage by Unit"]
            fills = {c.fill.fgColor.rgb for r in ws.iter_rows() for c in r if c.fill.fill_type == "solid"}
            inks = {c.font.color.rgb for r in ws.iter_rows() for c in r if c.font.b and c.font.color is not None}
            if words:
                assert HIGHLIGHT["changed"] not in fills and "FF" + shade(HIGHLIGHT["changed"][-6:]) in inks
            else:
                assert HIGHLIGHT["changed"] in fills


def test_mileage_flags_and_names(monkeypatch):
    from rstools import naming
    monkeypatch.setattr(naming, "today", lambda: "01-02-2027")             # no midnight between two reads
    from rstools.statspack.compare import CompareOptions
    with tempfile.TemporaryDirectory() as d:
        old = setup_plan(d, "old")
        for extra, expect in ((5.0, False), (15.0, True)):
            new = setup_plan(d, f"new{int(extra)}", extra_miles=extra)
            path = compare_plans(old, new, opts(d, [0], compare=CompareOptions(flag_miles=10)), "test")[0][0]
            rows = tab_rows(path, "Summary")
            head = next(r for r in rows if r[0] and str(r[0]).startswith("Mileage increases over 10 miles"))
            flagged = int(str(head[0]).rsplit(":", 1)[1])
            assert (flagged > 0) == expect, (extra, flagged)
        # default names
        packs = write_pack(build_pack(old, opts(d, [0]), "test")[0], opts(d, [0]), old, "test")
        assert os.path.basename(packs[0]) == "Stats pack for DEC26 MO.xlsx", packs
        both = write_pack(build_pack(old, opts(d, [0, 1]), "test")[0], opts(d, [0, 1]), old, "test")
        assert os.path.basename(both[0]) == "Stats pack for DEC26.xlsx", both
        cmp = compare_plans(old, new, opts(d, [0]), "test")[0][0]
        assert os.path.basename(cmp).startswith("old vs new15 MO"), cmp     # '(2)' if the name is taken
        from rstools.naming import compare_name
        assert compare_name("C:/x/DEC26 CWN Proof 1.xlsx", "DEC26 CWN Proof 2 (1).xlsx") == \
            "01-02-2027 DEC26 Proof 1 vs Proof 2"


def test_unit_reports():
    """Units followed with an XML next-day working (BI1 -> BI2) and by inference (SX7 -> SX8);
    washes / CETs counted, depot returns classified, the captive unit found."""
    from rstools.statspack.units import Depots, captive_reports, depot_reports, follow_units, wash_cet_reports
    lines = (diagram("BI", 1, "MO", "377/4", [
                 move("LOVRSWS", "", "1", "", "05+00", "5A01BI", "1(1)", 10.0, 10.0),
                 act("BRGHTN", "4", "05.30", "WASH"),
                 move("BRGHTN", "", "4", "", "05.40", "1A02BI", "1(1)", 50.0, 40.0),
                 act("HOVEY36", "1", "06+40", "STABLD")], 40.0, 10.0)
             + diagram("BI", 2, "TO", "377/4", [
                 move("HOVEY36", "", "1", "", "05+00", "5A03BI", "2(1)", 10.0, 10.0),
                 act("LOVRSWS", "2", "05+30", "CET")], 0.0, 10.0)
             + diagram("SX", 7, "MO", "700/0", [
                 move("BRGHTN", "", "1", "", "07.00", "1B03SX", "7(1)", 30.0, 30.0),
                 act("EBOUSID", "4", "08+00", "STABLD")], 30.0, 0.0)
             + diagram("SX", 8, "TO", "700/0", [
                 move("EBOUSID", "", "1", "", "07+00", "5B04SX", "8(1)", 30.0, 30.0),
                 act("BRGHTN", "4", "08+00", "STABLD")], 0.0, 30.0))
    xml = ('<diagramExchange plantype="L" xmlns="http://www.tracsis.com/TTVP_Interface"><trainList>'
           '<train id="5A01BI" daysRun="NNYNNNNNN" planType="L"><leg origin="LOVRSWS" dep="05:00:00" dest="BRGHTN" '
           'arr="05:30:00"/></train></trainList><locationList>'
           '<location tiploc="LOVRSWS" longDesc="Lovers Walk T&amp;R.S.M.D"/>'
           '<location tiploc="BRGHTN" longDesc="Brighton"/>'
           '<location tiploc="HOVEY36" longDesc="Hove Yard Sidings 3-6"/><location tiploc="EBOUSID" '
           'longDesc="Eastbourne Sidings"/></locationList><unitDiagramList>'
           '<unitDiagram id="1" daysrun="NNYNNNNNN"><depot id="BI"/><details><diagStatic legno="9" loc="HOVEY36">'
           '<activity id=" "><text>BI2 05+00TO (F)</text></activity></diagStatic></details></unitDiagram>'
           '<unitDiagram id="2" daysrun="NNNYNNNNN"><depot id="BI"/><details><diagStatic legno="9" loc="LOVRSWS">'
           '<activity id=" "><text>Stabld</text></activity></diagStatic></details></unitDiagram>'
           '</unitDiagramList></diagramExchange>')
    with tempfile.TemporaryDirectory() as d:
        x, p = os.path.join(d, "u.xml"), os.path.join(d, "u.docx")
        with open(x, "w", encoding="utf-8") as fh:
            fh.write(xml)
        write_docx(p, lines)
        plan = load_plan(PlanInputs(x, p))
        depots = Depots.load(plan.attune.locations, os.path.join(d, "none.csv"))
        units, per_day, warnings = follow_units(plan.trent, plan.attune, [0, 1], depots)
        chains = {u.diagrams[0].key: ([x.key for x in u.diagrams], u.links, u.washes, u.cets) for u in units}
        assert chains["BI1"] == (["BI1", "BI2"], ["XML"], 1, 1), chains
        assert chains["SX7"] == (["SX7", "SX8"], ["inferred"], 0, 0), chains
        washes = wash_cet_reports(units, per_day, True)[0]
        assert [r[3] for r in washes.rows] == [1, 0]                       # washes per unit
        moves = {(r[0], r[1]): r[3] for r in depot_reports(per_day, depots, plan.attune.locations)[0].rows}
        assert moves[("MO", "BI1")] == "Leaves depot" and moves[("TO", "BI2")] == "Back to depot"
        assert moves[("MO", "SX7")] == "Away from depot"
        captive = captive_reports(units, per_day, depots, plan.attune.locations, True, [0, 1])[0]
        assert [(r[0], r[3]) for r in captive.rows] == [("MO SX7", "Yes")], captive.rows
        assert depots.depot_of("LOVRSWS") == "Lovers Walk" and depots.depot_of("EBOUSID") == ""
        # every format writes
        from rstools.statspack.engine import unit_reports
        for fmt in ("xlsx", "pdf", "docx"):
            path = unit_reports(plan, opts(d, [0, 1], fmt=fmt), ["washes", "depots", "captive"], True)[0][0]
            assert path.endswith("." + fmt) and os.path.getsize(path) > 1000


def test_no_inference_at_lovers_walk_stewarts_lane_selhurst():
    """A unit stabling at Lovers Walk, Stewarts Lane or Selhurst ends its cycle there (never inferred onwards);
    elsewhere a matching next-day start is still inferred."""
    from rstools.statspack.units import Depots, ends_cycle, follow_units
    lines = []
    for n, loc in ((1, "STWTTMD"), (3, "SLHRSTD"), (5, "LOVRSWS"), (7, "EBOUSID")):
        lines += diagram("SX", n, "MO", "700/0", [
            move("BRGHTN", "", "1", "", "07.00", f"1B0{n}SX", f"{n}(1)", 30.0, 30.0),
            act(loc, "4", "08+00", "STABLD")], 30.0, 0.0)
        lines += diagram("SX", n + 1, "TO", "700/0", [
            move(loc, "", "1", "", "07+00", f"5B0{n}SX", f"{n + 1}(1)", 30.0, 30.0),
            act("BRGHTN", "4", "08+00", "STABLD")], 0.0, 30.0)
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "u.docx")
        write_docx(p, lines)
        plan = load_plan(PlanInputs("", p), xml_optional=True)
        depots = Depots.load({}, os.path.join(d, "none.csv"))
        units, _per_day, _w = follow_units(plan.trent, None, [0, 1], depots)
        chains = {u.diagrams[0].key: [x.key for x in u.diagrams] for u in units}
        assert chains["SX1"] == ["SX1"] and chains["SX3"] == ["SX3"] and chains["SX5"] == ["SX5"], chains
        assert chains["SX7"] == ["SX7", "SX8"], chains
    assert ends_cycle("STWTTMD", None) and not ends_cycle("SELHRST", None)       # the station is not the depot


def test_operators():
    from rstools.statspack.model import operator_of
    assert [operator_of(d) for d in ("BI", "SU", "SL", "HE", "TB")] == ["SNGX"] * 3 + ["TLGN"] * 2
    assert operator_of("XX", "TLGN") == "TLGN"       # unknown depot: by the stock's operator
    assert operator_of("XX") == "Other"


def test_fleet_table_upgrade():
    import csv
    from rstools.statspack import fleet
    with tempfile.TemporaryDirectory() as d:
        old = os.path.join(d, "TrainPlanningTools", "fleet.csv")
        os.makedirs(os.path.dirname(old))
        with open(old, "w", newline="", encoding="cp1252") as fh:     # an old-layout table, re-saved by Excel
            fh.write("Class Name,Power Type,Vehicles per Unit,Units Available,Unit Length (metres)\n"
                     "377/4,EMU,4,130,80.77\n717/0,Unknown,6,21,\nMy class \xa3,EMU,4,1,\n")
        env = os.environ.get("LOCALAPPDATA")
        os.environ["LOCALAPPDATA"] = d
        try:
            table = fleet.FleetTable.load()
        finally:
            if env is None:
                del os.environ["LOCALAPPDATA"]
            else:
                os.environ["LOCALAPPDATA"] = env
        assert table.get("377/4").available == 130              # the user's value is kept
        assert table.get("717/0").power == "EMU" and table.get("717/0").operator == "TLGN"
        assert table.get("700/1").length == 242.6                # new classes added
        assert table.get("My class \xa3") is not None
        with open(old, encoding="utf-8-sig") as fh:                  # saved again in the current layout
            assert next(csv.reader(fh)) == fleet.COLUMNS


def tab_rows(path, sheet):
    """Plain cell values of a sheet by name (rows below the title)."""
    import re
    from rstools.statspack.compare import _sheet_cells
    z = zipfile.ZipFile(path)
    wb = z.read("xl/workbook.xml").decode()
    names = re.findall(r'<sheet [^>]*name="([^"]+)"', wb)
    idx = names.index(sheet) + 1
    sst = []
    if "xl/sharedStrings.xml" in z.namelist():
        sst = [re.sub(r"<[^>]+>", "", s) for s in
               re.findall(r"<si>(.*?)</si>", z.read("xl/sharedStrings.xml").decode(), re.S)]
    rows = _sheet_cells(z.read(f"xl/worksheets/sheet{idx}.xml"), sst)
    return [[rows[r].get(c) for c in range(1, 7)] for r in sorted(rows) if r > 2]


def test_seats_report(monkeypatch):
    """Seats per train from the fleet data, by corridor or service group, with a time window at a station
    (arriving / departing), passes shown as passes, and the engine writing the report."""
    from rstools.statspack.fleet import FleetTable
    from rstools.statspack.model import build_day
    from rstools.statspack.seats import Group, Window, load_groups, run_seats, DEFAULT_GROUPS
    with tempfile.TemporaryDirectory() as d:
        plan = setup_plan(d)
        fleet = FleetTable.load()
        model = build_day(plan.trent, plan.attune, fleet, 0, {"SNGX", "TLGN"})
        names = plan.attune.locations
        bml = Group("Corridor", "Main line", ["Haywards Heath", "Gatwick Airport", "East Croydon"])
        reports, found, _w = run_seats([model], fleet, bml, None, False, names, [])
        assert [s.train.headcode for s in found] == ["1A02BI"]
        assert found[0].cap.seats == 20 + 223 and found[0].cap.standing == 145
        summary = reports[0].rows[0]
        assert summary[:2] == ["Monday", 1] and summary[6] == 243
        # arriving at London Victoria 06:00-07:00 (1A02 arrives 06:40); 1B03 departs at 07:00
        win = Window("London Victoria", 6 * 3600, 7 * 3600, "arriving")
        _r, found, _w = run_seats([model], fleet, bml, win, False, names, [])
        assert [(s.train.headcode, s.at_time) for s in found] == [("1A02BI", 6 * 3600 + 40 * 60)]
        both = Group("Service group", "Victoria - Brighton", ["London Victoria", "Brighton"])
        dep = Window("London Victoria", 6 * 3600, 7 * 3600 + 1800, "departing")
        _r, found, _w = run_seats([model], fleet, both, dep, False, names, [])
        assert [s.train.headcode for s in found] == ["1B03SX"] and found[0].cap.seats == 26 + 403
        # East Croydon is passed by 1A02
        pas = Window("East Croydon", 6 * 3600, 7 * 3600, "both")
        reports, found, _w = run_seats([model], fleet, bml, pas, False, names, [])
        assert found[0].stops is False and reports[2].rows[0][7] == "Passes"
        # fleet and headcode rules
        assert not run_seats([model], fleet, Group("Service group", "x", bml.route, fleets=["-377/4"]), None,
                             False, names, [])[1]
        assert not run_seats([model], fleet, Group("Service group", "x", bml.route, headcodes=["2"]), None,
                             False, names, [])[1]
        # the built-in list loads, and the engine writes a report for a listed corridor
        groups = load_groups(DEFAULT_GROUPS)
        assert groups and all(g.kind == "Corridor" and len(g.route) >= 2 for g in groups)
        monkeypatch.setenv("LOCALAPPDATA", d)                 # the editable list is created in a scratch folder
        import openpyxl
        from rstools.statspack.engine import seats_report
        paths, _w, summary = seats_report(plan, opts(d, [0]), "Corridor",
                                          "Brighton Main Line (East Croydon - Brighton)",
                                          True, ("East Croydon", "06:00", "07:00"), "both")
        assert os.path.isfile(paths[0]) and summary.startswith("1 train, 388 total capacity")
        assert openpyxl.load_workbook(paths[0]).sheetnames == ["Capacity Summary", "Capacity by Hour",
                                                               "Capacity by Train", "Notes"]


def test_unit_and_seats_reports_compare_two_timetables(monkeypatch):
    """With a second (original) timetable, unit and seats reports show what changed: summaries side by side,
    detail rows only where they differ, rows in one timetable only flagged."""
    import copy
    import openpyxl
    from rstools.statspack.engine import seats_report, unit_reports
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        new = setup_plan(d)
        old = copy.deepcopy(new)
        old.trent.diagrams = [x for x in old.trent.diagrams if not (x.depot == "BI" and 0 in x.days)]  # no MO 377/4
        paths, _w, summary = seats_report(new, opts(d, [0]), "Corridor",
                                          "Brighton Main Line (East Croydon - Brighton)", True, old=old)
        assert summary.endswith("0 trains -> 1 train, 0 -> 388 total capacity (+388).")
        wb = openpyxl.load_workbook(paths[0])
        assert wb.sheetnames == ["Comparison Summary", "Capacity Summary", "Capacity by Hour", "Capacity by Train",
                                 "Notes"]
        rows = [r for r in wb["Capacity by Train"].iter_rows(values_only=True) if r[0] == "Monday"]
        assert rows == [("Monday", "1A02BI", "(whole row)", "-", "Present", "Only in the updated", None)]
        seats = {r[1]: r[2:5] for r in wb["Capacity Summary"].iter_rows(values_only=True) if r[0] == "Monday"}
        assert seats["Total seats"] == (0, 243, 243)
        paths, _w = unit_reports(new, opts(d, [0, 1]), ["washes", "depots"], False, old=old)
        wb = openpyxl.load_workbook(paths[0])
        assert wb.sheetnames[0] == "Comparison Summary" and "Depot Moves by Day" in wb.sheetnames
        same, _w = unit_reports(new, opts(d, [0, 1]), ["washes"], False, old=new)
        summary_rows = list(openpyxl.load_workbook(same[0])["Comparison Summary"].iter_rows(min_row=4,
                                                                                             values_only=True))
        assert summary_rows and all(r[2] == 0 and r[3] == 0 and r[4] == 0 for r in summary_rows)


def test_seats_headcode_groups_directions_and_station_to_station(monkeypatch):
    from rstools.statspack.fleet import FleetTable
    from rstools.statspack.model import build_day
    from rstools.statspack.seats import (Group, Window, headcode_group, headcode_groups, journey_group,
                                         network_stations, run_seats)
    from rstools.statspack.engine import seats_report
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        plan = setup_plan(d)
        fleet = FleetTable.load()
        model = build_day(plan.trent, plan.attune, fleet, 0, {"SNGX", "TLGN"})
        names = plan.attune.locations
        # headcode groups from the XML (empty stock 5A01 left out)
        assert [c for c, _d in headcode_groups(plan.attune)] == ["1A", "1B"]
        assert "London Victoria" in network_stations(plan.attune)
        found = run_seats([model], fleet, headcode_group("1A"), None, True, names, [])[1]
        assert [s.train.headcode for s in found] == ["1A02BI"]
        # corridor directions: 1A02 runs Haywards Heath -> Victoria, 1B03 Victoria -> Brighton
        line = Group("Corridor", "Main line", ["London Victoria", "East Croydon", "Gatwick Airport", "Haywards Heath",
                                               "Brighton"])
        heads = {k: [s.train.headcode for s in run_seats([model], fleet, line.with_direction(k), None, True, names,
                                                         [])[1]] for k in ("forward", "reverse", "both")}
        assert heads == {"forward": ["1B03SX"], "reverse": ["1A02BI"], "both": ["1A02BI", "1B03SX"]}
        assert line.with_direction("reverse").direction_text == "Brighton to London Victoria"
        # station to station: stops at both, in that order (East Croydon is only passed by 1A02)
        trips = lambda a, b, w=None: [s.train.headcode for s in run_seats([model], fleet, journey_group(a, b), w,
                                                                          True, names, [])[1]]
        assert trips("Haywards Heath", "London Victoria") == ["1A02BI"]
        assert trips("London Victoria", "Haywards Heath") == []
        assert trips("East Croydon", "London Victoria") == []
        assert trips("Haywards Heath", "London Victoria", Window("", 6 * 3600, 6 * 3600 + 600)) == []
        paths, _w, summary = seats_report(plan, opts(d, [0]), "Station to station", "", True,
                                          ("", "05:00", "06:00"), journey=("Haywards Heath", "London Victoria"))
        assert summary.startswith("1 train, 388 total capacity \u2013 Haywards Heath to London Victoria, 05:00-06:00 "
                                  "departing")
        paths, _w, summary = seats_report(plan, opts(d, [0]), "Service group", "1B   anything", True)
        assert summary.startswith("1 train, 1,004 total capacity \u2013 Service group: 1B")


def test_fuel_check_48_hours():
    """Diesel units must be fuelled at least every 48 hours; a whole-week unit wraps to the next week."""
    from rstools.statspack.units import DayDiagram, UnitWeek, fuel_reports

    def unit(n, fuel_days, days=range(7), fleet="171/7"):
        return UnitWeek([DayDiagram(d, f"SU{n}", fleet, "SLHRSTD", 300, "SLHRSTD", 1400, 0, 0,
                                    int(d in fuel_days), [1380] if d in fuel_days else []) for d in days])
    rep = fuel_reports([unit(801, (0, 2, 4, 6)), unit(802, (0, 4)), unit(803, (), range(3)),
                        unit(804, (), fleet="377/4")], {"171/7"}, list(range(7)))[0]
    res = {r[0]: (r[4], r[5], r[9]) for r in rep.rows}
    assert set(res) == {"MO SU801", "MO SU802", "MO SU803"}                # the 377/4 is not checked
    assert res["MO SU801"] == (4, "48:00", "OK")                           # Su 23:00 -> TO 23:00 is exactly 48 h
    assert res["MO SU802"] == (2, "96:00", "Over 48 hours (2 gaps)")      # MO -> FO and FO -> next MO
    assert res["MO SU803"][2] == "No fuel"
    assert rep.rows[-1][9] == "OK"                                         # problems listed first


def test_capacity_report_seating_and_standing_toggles(monkeypatch):
    """Seating capacity and standing room can each be shown on their own, or both with the total."""
    import openpyxl
    from rstools.statspack.engine import StatsPackError, seats_report
    import pytest
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        plan = setup_plan(d)
        heads = lambda p: [c.value for c in openpyxl.load_workbook(p)["Capacity Summary"][3]]
        both, _w, s_both = seats_report(plan, opts(d, [0]), "Service group", "1A", True)
        seats, _w, s_seat = seats_report(plan, opts(d, [0]), "Service group", "1A", True, standing=False)
        stand, _w, s_stand = seats_report(plan, opts(d, [0]), "Service group", "1A", True, seating=False)
        assert heads(both[0])[-1] == "Total capacity (seats + standing)" and "Standing" in heads(both[0])
        assert "Standing" not in heads(seats[0]) and "Total seats" in heads(seats[0])
        assert "Total seats" not in heads(stand[0]) and "Standing" in heads(stand[0])
        assert s_seat.startswith("1 train, 243 seats") and s_stand.startswith("1 train, standing room for 145")
        assert s_both.startswith("1 train, 388 total capacity")
        assert os.path.basename(both[0]).startswith("Capacity 1A")
        with pytest.raises(StatsPackError):
            seats_report(plan, opts(d, [0]), "Service group", "1A", True, seating=False, standing=False)


# --------------------------------------------------------------------------- #
# TLGN unit diagram print (tab separated, station names, 4-character headcodes, next-day links)
# --------------------------------------------------------------------------- #
def tlgn_lines(num, days, rows, forms=""):
    t = "\t" * 8
    out = ["", f"\t\t\t\t\t\tHE {num}\t{days}\tFROM - 19/12/2026\tUNTIL - 15/05/2027\tFLEET    :379/0", "\t\t4-car",
           "\t\t\tOff (Previous Day)\t", "\t\t\t\t\t\t\tArrives Departs\tRoute\tMileage", ""]
    out += [t + "\t".join(r) for r in rows]
    out += ["", f"\t\t\tForms (Next Day)\t{forms}", "", t + "Mileage:\t(Loaded)\t20.00\t(Empty)\t2.00\t(Total)\t22.00"]
    return out


def write_tlgn(folder):
    so = tlgn_lines("303", "SO", [
        ("Hornsey E.M.U.D.", "", "05+00\xa0", "5T01", "", "303(1)", "  2.00"),
        ("London Kings Cross", "05+29\xa0", "05.54\xa0", "1T02", "", "303(1)", " 12.00"),
        ("Cambridge", "07.00\xa0", "07.10\xa0", "1T17", "", "303(1)", " 22.00"),
        ("Hornsey E.M.U.D.", "08.00\xa0", "", "WASH", "", "", ""),
        ("HRNSYMD", "", "", "STABLD", "", "", "")], forms="316")
    su = tlgn_lines("316", "Su", [
        ("Hornsey E.M.U.D.", "", "06+00\xa0", "5T05", "", "303(1)", "  2.00"),
        ("London Kings Cross", "06+29\xa0", "06.54\xa0", "1T06", "", "303(1)", " 22.00"),
        ("Hornsey E.M.U.D.", "08.00\xa0", "", "STABLD", "", "", "")])
    a, b = os.path.join(folder, "SO.docx"), os.path.join(folder, "SU.docx")
    write_docx(a, so)
    write_docx(b, su)
    return a, b


def test_tlgn_print_is_refused():
    """A VehicleLayout23 / TLGN print is recognised, not read (IMP-20), and refused by name."""
    from rstools.statspack.trent import parse_vehicle_layout
    with tempfile.TemporaryDirectory() as d:
        a, b = write_tlgn(d)
        t = parse_vehicle_layout(a)
        assert t.layout == "VL23" and t.diagrams == [] and t.warnings == []
        try:                                     # the app takes VehicleLayout29 prints only
            load_plan(PlanInputs("", f"{a} ; {b}"), xml_optional=True)
            raise AssertionError("a VehicleLayout23 / TLGN print is refused")
        except StatsPackError as exc:
            assert "VehicleLayout23" in str(exc) and "VehicleLayout29" in str(exc)
            assert "SO.docx" in str(exc) and "SU.docx" in str(exc)        # every refused print named, not the first


def test_tlgn_headcodes_and_names_match_the_xml():
    from rstools.statspack.model import _tiplocs
    from rstools.statspack.attune import AttuneData
    x = AttuneData(path="x", plan="", start="", end="", locations={"KNGX": "London Kings Cross",
                   "HRNSYMD": "Hornsey E.M.U.D."}, trains={"1T02GR": [], "1T17GR": []}, diagram_days=set(),
                   warnings=[])
    assert _tiplocs(x, "London Kings Cross") == {"KNGX"} and _tiplocs(x, "Hornsey EMUD") == "Hornsey EMUD"
    assert _tiplocs(x, "hornsey e.m.u.d.") == {"HRNSYMD"} and _tiplocs(x, "KNGX") == "KNGX"


def test_corridor_station_spellings():
    from rstools.statspack.seats import Stations, load_groups, shown
    st = Stations({"STPXBOX": "St Pancras Low Level", "FRNDNLT": "Farringdon"})
    assert st.find("London St Pancras|St Pancras Low Level") == {"STPXBOX"} and not st.missing
    assert st.find("Nowhere|Elsewhere") == set() and st.missing == {"Nowhere|Elsewhere"}
    names = [g.name for g in load_groups(os.path.join(os.path.dirname(__import__("rstools.statspack.seats",
                                         fromlist=["x"]).__file__), "groups_default.csv"))]
    assert "Thameslink Core (St Pancras – Blackfriars)" in names and "Fen Line (Cambridge – Kings Lynn)" in names
    assert shown("London Blackfriars|Blackfriars") == "London Blackfriars"


def test_attune_day_masks():
    from rstools.days import days_of_mask
    assert days_of_mask("NNYYYYYNN") == {0, 1, 2, 3, 4}
    assert days_of_mask("NNNNNNNYN") == {5}
    assert days_of_mask("NYNNNNNNN") == {6}                  # Sunday is the 2nd character
    assert days_of_mask("NNNYYYYYN") == {1, 2, 3, 4, 5}      # Tue-Sat (after-midnight trains of Mon-Fri)


def test_dec26_seats_become_gtr_s_booked_capacities_unless_the_user_changed_them():
    """4.35.12: the built-in seats are GTR's booked capacities (the P08 loading counts). A user's copy still
    holding the DEC26 figures takes them, all four of a class together; a class with any figure of the user's
    keeps every one."""
    import csv
    from rstools.statspack import fleet as F
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "fleet.csv")
        _h, rows = F._read_csv(F.DEFAULT_CSV)
        for r in rows:
            if r["Class Name"] in ("387/2", "700/0", "377/6"):
                r.update(zip(F._SEAT_COLS, F._OLD_SEATS[r["Class Name"]]))
            if r["Class Name"] == "377/6":
                r["Standing Capacity"] = "170"                  # the user's own figure
        F._write(path, rows)
        F._upgrade(path)
        got = {r["Class Name"]: r for r in csv.DictReader(Path(path).read_text(encoding="utf-8-sig").splitlines())}
        seats = {c: [got[c][k] for k in F._SEAT_COLS] for c in ("387/2", "700/0", "377/6")}
        assert seats == {"387/2": ["22", "203", "141", "344"], "700/0": ["26", "403", "575", "978"],
                         "377/6": ["36", "262", "170", "429"]}


def test_377_1_rows_4_35_16_and_17_shipped_are_dropped_unless_edited():
    """GTR diagrams 377/1s as 377/4s, so the 377/1 row 4.35.16 (units blank) and 4.35.17 (64 units) shipped is
    dropped from a user's copy while it is as shipped; a row the user changed stays."""
    import csv
    from rstools.statspack import fleet as F
    assert F.formation_diagrammed("377/1+377/4") == "377/4+377/4" and F.diagrammed_as("377/3") == "377/3"
    assert F.FleetTable.load(F.DEFAULT_CSV).get("377/1") is None
    for units, kept in (("", False), ("64", False), ("60", True)):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "fleet.csv")
            _h, rows = F._read_csv(F.DEFAULT_CSV)
            rows.append(dict(F._RETIRED["377/1"][0], **{"Units Available": units}))
            F._write(path, rows)
            F._upgrade(path)
            names = [r["Class Name"] for r in csv.DictReader(Path(path).read_text(encoding="utf-8-sig").splitlines())]
            assert ("377/1" in names) is kept, units


def test_379_seats_replace_old_placeholders_only(monkeypatch):
    """The 379/0's figures replace the zeros earlier versions shipped, never figures the user entered."""
    import csv
    from rstools.statspack import fleet as F
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "fleet.csv")
        _h, rows = F._read_csv(F.DEFAULT_CSV)
        for r in rows:
            if r["Class Name"] == "379/0":
                for c in F._SEAT_COLS:
                    r[c] = "0"                                  # as shipped before 3.11.1
            if r["Class Name"] == "717/0":
                r["Standing Capacity"] = "500"                  # the user's own figure
        F._write(path, rows)
        F._upgrade(path)
        got = {r["Class Name"]: r for r in csv.DictReader(Path(path).read_text(encoding="utf-8-sig").splitlines())}
        assert [got["379/0"][c] for c in F._SEAT_COLS] == ["20", "189", "136", "325"]
        assert got["717/0"]["Standing Capacity"] == "500"
    # unit lengths: blanks filled (379/0, 717/0), the old wrong 171/8 length corrected, a user's own kept
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "fleet.csv")
        _h, rows = F._read_csv(F.DEFAULT_CSV)
        for r in rows:
            if r["Class Name"] in ("379/0", "717/0"):
                r["Unit Length (metres)"] = ""
            if r["Class Name"] == "171/8":
                r["Unit Length (metres)"] = "94.48"
            if r["Class Name"] == "377/4":
                r["Unit Length (metres)"] = "81.0"
        F._write(path, rows)
        F._upgrade(path)
        lines = Path(path).read_text(encoding="utf-8-sig").splitlines()
        got = {r["Class Name"]: r["Unit Length (metres)"] for r in csv.DictReader(lines)}
        assert (got["379/0"], got["717/0"], got["171/8"], got["377/4"]) == ("80.77", "121.7", "70.86", "81.0")


def test_retired_701_5_removed_unless_edited():
    """701/5 is no longer shipped; an unedited copy of the old row is dropped, a user-edited one is kept."""
    import csv
    from rstools.statspack import fleet as F
    assert F.FleetTable._read(F.DEFAULT_CSV).get("701/5") is None
    shipped = dict(F._RETIRED["701/5"][0])
    for units, expect_kept in (("27", False), ("30", True)):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "fleet.csv")
            _h, rows = F._read_csv(F.DEFAULT_CSV)
            rows.append(dict(shipped, **{"Units Available": units}))
            F._write(path, rows)
            F._upgrade(path)
            got = {r["Class Name"] for r in csv.DictReader(Path(path).read_text(encoding="utf-8-sig").splitlines())}
            assert ("701/5" in got) is expect_kept
            assert {r["Class Name"] for r in rows if r["Class Name"] != "701/5"} <= got


def test_withdrawn_313_455_removed_once():
    """313s and 455s are withdrawn: not in the built-in table, every row of them (edited or not, 'nQ' rows too)
    is removed from a user's copy once, and a row the user adds back afterwards is kept."""
    import csv
    from rstools.statspack import fleet as F
    table = F.FleetTable._read(F.DEFAULT_CSV)
    assert not [r.cls for r in table.rows if "313" in r.cls or "455" in r.cls]
    assert [F._withdrawn_class(n) for n in ("313/2", "3 313Q", "455/8", "4 455Q", "377/4", "4 377Q")] == \
        ["313", "313", "455", "455", "", ""]
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "fleet.csv")
        _h, rows = F._read_csv(F.DEFAULT_CSV)
        old = [dict(rows[0], **{"Class Name": n, "Units Available": "9"}) for n in ("313/2", "3 313Q", "455/8")]
        F._write(path, rows + old)
        F._upgrade(path)

        def names():
            return {r["Class Name"] for r in csv.DictReader(Path(path).read_text(encoding="utf-8-sig").splitlines())}
        assert not {"313/2", "3 313Q", "455/8"} & names()
        assert {r["Class Name"] for r in rows} <= names()
        F._write(path, rows + old[2:])                     # the user adds a 455 back
        F._upgrade(path)
        assert "455/8" in names()
    with tempfile.TemporaryDirectory() as d:               # a new copy never gets them back
        path = os.path.join(d, "fleet.csv")
        F._upgrade(path)
        assert sorted(json.loads(Path(os.path.join(d, "fleet_withdrawn.json")).read_text())) == ["313", "455"]


def test_vl11_vl05_refused_and_vl29_prints_merged():
    """VehicleLayout11 / 05 prints are recognised, not read (IMP-20), and refused by name; several VL29 prints go in
    one box, a diagram in two of them read once."""
    from rstools.statspack.engine import _read_trents
    t = "\t" * 7
    vl11 = ["\t" * 7 + "DIAGRAM :\tBI1\tSO\tFleet\t387/3", "\t\t\tStart Date : 19/12/2026\tEnd Date : 15/05/2027",
            "\t" * 6 + "OFF\t\t\tMiles from Fuel\t0.00",
            t + "\tBarnham\t\t04+20\xa0\t5H92\t1(1)\t22.29",
            t + "\tHay Hth\t06.09\xa0\t\t\tATTTT\t",
            t + "\tHay Hth\t\t06.13\xa0\t1F93\t10(1)/1(2)\t38.30",
            t + "\tVic (C)\t06.58\xa0\t\t\tSTABLD\t",
            "\t" * 6 + "WORKS\t\t\tMiles from Fuel\t0.00",
            "\t" * 7 + "Loaded\t38.30\tEmpty\t22.29\tTotal Mileage\t60.59"]
    vl05 = ["\t" * 6 + "Diagram  :\tBI\t1\tSO\t387/3", "\t\t\tRuns from:\t19/12/2026 until 15/05/2027",
            t + "Barnham\t\t04+20\xa0\t5H92\t\t1(1)",
            t + "Hay Hth\t06.09\xa0\t\t\tATTTT\t",
            t + "Hay Hth\t\t06.13\xa0\t1F93\t\t10(1)/1(2)",
            "\t" * 12 + "21(3)",
            t + "Vic (C)\t06.58\xa0\t\t\tSTABLD\t",
            t + "MILES  : (LD)\t38.30\t(ETY)\t22.29\t(TOT)\t60.59"]
    with tempfile.TemporaryDirectory() as d:
        a, b = os.path.join(d, "vl11.docx"), os.path.join(d, "vl05.docx")
        write_docx(a, vl11)
        write_docx(b, vl05)
        x, y = parse_vehicle_layout(a), parse_vehicle_layout(b)
        assert (x.layout, y.layout) == ("VL11", "VL05") and x.diagrams == y.diagrams == []
        # several VL29 prints go in one box (a diagram in two of them is read once); other layouts are refused
        v29 = os.path.join(d, "v29.docx")
        write_docx(v29, plan_lines())
        p29 = parse_vehicle_layout(v29)
        both = _read_trents([v29, v29], lambda m: None)
        assert both.layout == "VL29" and len(both.diagrams) == len(p29.diagrams)
        for other, name in ((a, "VehicleLayout11"), (b, "VehicleLayout05")):
            try:
                _read_trents([v29, other], lambda m: None)
                raise AssertionError("only VehicleLayout29 prints are used")
            except TrentFormatError as exc:
                assert f"is a TRENT {name} print" in str(exc) and "VehicleLayout29" in str(exc)


def test_stp_inferred_week_names_and_new_locations():
    """A diagram printed with no LTP / STP: one for a week or less is taken as STP, a print of only such diagrams is
    named by its railway week; the week 37 places have names when there is no XML."""
    from rstools.statspack.engine import timetable
    from rstools.statspack.trent import name_table
    no_plan = "     {dep} {num:<4}{days:<7}FROM - {frm}   UNTIL - {until}" + " " * 32 + "FLEET   :387/3"
    lines = ([no_plan.format(dep="BI", num=1, days="TO", frm="15/12/2026", until="15/12/2026"), "", "", COLS, "",
              move("EDNB", "", "1", "", "04+20", "5H92BI", "1(1)", 22.29, 22.29),
              act("POLGATE", "1", "06.09", "STABLD"),
              "", "", "   Mileage:  (Loaded)  0.00   (Empty)   22.29   (Total)  22.29", "", ""]
             + [no_plan.format(dep="BI", num=2, days="SX", frm="14/12/2026", until="14/05/2027"), "", "", COLS, "",
                move("NPLETB", "", "1", "", "04+20", "5H93BI", "2(1)", 1.0, 1.0),
                act("NPLE818", "1", "06.09", "STABLD"),
                "", "", "   Mileage:  (Loaded)  0.00   (Empty)   1.00   (Total)  1.00", "", ""])
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "noplan.docx")
        write_docx(p, lines)
        data = parse_vehicle_layout(p)
    stp, ltp = data.diagrams
    assert (stp.plan, ltp.plan) == ("STP", "LTP") and data.layout == "VL29"
    assert [r.loc for r in stp.rows + ltp.rows] == ["EDNB", "POLGATE", "NPLETB", "NPLE818"]
    assert {"EDNB", "POLGATE", "NPLETB", "NPLE818"} <= set(name_table()["name"])
    assert timetable(data) == "DEC26"
    data.diagrams = [stp]
    assert timetable(data) == "STP wc 12 Dec 2026"


def test_stp_stabled_replaces_the_ltp_next_day_working():
    """An STP diagram ending 'Stabld' must not keep the superseded LTP version's link to another diagram."""
    from rstools.statspack.attune import AttuneData, UnitDiagram
    from rstools.statspack.units import xml_links
    x = AttuneData(path="x", plan="", start="", end="", locations={}, trains={}, diagram_days=set(), warnings=[],
                   unit_diagrams=[UnitDiagram("BI", "16", {0}, ["BI8 05+03TO (R)"], plan="L"),
                                  UnitDiagram("BI", "16", {0}, ["Stabld"], plan="S"),
                                  UnitDiagram("BI", "2", {0}, ["BI4 04+40TO"], plan="L"),
                                  UnitDiagram("BI", "2", {0}, ["BI8 04+35TO (F)"], plan="S")])
    links, stabled, _covered = xml_links(x)
    assert (0, "BI16") not in links and (0, "BI16") in stabled
    assert links[(0, "BI2")] == (1, "BI8")


def test_next_day_links_follow_the_note_for_the_day_and_the_main_part_of_a_date_split():
    """A note per day code: Monday's link is Tuesday's (MSX), Friday's is Saturday's (SO), not the first note's.
    Two parts of a date split on the same weekday: the one valid longest, as the TRENT diagrams are chosen."""
    from rstools.statspack.attune import AttuneData, UnitDiagram
    from rstools.statspack.units import xml_links
    x = AttuneData(path="x", plan="", start="", end="", locations={}, trains={}, diagram_days=set(), warnings=[],
                   unit_diagrams=[UnitDiagram("HE", "308", {0, 4}, ["HE321 05:45SO (R)", "HE321 06:45MSX (R)"]),
                                  UnitDiagram("BI", "1", {2}, ["BI3 05+00"], start="2027-05-16", end="2027-06-15"),
                                  UnitDiagram("BI", "1", {2}, ["BI5 05+00"], start="2027-06-16", end="2027-12-11")])
    links, _stabled, _covered = xml_links(x)
    assert links[(0, "HE308")] == (1, "HE321") and links[(4, "HE308")] == (5, "HE321")
    assert links[(2, "BI1")] == (3, "BI5")


def test_two_units_never_follow_into_one_diagram(monkeypatch):
    """Two next-day workings to the same diagram (a clash in the plan): one unit is followed, the clash reported."""
    from rstools.statspack import units as U
    lines = (diagram("BI", 1, "MO", "377/4", [move("LOVRSWS", "", "1", "", "05+00", "5A01BI", "1(1)", 10.0, 10.0)],
                     10.0, 0.0)
             + diagram("BI", 3, "MO", "377/4", [move("LOVRSWS", "", "1", "", "06+00", "5A05BI", "3(1)", 10.0, 10.0)],
                       10.0, 0.0)
             + diagram("BI", 2, "TO", "377/4", [move("HOVEY36", "", "1", "", "05+00", "5A03BI", "2(1)", 10.0, 10.0)],
                       10.0, 0.0))
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "u.docx")
        write_docx(p, lines)
        plan = load_plan(PlanInputs("", p), xml_optional=True)
        monkeypatch.setattr(U, "xml_links", lambda attune: ({(0, "BI1"): (1, "BI2"), (0, "BI3"): (1, "BI2")},
                                                            set(), {0, 1}))
        units, _per_day, warnings = U.follow_units(plan.trent, plan.attune, [0, 1])
        holders = [u.diagrams[0].key for u in units if "BI2" in [x.key for x in u.diagrams]]
        assert holders == ["BI1"], holders
        assert any("BI3 -> " in w and "another unit already forms" in w for w in warnings), warnings


def test_split_diagrams_forming_one_diagram_on_dates_that_never_meet_are_no_clash(monkeypatch):
    """BI1 runs to mid-September and BI3 from then on, and each forms Tuesday's BI2: each forms it on its own
    dates, so no clash is reported (the same pair on dates that meet still is)."""
    from rstools.statspack import units as U
    from rstools.statspack.attune import AttuneData, UnitDiagram
    lines = (diagram("BI", 1, "MO", "377/4", [move("LOVRSWS", "", "1", "", "05+00", "5A01BI", "1(1)", 10.0, 10.0)],
                     10.0, 0.0)
             + diagram("BI", 3, "MO", "377/4", [move("LOVRSWS", "", "1", "", "06+00", "5A05BI", "3(1)", 10.0, 10.0)],
                       10.0, 0.0)
             + diagram("BI", 2, "TO", "377/4", [move("HOVEY36", "", "1", "", "05+00", "5A03BI", "2(1)", 10.0, 10.0)],
                       10.0, 0.0))
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "u.docx")
        write_docx(p, lines)
        plan = load_plan(PlanInputs("", p), xml_optional=True)
        monkeypatch.setattr(U, "xml_links", lambda attune: ({(0, "BI1"): (1, "BI2"), (0, "BI3"): (1, "BI2")},
                                                            set(), {0, 1}))
        for later, clash in (("2027-09-16", False), ("2027-09-01", True)):
            attune = AttuneData(path="x", plan="", start="", end="", locations={}, trains={}, diagram_days=set(),
                                warnings=[], unit_diagrams=[
                                    UnitDiagram("BI", "1", {0}, start="2027-05-16", end="2027-09-15"),
                                    UnitDiagram("BI", "3", {0}, start=later, end="2027-12-11")])
            _units, _per_day, warnings = U.follow_units(plan.trent, attune, [0, 1])
            assert any("another unit already forms" in w for w in warnings) == clash, warnings


def test_unit_followed_through_its_stabling_diagram(monkeypatch):
    """MO BI1's note skips to WO BI2, while TO BI3 (standing where BI1 stabled) also forms WO BI2: the same unit,
    so it is followed MO BI1 > TO BI3 > WO BI2 - one unit, nothing counted twice, no clash reported."""
    from rstools.statspack import units as U
    lines = (diagram("BI", 1, "MO", "377/4", [move("LOVRSWS", "", "1", "", "05+00", "5A01BI", "1(1)", 10.0, 10.0),
                                              act("HOVEY36", "1", "06+00", "STABLD")], 10.0, 0.0)
             + diagram("BI", 3, "TO", "377/4", [act("HOVEY36", "1", "00+00", "STABLD")], 0.0, 0.0)
             + diagram("BI", 2, "WO", "377/4", [move("HOVEY36", "", "1", "", "05+00", "5A03BI", "2(1)", 10.0, 10.0)],
                       10.0, 0.0))
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "u.docx")
        write_docx(p, lines)
        plan = load_plan(PlanInputs("", p), xml_optional=True)
        monkeypatch.setattr(U, "xml_links", lambda attune: ({(0, "BI1"): (2, "BI2"), (1, "BI3"): (2, "BI2")},
                                                            set(), {0, 1, 2}))
        units, _per_day, warnings = U.follow_units(plan.trent, plan.attune, [0, 1, 2])
        assert [[x.key for x in u.diagrams] for u in units] == [["BI1", "BI3", "BI2"]], units
        assert not any("another unit already forms" in w for w in warnings), warnings


def _washing_week(wash_days_a, wash_days_b):
    """Two units, each working one diagram a day Monday to Friday and stabling where it starts (no XML, so every
    link is inferred); `wash_days_*` are the days (0-4) each one is washed."""
    lines = []
    for unit, (loc, fleet, washes) in enumerate((("BRGHTN", "700/0", wash_days_a), ("EBOUSID", "377/4", wash_days_b))):
        for day in range(5):
            num = 10 * (unit + 1) + day
            rows = [move(loc, "", "1", "", "07.00", f"1B{num}SX", f"{num}(1)", 30.0, 30.0)]
            if day in washes:
                rows.append(act(loc, "4", "07+30", "WASH"))
            rows.append(act(loc, "4", "08+00", "STABLD"))
            lines += diagram("SX", num, ("MO", "TO", "WO", "ThO", "FO")[day], fleet, rows, 30.0, 0.0)
    return lines


def test_wash_and_cet_tabs_period_inferred_reasons_and_the_three_day_rule():
    from rstools.statspack.engine import unit_reports
    from rstools.statspack.units import Depots, follow_units, over_wash_limit, wash_cet_reports
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "w.docx")
        write_docx(p, _washing_week([0], [0, 4]))
        plan = load_plan(PlanInputs("", p), xml_optional=True)
        depots = Depots.load({"BRGHTN": "Brighton"}, os.path.join(d, "none.csv"))
        units, per_day, _w = follow_units(plan.trent, None, [0, 1, 2, 3, 4], depots)
        by_key = {u.diagrams[0].key: u for u in units}
        a, b = by_key["SX10"], by_key["SX20"]
        assert len(a.diagrams) == 5 and a.links == ["inferred"] * 4
        assert (a.wash_gap, b.wash_gap) == (4, 3)                  # a: Tue-Fri unwashed; b: Tue-Thu
        assert over_wash_limit(units) == [a]                       # more than 3 days: only the first
        first = a.inferred[0]
        assert first["stabled_at"] == "Brighton (BRGHTN)" and first["forms"] == "TO SX11"
        assert first["match"] == "same location" and "No Attune XML" in first["reason"]
        reps = {r.name: r for r in wash_cet_reports(units, per_day, "week")}
        assert set(reps) == {"Washes by Unit", "Washes by Fleet", "CETs by Unit", "CETs by Fleet", "Inferred Links"}
        rule = {r[0]: r[6] for r in reps["Washes by Unit"].rows}
        assert rule["MO SX10"].startswith("More than 3") and rule["MO SX20"] == "OK"
        assert "1 unit does" in reps["Washes by Unit"].note
        assert len(reps["Inferred Links"].rows) == 8
        # each day separately: the fleets for every day, with day totals and a total for all the days
        days = {r.name: r for r in wash_cet_reports(units, per_day, "days")}
        assert set(days) == {"Washes by Diagram", "Washes by Fleet", "CETs by Diagram", "CETs by Fleet"}
        rows = days["Washes by Fleet"].rows
        assert days["Washes by Fleet"].headers[:2] == ["Day", "Fleet"]
        assert [r[0] for r in rows if r[1] == "Day total"] == ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday"]
        assert rows[-1][:3] == ["All days", "Total", 10] and rows[-1][3] == 3        # 3 washes in the week
        # the entire timetable: only the fleet totals
        whole = wash_cet_reports(units, per_day, "timetable", ("washes",))
        assert [r.name for r in whole] == ["Washes by Fleet"] and whole[0].rows[-1][:3] == ["Total", 10, 3]
        # written: separate tabs, the over-limit units in the notes, A-Z with the notes last
        path = unit_reports(plan, opts(d, [0, 1, 2, 3, 4]), ["washes", "cets"], "week")[0][0]
        import openpyxl
        names = openpyxl.load_workbook(path).sheetnames
        assert names[0] == "Summary"                                    # (what was read, in front)
        names = names[1:]
        assert names == sorted(n for n in names if n != "Notes") + ["Notes"], names
        assert "Washes by Unit" in names and "CETs by Unit" in names and "Inferred Links" in names
        notes = [c.value for row in openpyxl.load_workbook(path)["Notes"].iter_rows() for c in row if c.value]
        assert any("more than 3 days without a wash" in str(n) for n in notes), notes
        path = unit_reports(plan, opts(d, [0, 1, 2, 3, 4]), ["washes"], "timetable")[0][0]
        assert openpyxl.load_workbook(path).sheetnames == ["Summary", "Washes by Fleet", "Notes"]


# --------------------------------------------------------------------------- #
# next-day numbers, standing diagrams, CET and fuel rules, possible slots
# --------------------------------------------------------------------------- #
_PLAN_FILES: list = []


def _plan_of(rows_by_diagram, folder):
    """Diagrams as (days, number, fleet, start, end): each starts at `start` at 07.00 on a passenger train and
    ends there (stabling at `end`)."""
    lines = []
    for days, num, fleet, start, end in rows_by_diagram:
        rows = [move(start, "", "1", "", "07.00", f"1B{num:02d}SX", f"{num}(1)", 30.0, 30.0)]
        if end:
            rows.append(act(end, "4", "08+00", "STABLD"))
        lines += diagram("SX", num, days, fleet, rows, 30.0, 0.0)
    _PLAN_FILES.append(0)                      # a new file name each time: a TRENT print is cached by name, time, size
    p = os.path.join(folder, f"n{len(_PLAN_FILES)}.docx")
    write_docx(p, lines)
    return load_plan(PlanInputs("", p), xml_optional=True)


def test_missing_next_day_number_is_inferred_only_when_one_diagram_fits():
    from rstools.statspack.units import checks_report, follow_units
    with tempfile.TemporaryDirectory() as d:
        # one possible diagram: used, and marked as missing its next-day number
        plan = _plan_of([("MO", 10, "377/4", "BRGHTN", "BRGHTN"), ("TO", 20, "377/4", "BRGHTN", "BRGHTN"),
                         ("TO", 21, "700/0", "BRGHTN", "BRGHTN")], d)
        units, _pd, warnings = follow_units(plan.trent, None, [0, 1])
        chain = next(u for u in units if u.diagrams[0].key == "SX10")
        assert [x.key for x in chain.diagrams] == ["SX10", "SX20"] and chain.links == ["inferred"]
        assert "next-day number missing" in chain.inferred[0]["reason"]
        assert not checks_report(units)
        # two possible diagrams: not followed, listed with the candidates
        plan = _plan_of([("MO", 10, "377/4", "BRGHTN", "BRGHTN"), ("TO", 20, "377/4", "BRGHTN", "BRGHTN"),
                         ("TO", 21, "377/4", "BRGHTN", "BRGHTN")], d)
        units, _pd, warnings = follow_units(plan.trent, None, [0, 1])
        first = next(u for u in units if u.diagrams[0].key == "SX10")
        assert [x.key for x in first.diagrams] == ["SX10"]
        rep = checks_report(units)[0]
        assert rep.name == "Next-Day Checks"
        row = next(r for r in rep.rows if r[1] == "SX10")
        assert row[3] == "Next-day number missing" and "TO SX20" in row[5] and "TO SX21" in row[5]
        assert any("could form more than one diagram" in w for w in warnings)
        # two units that could only form the same diagram: neither is chosen for it
        plan = _plan_of([("MO", 10, "377/4", "BRGHTN", "BRGHTN"), ("MO", 11, "377/4", "BRGHTN", "BRGHTN"),
                         ("TO", 20, "377/4", "BRGHTN", "BRGHTN")], d)
        units, _pd, _w = follow_units(plan.trent, None, [0, 1])
        assert all(len(u.diagrams) == 1 for u in units if u.diagrams[0].day == 0)
        rows = checks_report(units)[0].rows                     # one row for the two units that stood together
        assert [(r[1], r[3]) for r in rows] == [("SX10, SX11", "Next-day number missing")], rows
        assert "2 units stable here on road 4 but only 1 diagram could be formed from them (TO SX20)" in rows[0][5]


def test_a_unit_that_berths_all_day_forms_the_diagram_that_leaves_after_it():
    from rstools.statspack.units import checks_report, follow_units
    with tempfile.TemporaryDirectory() as d:
        stand = lambda loc: act(loc, "1", "00+00", "STABLD")
        lines = (diagram("SX", 10, "MO", "377/4", [move("BRGHTN", "", "1", "", "07.00", "1B10SX", "10(1)", 30.0, 30.0),
                                                   act("BRGHTN", "4", "08+00", "STABLD")], 30.0, 0.0)
                 + diagram("SX", 11, "TO", "377/4", [stand("BRGHTN")], 0.0, 0.0)
                 + diagram("SX", 12, "WO", "377/4",
                           [move("BRGHTN", "", "1", "", "07.00", "1B12SX", "12(1)", 30.0, 30.0)], 30.0, 0.0))
        p = os.path.join(d, "s.docx")
        write_docx(p, lines)
        plan = load_plan(PlanInputs("", p), xml_optional=True)
        units, per_day, _w = follow_units(plan.trent, None, [0, 1, 2])
        assert [x.key for x in units[0].diagrams] == ["SX10", "SX11", "SX12"] and not checks_report(units)
        assert per_day[1][0].standing and not per_day[0][0].standing
        # standing in a different siding from where the unit arrived: followed, but flagged
        lines2 = (
            diagram("SX", 10, "MO", "377/4", [move("BRGHTN", "", "1", "", "07.00", "1B10SX", "10(1)", 30.0, 30.0),
                                              act("BRGHTN", "4", "08+00", "STABLD")], 30.0, 0.0)
            + diagram("SX", 11, "TO", "377/4", [stand("BRGHSID")], 0.0, 0.0)
            + diagram("SX", 12, "WO", "377/4", [move("BRGHTN", "", "1", "", "07.00", "1B12SX", "12(1)", 30.0, 30.0)],
                      30.0, 0.0))
        p = os.path.join(d, "s2.docx")                  # not the same name: a TRENT print is cached by name, time, size
        write_docx(p, lines2)
        plan = load_plan(PlanInputs("", p), xml_optional=True)
        units, _pd, _w = follow_units(plan.trent, None, [0, 1, 2])
        assert [x.key for x in units[0].diagrams][:2] == ["SX10", "SX11"]
        rows = checks_report(units)[0].rows
        assert any(r[3] == "Berthed in a different place" and "BRGHSID" in r[4] for r in rows), rows


def test_cet_limit_counts_passenger_days_only_and_fuel_needs_real_running():
    from rstools.statspack.units import (CET_LIMIT, DayDiagram, UnitWeek, fuel_reports, over_cet_limit)

    def unit(passenger, cet_days, running=None, fuel_days=(), n=5, fleet="377/4"):
        return UnitWeek([DayDiagram(d, f"SX{d}", fleet, "L", 300, "L", 1400, 0, int(d in cet_days),
                                    int(d in fuel_days), [1380] if d in fuel_days else [],
                                    passenger=d in passenger, running_min=running) for d in range(n)])
    busy = unit(range(5), (0,))
    assert busy.cet_gap == 4 and over_cet_limit([busy]) == [busy] and CET_LIMIT == 3
    quiet = unit((0, 1, 4), (0,))                       # days 2 and 3 are not in passenger service
    assert quiet.cet_gap == 2 and not over_cet_limit([quiet])
    assert unit(range(5), (0, 3)).cet_gap == 2           # a CET starts the count again
    still, moving = unit((), (), 20, (0, 4), fleet="171/7"), unit((), (), 300, (0, 4), fleet="171/7")
    rep = {r[0]: r for r in fuel_reports([still], {"171/7"}, [0, 1, 2, 3, 4])[0].rows}
    assert rep["MO SX0"][9] == "Over 48 hours, but mostly stationary"
    rep = {r[0]: r for r in fuel_reports([moving], {"171/7"}, [0, 1, 2, 3, 4])[0].rows}
    assert rep["MO SX0"][9].startswith("Over 48 hours (") and rep["MO SX0"][6] >= 2


def test_places_where_a_wash_cet_or_fuel_could_be_added():
    from rstools.statspack.units import DayDiagram, UnitWeek, attach_possible

    def diag(key, fleet, stops, done, day=0):
        return DayDiagram(day, key, fleet, "A", 300, "A", 1400, 0, 0, 0, [], standing=False, passenger=True,
                          running_min=300, stops=stops, done=done)
    washer = UnitWeek([diag("SX1", "377/4", [("HOVE", 600, 640)], [("WASH", "HOVE", 620)])])
    long_stop = UnitWeek([diag("SX2", "377/4", [("HOVE", 700, 800), ("BRGHTN", 900, 1000)], [])])
    short_stop = UnitWeek([diag("SX3", "377/4", [("HOVE", 700, 725)], [])])
    done_here = UnitWeek([diag("SX4", "377/4", [("HOVE", 700, 800)], [("WASH", "HOVE", 710)])])
    units = [washer, long_stop, short_stop, done_here]
    per_day = {0: [u.diagrams[0] for u in units]}
    rep = attach_possible(units, per_day, {"171/7"}, [0], {"HOVE": "Hove"}, "every")[0]
    rows = [r for r in rep.rows if r[4] == "WASH"]
    assert [(r[0], r[5], r[8], r[9]) for r in rows] == [("MO SX2", "Hove", 100, 40)]   # learned: 40 min at Hove
    assert long_stop.could["WASH"] == ["Hove MO 11:40-13:20"] and not short_stop.could.get("WASH")
    assert not [r for r in rep.rows if r[4] == "FUEL"]                                  # not a diesel unit
    # only units over a limit
    for u in units:
        u.could.clear()
    assert attach_possible(units, per_day, {"171/7"}, [0], {}, "over")[0].rows == []   # nobody is over a limit
    assert attach_possible(units, per_day, {"171/7"}, [0], {}, "off") == []


def test_possible_option_in_the_unit_reports_and_command_line(capsys):
    import openpyxl
    import pytest
    import TrainPlanningTools as cli
    from rstools.statspack.engine import unit_reports
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "w.docx")
        write_docx(p, _washing_week([0], [0, 4]))
        plan = load_plan(PlanInputs("", p), xml_optional=True)
        for mode in ("every", "over", "off"):
            path = unit_reports(plan, opts(d, [0, 1, 2, 3, 4], possible=mode, output_name=f"u_{mode}"),
                                ["washes", "cets"], "week")[0][0]
            names = openpyxl.load_workbook(path).sheetnames
            assert ("Possible Washes, CETs, Fuel" in names) == (mode != "off"), (mode, names)
            heads = [c.value for c in openpyxl.load_workbook(path)["CETs by Unit"][3]]
            assert ("Could be added at" in heads) == (mode != "off") and "CET every 3 days" in heads
        with pytest.raises(SystemExit) as bad:
            cli.main(["statspack", "--trent", p, "--unit-reports", "washes", "--possible", "sometimes"])
        assert bad.value.code == 2
        with pytest.raises(SystemExit) as bad:
            cli.main(["statspack", "--trent", p, "--possible", "over"])
        assert bad.value.code == 2 and "--possible is used with --unit-reports" in capsys.readouterr().err


def test_evening_peak_runs_until_19_00():
    import json
    from rstools.statspack import stats
    a, e = stats.EVENING
    assert (a, e) == (16 * 3600, 19 * 3600)
    inside = [b for b, (lo, hi) in enumerate(stats.PEAK_BANDS) if lo <= 18 * 3600 + 59 * 60 < hi]
    after = [b for b, (lo, hi) in enumerate(stats.PEAK_BANDS) if lo <= 19 * 3600 < hi]
    assert inside == [3] and after == [4]
    with open(os.path.join(os.path.dirname(stats.__file__), "layout.json"), encoding="utf-8") as fh:
        text = fh.read()
    assert "Evening Peak (16:00 - 19:00)" in text and "17:59" not in json.dumps(json.loads(text))


def test_mileage_over_a_period_counts_each_date_and_stp_only_on_its_dates():
    """The whole timetable, a month or any dates: each date counts its day's diagrams, and an STP version of a
    diagram replaces the LTP one only on the dates it is valid for."""
    import copy

    import openpyxl
    from rstools.statspack import period as pm
    from rstools.statspack.engine import StatsPackError, period_mileage
    with tempfile.TemporaryDirectory() as d:
        plan = setup_plan(d)
        whole, _w, summary = period_mileage(plan, opts(d, [0]), "timetable", "test")
        # 13/12/2026 - 15/05/2027: 22 Mondays (BI1 50 + HE7 30 miles) and 22 Tuesdays (BI1 50 miles)
        assert "2,860.00 unit miles" in summary and os.path.basename(whole[0]).startswith("DEC26 Mileage 13-12-2026")
        unit = {r.cells[0]: r.cells for r in tab(whole[0], "Mileage by Unit").rows}
        assert unit["377/4"][3] == 44 * 50 and unit["700/0"][3] == 22 * 30
        month, _w, summary = period_mileage(plan, opts(d, [0]), "month", "test", month="January 2027")
        assert "520.00 unit miles" in summary                     # 4 Mondays and 4 Tuesdays
        ltp = next(x for x in plan.trent.diagrams if x.key == "BI1" and x.days_code == "MO")
        stp = copy.deepcopy(ltp)
        stp.plan, stp.start, stp.end = "STP", "19/12/2026", "25/12/2026"
        stp.rows = [ltp.rows[0], ltp.rows[-1]]                    # the STP version runs only the 10-mile ECS move
        plan.trent.diagrams.append(stp)
        week, _w, summary = period_mileage(plan, opts(d, [0]), "custom", "test", start="14/12/2026",
                                           end="2026-12-28")
        by_date = {r[0].date(): r for r in openpyxl.load_workbook(week[0])["Mileage by Date"].iter_rows(
            min_row=4, values_only=True) if hasattr(r[0], "date")}
        import datetime as dt
        assert by_date[dt.date(2026, 12, 14)][6] == 80 and by_date[dt.date(2026, 12, 28)][6] == 80   # LTP
        assert by_date[dt.date(2026, 12, 21)][6] == 40 and by_date[dt.date(2026, 12, 21)][3] == 1    # STP week
        assert "300.00 unit miles" in summary                     # 80 + 50, 40 + 50, 80 (Monday 28th)
        for kind, kw, msg in (("month", {"month": "July 2027"}, "outside the timetable"),
                              ("month", {"month": "Smarch"}, "not a month"),
                              ("custom", {"start": "20/12/2026", "end": "14/12/2026"}, "the wrong way round"),
                              ("custom", {"start": "x", "end": "14/12/2026"}, "not a date"),
                              ("other", {}, "not a period")):
            with pytest.raises(StatsPackError, match=msg):
                period_mileage(plan, opts(d, [0]), kind, "test", **kw)
        assert pm.months(plan.trent)[:2] == ["December 2026", "January 2027"] and len(pm.months(plan.trent)) == 6


def test_mileage_by_date_split_compares_each_part_with_the_main_one():
    """BI1's Monday diagram changes from 01/02/2027 (an LTP scheme running only its 10-mile ECS move): the period's
    Mileage by Date Split shows each part's miles a week and the change against the main part (the longer, from
    01/02); the run says so. The day's Stats Pack takes the main part's version, and says so."""
    import copy

    from rstools.statspack import period as pm
    from rstools.statspack.engine import period_mileage
    from rstools.statspack.model import _pick_diagrams
    with tempfile.TemporaryDirectory() as d:
        plan = setup_plan(d)
        ltp = next(x for x in plan.trent.diagrams if x.key == "BI1" and x.days_code == "MO")
        later = copy.deepcopy(ltp)
        ltp.end, later.start = "31/01/2027", "01/02/2027"
        later.rows = [ltp.rows[0], ltp.rows[-1]]
        plan.trent.diagrams.append(later)
        parts = pm.date_splits(plan.trent)
        assert [p.dates() for p in parts] == ["13/12/26 to 31/01/27", "01/02/27 to 15/05/27"]
        whole, warnings, _s = period_mileage(plan, opts(d, [0]), "timetable", "test")
        import openpyxl
        ws = openpyxl.load_workbook(whole[0])["Mileage by Date Split"]
        rows = {r[0]: r for r in ws.iter_rows(min_row=4, values_only=True) if r[0] and "/" in str(r[0])}
        assert set(rows) == {"13/12/26 to 31/01/27", "01/02/27 to 15/05/27 (main part)"}
        first, main = rows["13/12/26 to 31/01/27"], rows["01/02/27 to 15/05/27 (main part)"]
        assert first[3] == 50 and main[3] == 104 and main[8] == 0 and first[8] > 0 and first[9] > 0
        assert round(first[8] + main[6], 2) == first[6]
        assert not first[10] and not main[10]       # the cause: only a summer timetable or leaf fall is named
        assert any("see Mileage by Date Split against the main part: 13/12/26 to 31/01/27: +" in w for w in warnings)
        picked, notes = _pick_diagrams(plan.trent, 0)
        assert next(x for x in picked if x.key == "BI1") is later and any("date split" in n for n in notes)



def test_a_return_to_the_main_timetable_shares_the_main_part_s_row():
    """4.37.25, the owner's choice: BI1's Monday diagram changes for February only, then goes back. Mileage by
    Date Split has the main part's row first, naming both its ranges and adding up their miles, and a row for
    February."""
    import copy

    import openpyxl

    from rstools.statspack import period as pm
    from rstools.statspack.engine import period_mileage
    with tempfile.TemporaryDirectory() as d:
        plan = setup_plan(d)
        ltp = next(x for x in plan.trent.diagrams if x.key == "BI1" and x.days_code == "MO")
        feb, after = copy.deepcopy(ltp), copy.deepcopy(ltp)
        ltp.end, feb.start, feb.end, after.start = "31/01/2027", "01/02/2027", "28/02/2027", "01/03/2027"
        feb.rows = [ltp.rows[0], ltp.rows[-1]]
        plan.trent.diagrams += [feb, after]
        parts = pm.date_splits(plan.trent)
        assert [p.dates() for p in parts] == ["13/12/26 to 31/01/27", "01/02/27 to 28/02/27", "01/03/27 to 15/05/27"]
        whole, _warnings, _s = period_mileage(plan, opts(d, [0]), "timetable", "test")
        ws = openpyxl.load_workbook(whole[0])["Mileage by Date Split"]
        rows = [r for r in ws.iter_rows(min_row=4, values_only=True) if r[0] and "/" in str(r[0])]
        assert [r[0] for r in rows] == ["13/12/26 to 31/01/27 and 01/03/27 to 15/05/27 (main part)",
                                        "01/02/27 to 28/02/27"]
        main, feb_row = rows
        assert main[3] == 50 + 76 and feb_row[3] == 28 and main[8] == 0 and feb_row[8] < 0

DEPOT_GROUPS = {
    "Lovers Walk": ("LOVRSWS",),
    "Selhurst": ("SLHRSTD", "SLHRSTF", "SLHDGUL", "SLHDSRX", "SLHDTRB", "SLHDYRD"),
    "St Leonards": ("STLNDEM",),
    "Stewarts Lane": ("STWTTMD", "STWTBS"),
    "Hornsey": ("HRNSYMD", "HRNSDRS", "HRNS176"),
    "Three Bridges": ("THBDUTD", "THBDUTE", "THBDNCS", "THBDDTE", "THBDTGS", "THBDTGE"),
    "Bedford Cauldwell": ("BEDFDCD", "BEDFDWR", "BEDFDCS", "BEDFCW2"),
    "Cricklewood": ("CRKLDAE", "CRKLDPS", "CRKLWRL", "CRKLREC", "CRKLDNJ"),
}
NOT_DEPOTS = ("LTLHSHD", "LTLHOSH", "LTLHWSR", "LTLHUPS", "STRHSH", "STRHDS", "WLWYCSD", "LTCEMUS", "SELHRST")


def _tiploc_names():
    import csv
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "rstools", "timetable",
                        "tiplocs.csv")
    with open(path, encoding="utf-8-sig") as fh:
        return {r["TIPLOC"]: r["Name"] for r in csv.DictReader(fh)}


def test_built_in_depots_are_the_sngx_and_tlgn_depots():
    """Every road of each SNGX and TLGN depot is in the built-in list under its depot, and stabling sidings
    (Littlehampton, Streatham Hill - named 'Shed') are not depots, by TIPLOC or by name."""
    import csv
    from rstools.statspack.units import DEFAULT_DEPOTS, Depots
    names = _tiploc_names()
    with tempfile.TemporaryDirectory() as d:
        depots = Depots.load(names, os.path.join(d, "none.csv"))
        for group, tips in DEPOT_GROUPS.items():
            for t in tips:
                assert depots.depot_of(t) == group, (t, depots.depot_of(t))
        for t in NOT_DEPOTS:
            assert depots.depot_of(t) == "", t
        for n in ("Littlehampton Shed", "Littlehampton O. Shed", "Streatham Hill Shed"):
            assert depots.depot_of(n) == "", n
        assert depots.depot_of("Hornsey E.M.U.D.") == "Hornsey"
    with open(DEFAULT_DEPOTS, encoding="utf-8-sig") as fh:
        rows = list(csv.DictReader(fh))
    groups = {r["Depot"] for r in rows if r["Depot"]}
    assert groups == set(DEPOT_GROUPS), groups
    for r in rows:                                   # every TIPLOC row is a real location
        t = r["TIPLOC"]
        if " " not in t and "." not in t:
            assert t in names, t
        if r["Depot"]:
            assert r["Operator"] in ("SNGX", "TLGN"), r


def test_old_user_depot_list_is_brought_up_to_date():
    """A user's depots.csv copied from the earlier list (Littlehampton and Streatham Hill as depots) is rewritten:
    the retired rows take the built-in values, missing depots are added, the user's own changes are kept, and
    nothing else in the folder is touched."""
    from rstools.statspack.units import Depots, upgrade_user_depots
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "depots.csv")
        with open(p, "w", encoding="utf-8-sig", newline="") as fh:
            fh.write("TIPLOC,Depot\nLOVRSWS,Lovers Walk\nSTRHSH,Streatham Hill\nLTLHSHD,Littlehampton\n"
                     "LTLHOSH,Lham sheds\nXYZ123,My depot\n")
        other = os.path.join(d, "depots.csv.tmp")
        with open(other, "w") as fh:
            fh.write("keep me")
        assert upgrade_user_depots(p)
        assert not upgrade_user_depots(p)            # once only
        with open(other) as fh:
            assert fh.read() == "keep me"
        depots = Depots.load({}, p)
        assert depots.depot_of("STRHSH") == "" and depots.depot_of("LTLHSHD") == ""
        assert depots.depot_of("LTLHOSH") == "Lham sheds"           # the user's own change
        assert depots.depot_of("XYZ123") == "My depot"
        assert depots.depot_of("CRKLDPS") == "Cricklewood" and depots.depot_of("STLNDEM") == "St Leonards"
        with open(p, encoding="utf-8-sig") as fh:
            text = fh.read()
        assert text.startswith("TIPLOC,Depot,Operator") and "CRKLDPS,Cricklewood,TLGN" in text
        assert "STRHSH,Streatham Hill" not in text
        assert ",," not in text and "LTLHSHD" not in text   # no 'not a depot' rows left in the depot list...
        from rstools.statspack import stabling
        listed = stabling.keys(os.path.join(d, "stabling.csv"))
        assert {"STRHSH", "LTLHSHD"} <= listed                # ...they are stabling locations


def test_stabling_locations_found_in_inputs_are_added_once_and_never_as_depots(tmp_path, monkeypatch):
    from rstools.statspack import stabling
    path = str(tmp_path / "stabling.csv")
    monkeypatch.setattr(stabling, "user_stabling_path", lambda: path)
    said = []
    got = stabling.learn([("BRGHTN", "Brighton", "SNGX"), ("LOVRSWS", "Lovers Walk", "SNGX"),
                          ("STRHSH", "Streatham Hill", "SNGX")], lambda t: t == "LOVRSWS", "plan.xml", said.append)
    assert got == ["Brighton (BRGHTN)"] and "Stabling locations" in said[0]   # depots and listed ones left out
    assert stabling.learn([("BRGHTN", "Brighton", "SNGX")], lambda t: False, "plan.xml", said.append) == []
    rows = stabling.read_rows(path)
    assert [r["TIPLOC"] for r in rows if r["TIPLOC"] == "BRGHTN"] == ["BRGHTN"]
    assert rows[-1]["Found"].startswith("plan.xml ")
    from rstools.statspack.units import Depots
    depots = Depots.load({"STRHSH": "Streatham Hill Shed"}, str(tmp_path / "depots.csv"))
    assert depots.depot_of("STRHSH") == "" and depots.depot_of("Streatham Hill Shed") == ""


def test_retired_rows_ignored_when_the_user_list_cannot_be_rewritten():
    from rstools.statspack.units import Depots
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "depots.csv")
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("TIPLOC,Depot\nSTRHSH,Streatham Hill\n")
        assert Depots.load({}, p).depot_of("STRHSH") == ""


def test_berthing_places_flag_depots():
    from rstools.berthing import auto
    from rstools.statspack.units import Depots

    class Stay:
        def __init__(self, loc):
            self.loc, self.fleet = loc, "700/0"

    class B:
        stays = [Stay("LTLHSHD"), Stay("CRKLDPS"), Stay("STRHSH"), Stay("THBDTGS")]
    with tempfile.TemporaryDirectory() as d:
        places = auto.places(B(), {}, Depots.load({}, os.path.join(d, "none.csv")), ())   # type: ignore[arg-type]
    flags = {p.tiploc: p.depot for p in places}
    assert flags == {"LTLHSHD": False, "CRKLDPS": True, "STRHSH": False, "THBDTGS": True}, flags


def test_a_headcode_used_twice_in_a_day_is_two_trains():
    """An ECS headcode reused in the evening is a second train, not a 'Change of Formation' of the morning one."""
    from rstools.statspack.model import Diagram, Move, _build_trains
    d = Diagram("SL", "101", "377/4", "", 4, None)
    d.moves = [Move("5A01", "VIC", "SLD", 6 * 3600, 6 * 3600 + 900, None, None, 3.0, ("SL101",), []),
               Move("5A01", "BTN", "LVW", 19 * 3600, 19 * 3600 + 600, None, None, 1.0, ("SL101",), [])]
    trains = _build_trains([d])
    assert [(t.origin, t.dest, t.miles) for t in trains] == [("VIC", "SLD", 3.0), ("BTN", "LVW", 1.0)]
    assert all(p.ends == "End of Service" for t in trains for p in t.parts)


def test_377q_rows_are_electric_units():
    """The 377Q rows (a 377 running as a ghost train) were shipped as diesel: corrected to EMU in a user's copy
    still holding the old value, never over a value the user chose."""
    import csv
    import tempfile
    from rstools.statspack import fleet as F
    _h, rows = F._read_csv(F.DEFAULT_CSV)
    assert {r["Power Type"] for r in rows if r["Class Name"].endswith("377Q")} == {"EMU"}
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "fleet.csv")
        for r in rows:
            if r["Class Name"] in ("3 377Q", "4 377Q"):
                r["Power Type"] = "D"
            if r["Class Name"] == "5 377Q":
                r["Power Type"] = "AC"                       # the user's own
        F._write(path, rows)
        F._upgrade(path)
        with open(path, encoding="utf-8-sig") as fh:
            got = {r["Class Name"]: r["Power Type"] for r in csv.DictReader(fh)}
        assert (got["3 377Q"], got["4 377Q"], got["5 377Q"]) == ("EMU", "EMU", "AC")


def test_171q_row_is_a_diesel_unit_like_the_171s():
    """The 171Q row was shipped as 'D' where every other diesel row says 'DMU': corrected in a user's copy still
    holding the old value, never over the user's own; either way the fleet counts as diesel."""
    import csv
    import tempfile
    from rstools.statspack import fleet as F
    from rstools.statspack.engine import DIESEL_POWER
    _h, rows = F._read_csv(F.DEFAULT_CSV)
    assert {r["Power Type"] for r in rows if r["Class Name"].startswith(("171", "2 171"))} == {"DMU"}
    assert {"D", "DMU"} <= DIESEL_POWER
    for own in ("D", "Diesel"):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "fleet.csv")
            for r in rows:
                if r["Class Name"] == "2 171Q":
                    r["Power Type"] = own
            F._write(path, rows)
            F._upgrade(path)
            with open(path, encoding="utf-8-sig") as fh:
                got = {r["Class Name"]: r["Power Type"] for r in csv.DictReader(fh)}
            assert got["2 171Q"] == ("DMU" if own == "D" else own)


# --------------------------------------------------------------------------- #
# audit Batch 2: Stats Pack correctness
# --------------------------------------------------------------------------- #
def test_wash_gap_counts_stabled_days_before_a_wash_day():
    """TEST-15 (HIGH-05): Monday unwashed, stabled Tuesday to Thursday, washed Friday is 4 days without a wash."""
    from rstools.statspack.units import DayDiagram, UnitWeek, over_wash_limit

    def day(d, washes):
        return DayDiagram(d, f"SX{d}", "377/4", "BRGHTN", 300, "BRGHTN", 1400, washes, 0, 0)

    unit = UnitWeek([day(0, 0), day(4, 1)])
    assert unit.wash_gap == 4 and over_wash_limit([unit]) == [unit]
    assert UnitWeek([day(0, 1), day(1, 0), day(2, 1)]).wash_gap == 1


def test_every_day_tab_name_is_read_back_after_it_is_saved():
    """MED-13 / TEST-17 (ThO pack): every day's copy of every tab, as saved (31 characters, no trailing space), is
    recognised when two packs are compared, the ThO tabs whose cut name ended in a space included."""
    from rstools.days import DAYS
    from rstools.fsutil import sheet_title
    from rstools.statspack.compare import _base_name
    from rstools.statspack.stats import TAB_ORDER, day_tab
    for code in DAYS:
        for name in TAB_ORDER:
            saved = sheet_title(day_tab(code, name))
            assert saved == day_tab(code, name) and _base_name(saved) == name, (code, name)
    assert day_tab("ThO", "Vehicle Counts at Stops by Peak") == "ThO Vehicle Counts at Stops by"
    assert day_tab("ThO", "Vehicle Mileage by Service Code") == "ThO Vehicle Mileage by Service"


def test_calling_pattern_counts_every_run_of_a_headcode():
    """MED-14 / TEST-17: a headcode that runs twice in a day is counted twice, as in Service Miles."""
    from types import SimpleNamespace
    from rstools.statspack.model import Diagram, Move, _build_trains
    from rstools.statspack.stats import calling_patterns
    d = Diagram("SL", "101", "377/4", "", 4, None)
    d.moves = [Move("1A01", "VIC", "BTN", 6 * 3600, 7 * 3600, None, None, 50.0, ("SL101",), []),
               Move("1A01", "VIC", "BTN", 19 * 3600, 20 * 3600, None, None, 50.0, ("SL101",), [])]
    trains = _build_trains([d])
    assert len(trains) == 2
    tabs = calling_patterns(SimpleNamespace(trains=trains, diagrams=[d]))
    for t in tabs:
        assert [r.cells[:6] for r in t.rows] == [["VIC", "BTN", "", 2, 0, 2]]


def test_wheel_turning_time_is_the_same_on_the_formation_and_unit_tabs():
    """LOW-54: the part of a move outside the XML legs counts on the Formation tab as it does on the Unit tab."""
    from types import SimpleNamespace
    from rstools.statspack.attune import Leg
    from rstools.statspack.model import Diagram, Move, Part, wheel_time
    from rstools.statspack.stats import formation_tabs, unit_tabs
    legs = [Leg("A", 6 * 3600 + 300, "B", 6 * 3600 + 1500, None, None, True, True, "", "")]
    assert wheel_time(legs, 6 * 3600, 6 * 3600 + 1800) == 1800 and wheel_time([], 0, 600) == 600
    d = Diagram("SL", "101", "377/4", "", 4, None)
    d.moves = [Move("1A01", "A", "B", 6 * 3600, 6 * 3600 + 1800, None, None, 10.0, ("SL101",), legs)]
    model = SimpleNamespace(all_diagrams={"SL101": d}, diagrams=[d])
    part = Part("1A01", "A", "B", 6 * 3600, 6 * 3600 + 1800, None, None, 10.0, ("SL101",), legs)
    form = {t.name: t for t in formation_tabs(model, [(None, part)])}["Wheel Turning Time by Formation"]
    unit = {t.name: t for t in unit_tabs(model)}["Wheel Turning Time by Unit"]
    assert d.moves[0].wheel == 1800
    from rstools.statspack.stats import Dur
    durs = lambda t: [c for c in t.rows[0].cells if isinstance(c, Dur)]
    assert durs(form) and durs(form) == durs(unit)                  # 30 minutes on both, not 20 on the Formation tab


def test_a_report_only_in_the_original_pack_is_compared():
    """LOW-55: a unit or capacity report that only the original has is listed, every row 'only in original'."""
    from rstools.statspack.report_compare import compare_reports
    from rstools.statspack.units import Report
    old = [Report("Next-Day Checks", "t", ["Day", "Diagram", "Fleet", "Check", "Detail"], [["MO", "SX1", "377/4",
                                                                                            "x", "y"]])]
    out = compare_reports(old, [], "a", "b")
    names = [r.name for r in out]
    assert "Next-Day Checks" in names
    summary = {r[0]: r for r in out[0].rows}
    assert summary["Next-Day Checks"][3] == 1                     # one row only in the original


def test_averages_round_halves_up_everywhere():
    """LOW-58: 1/8 is 0.13 (not 0.12) in the workbook, and the PDF / Word text shows the same."""
    from rstools.statspack.model import round_half_up
    from rstools.statspack.output import _show
    from rstools.statspack.units import _fleet_row
    assert round_half_up(1 / 8) == 0.13 and round_half_up(0.125) == 0.13 and round_half_up(2.675) == 2.68
    assert round_half_up(0.25, 1) == 0.3 and round_half_up(-0.125) == -0.13
    assert _fleet_row("377/4", [8, 1, 0, 0, 0, 0], "washes")[4] == 0.13
    assert _show(2.675, False) == "2.68"


def test_resolving_formations_leaves_the_shared_diagram_lists_in_order():
    """LOW-62: choosing a diagram by depot never reorders the shared list of diagrams with that number, so the
    next look-up (from a third depot) gets the same answer whatever was looked up first."""
    from types import SimpleNamespace
    from rstools.statspack.model import Diagram, Move, _resolve_formations

    def run(first_su):
        bi, su = Diagram("BI", "164", "377/4", "", 4, None), Diagram("SU", "164", "377/3", "", 3, None)
        a, z = Diagram("SU", "1", "377/3", "", 3, None), Diagram("ZZ", "2", "377/3", "", 3, None)
        a.moves = [Move("1A01", "X", "Y", 100, 200, None, None, 1.0, ("164",), [])]
        z.moves = [Move("1A02", "X", "Y", 300, 400, None, None, 1.0, ("164",), [])]
        order = [a, z] if first_su else [z, a]
        diags = {d.key: d for d in [bi, su] + order}
        _resolve_formations(diags, SimpleNamespace(diagrams=[]), SimpleNamespace(get=lambda f: None))
        return a.moves[0].formation, z.moves[0].formation

    assert run(True)[1] == run(False)[1] == (Diagram("BI", "164", "377/4", "", 4, None).key,)
    assert run(True)[0] == (Diagram("SU", "164", "377/3", "", 3, None).key,)


def test_standing_only_capacity_chooses_the_formation_by_standing_room(monkeypatch):
    """LOW-64: with standing room only, the train's largest formation is the one with the most standing room."""
    from types import SimpleNamespace
    from rstools.statspack import seats as S
    small_seats_big_stand = S.Capacity(units=1, standard=100, standing=300)
    big_seats_small_stand = S.Capacity(units=1, standard=200, standing=50)
    caps = {"p1": (small_seats_big_stand, "A"), "p2": (big_seats_small_stand, "B")}
    parts = [SimpleNamespace(name="p1", formation=()), SimpleNamespace(name="p2", formation=())]
    tr = SimpleNamespace(stype="In Service", parts=parts, headcode="1A01", dep=0)
    monkeypatch.setattr(S, "calls", lambda t: [SimpleNamespace(part=p) for p in parts])
    monkeypatch.setattr(S, "capacity", lambda part, model, fleet: caps[part.name])
    matcher = SimpleNamespace(matches=lambda *a: True, group=SimpleNamespace(kind="group"), on_route=lambda c: True)
    model = SimpleNamespace(trains=[tr], all_diagrams={}, day=0)
    stand = S.seats_for_day(model, None, matcher, None, set(), seating=False, standing=True)
    seat = S.seats_for_day(model, None, matcher, None, set())
    assert stand[0].formation == "A" and seat[0].formation == "B"


def test_cet_note_says_more_than_the_limit():
    """LOW-65: the CET note says 'more than 3 days', the rule it states."""
    from rstools.statspack.units import CET_LIMIT, DayDiagram, UnitWeek, wash_cet_reports
    u = UnitWeek([DayDiagram(0, "SX0", "377/4", "A", 300, "A", 1400, 0, 1, 0, passenger=True)])
    (rep,) = [r for r in wash_cet_reports([u], {0: u.diagrams}, "week", ("cets",)) if r.name == "CETs by Unit"]
    assert f"more than {CET_LIMIT} days in service without a CET" in rep.note


def test_fuel_check_matches_diesel_power_types_exactly():
    """LOW-57 (engine part): only a diesel Power Type (D, DMU, DEMU) makes a fleet diesel, not any type that
    starts with 'D'."""
    from rstools.statspack.engine import DIESEL_POWER
    assert {"D", "DMU", "DEMU"} <= DIESEL_POWER and "DUAL" not in DIESEL_POWER and "DC" not in DIESEL_POWER


def test_the_377dq_row_is_not_diesel():
    """LOW-57 (owner: '4 377DQ' is not a diesel): the built-in row is EMU, a user's copy still holding the shipped
    'D' is corrected, so the fleet is not in the Fuel Check."""
    import csv
    import tempfile
    from rstools.statspack import fleet as F
    _h, rows = F._read_csv(F.DEFAULT_CSV)
    assert next(r["Power Type"] for r in rows if r["Class Name"] == "4 377DQ") == "EMU"
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "fleet.csv")
        for r in rows:
            if r["Class Name"] == "4 377DQ":
                r["Power Type"] = "D"
        F._write(path, rows)
        F._upgrade(path)
        with open(path, encoding="utf-8-sig") as fh:
            got = {r["Class Name"]: r["Power Type"] for r in csv.DictReader(fh)}
        assert got["4 377DQ"] == "EMU"


def test_inferred_links_work_out_each_place_pair_once(monkeypatch):
    """IMP-18: following units without next-day workings compares each stabling place with each start place once
    (it was done again for every unit, day and tier)."""
    from rstools.statspack import units as U
    from rstools.statspack.trent import TrentData, TrentDiagram, TrentRow
    calls = []
    real = U._closeness
    monkeypatch.setattr(U, "_closeness", lambda a, b, d: (calls.append((a, b)), real(a, b, d))[1])
    diagrams = [TrentDiagram("BI", str(k), "SX", "LTP", "13/12/2026", "15/05/2027", "377/4",
                             [TrentRow(loc, None, 300 + k, f"5A{k:02d}BI", "", [str(k)], 1.0),
                              TrentRow(end, 900, None, "", "STABLD", [], None, ap="1")], 1.0, 0.0, 1.0)
                for k, (loc, end) in enumerate([("BRGHTN", "HORSHAM"), ("HORSHAM", "BRGHTN"), ("VICTRIC", "BRGHTN"),
                                                ("BRGHTN", "VICTRIC")] * 3)]
    U.follow_units(TrentData("t", diagrams, [], "VL29"), None, list(range(5)))
    assert calls and len(calls) == len(set(calls))


def test_one_run_for_the_window_and_the_command_line(tmp_path, capsys):
    """IMP-03: the Stats Pack window and the command line both run engine.run_task, so they treat days a plan
    does not have, and a pack with nothing in it, the same way."""
    import ast
    import TrainPlanningTools as cli
    from rstools.statspack.engine import run_task
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    def calls(path, fn):
        tree = ast.parse(Path(root, path).read_text(encoding="utf-8"))
        nodes = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and (fn is None or n.name == fn)]
        return {c.func.id if isinstance(c.func, ast.Name) else getattr(c.func, "attr", "")
                for node in nodes for c in ast.walk(node) if isinstance(c, ast.Call)}
    for path, fn in (("tpt_qt/statspack/tab.py", None), ("rstools/commands/statspack.py", "statspack_cli"),
                     ("rstools/commands/statspack.py", None)):     # (and nowhere else in the commands' module)
        used = calls(path, fn)
        assert "run_task" in used and not used & {"build_pack", "compare_plans", "unit_reports", "seats_report",
                                                  "load_plan"}, (path, used)
    d = str(tmp_path)
    plan_x, plan_d = os.path.join(d, "a.xml"), os.path.join(d, "a.docx")
    write_xml(plan_x)
    write_docx(plan_d, plan_lines())                         # Monday and Tuesday only
    with pytest.raises(SystemExit):
        cli.statspack_cli(["--xml", plan_x, "--trent", plan_d, "--days", "SU", "--out", d])
    assert "Error: None of the ticked days are in the TRENT unit print" in capsys.readouterr().out
    told = []
    with pytest.raises(StatsPackError, match="No diagrams match"):
        run_task("create", {"xml_a": plan_x, "trent_a": plan_d},
                 PackOptions(days=[0, 1], operators={"NONE"}, fleets=None, output_dir=d), missing=told.append)
    assert os.listdir(d) == ["a.docx", "a.xml"]                # nothing written


def test_a_day_only_one_plan_has_is_said_not_dropped_quietly():
    """Compare two plans: a day in the original plan's TRENT print and not the updated one's is not compared, and
    the run says so (a warning for the log, not in the output file)."""
    from rstools.statspack.engine import run_task
    with tempfile.TemporaryDirectory() as d:
        lines = plan_lines()
        cut = next(i for i, ln in enumerate(lines) if "TO     LTP" in ln)
        for name, body in (("a", lines), ("b", lines[:cut])):
            write_xml(os.path.join(d, f"{name}.xml"))
            write_docx(os.path.join(d, f"{name}.docx"), body)
        files = {k: os.path.join(d, f) for k, f in (("xml_a", "a.xml"), ("trent_a", "a.docx"), ("xml_b", "b.xml"),
                                                     ("trent_b", "b.docx"))}
        told = []
        _outs, warnings, _summary = run_task("plans", files, opts(d, [0, 1]), missing=told.extend)
        assert "Tuesday is only in the original plan's TRENT print, so it is not compared." in warnings
        assert told == ["Updated plan: not in the TRENT print: Tue."]


def test_period_and_time_words():
    from rstools.statspack.period import PeriodError, parse_date, resolve
    from rstools.statspack.seats import SeatsError, parse_time
    with pytest.raises(PeriodError, match="Type the first date"):
        parse_date("", "first date")
    with pytest.raises(SeatsError, match="Type both times"):
        parse_time(" ")
    with tempfile.TemporaryDirectory() as d:
        plan = setup_plan(d)
        with pytest.raises(PeriodError, match="is outside the timetable"):      # the same words as for a month
            resolve(plan.trent, "custom", start="01/01/2030", end="31/01/2030")


def test_a_timetable_summary_says_which_days_have_no_trains():
    """The summary's days are the days the XML's trains run (not its unit diagrams), and a ticked day with no trains
    is said in the log rather than left as an empty sheet."""
    from rstools.statspack import choices
    from rstools.statspack.engine import run_task
    with tempfile.TemporaryDirectory() as d:
        x = os.path.join(d, "a.xml")
        write_xml(x)
        _outs, warnings, _summary = run_task("summary", {"xml_a": x}, opts(d, [0, 5]))
        assert warnings == ["Saturday: no passenger trains in the XML for the ticked operators and fleets."]
        train_days = choices.read_xmls([[x]])[4]
        assert train_days == {0, 1}
        assert choices.day_note("summary", [0, 5], {0}, set(), train_days)[0] == "Not in the XML: Sat"


def test_report_comparison_says_a_changed_time_of_day_is_changed_not_a_number():
    from rstools.statspack import report_compare
    from rstools.statspack.stats import Clock, Dur
    assert not report_compare._num(Clock(21600)) and report_compare._num(Dur(60)) and report_compare._num(3)


def test_blank_cells_are_written_only_where_their_fill_or_border_shows():
    """Excel's Check Performance counts every formatted blank cell and calls a workbook with many of them
    unoptimized; the Stats Pack's lists had hundreds of thousands (a font and alignment on empty columns)."""
    from rstools.statspack.xlsxw import SharedStrings, SheetWriter, Styles
    st = Styles()
    plain = st.xf({"sz": 13.0, "h": "center", "v": "top"})
    boxed = st.xf({"sz": 13.0, "border": {"top": "thin", "bottom": "thin"}})
    shaded = st.xf({"sz": 13.0, "fill": "FFFFFF00"})
    sw = SheetWriter(SharedStrings(), st)
    sw.row([(1, "A", plain), (2, None, plain), (3, "", plain), (4, None, boxed), (5, "", shaded), (6, 7, plain)])
    row = sw.rows[0]
    assert 'r="A1"' in row and 'r="F1"' in row and 'r="D1"' in row and 'r="E1"' in row
    assert 'r="B1"' not in row and 'r="C1"' not in row


def test_a_chosen_xml_that_has_gone_is_named_not_asked_for():
    """The window's Stats Pack said 'Choose the Attune XML file.' for an XML chosen but since moved (audit 4)."""
    from rstools.statspack.engine import StatsPackError
    with tempfile.TemporaryDirectory() as d:
        plan = setup_plan(d)
        gone = os.path.join(d, "gone.xml")
        with pytest.raises(StatsPackError, match="gone.xml could not be found. .*\n.*gone.xml"):
            load_plan(PlanInputs(gone, plan.trent.path))
        with pytest.raises(StatsPackError, match="Choose the Attune XML file"):
            load_plan(PlanInputs("", plan.trent.path))


def test_trent_times_after_midnight_are_continued_as_before():
    """Audit 4: a TRENT print's times are continued past 24:00 with rstools.clock (they had a copy of the rule of
    their own); these are the results that copy gave. Each time is put on from the one before it, so a time the
    print already writes past midnight ('24.46') stays as printed."""
    from rstools.statspack.trent import TrentDiagram, TrentRow, _unroll_times

    def unrolled(times):
        d = TrentDiagram("SL", "601", "SX", "LTP", "", "", "377")
        d.rows = [TrentRow("X", a, b, "", "", [], None) for a, b in times]
        _unroll_times(d)
        return [(r.arr, r.dep) for r in d.rows]
    h = 60
    assert unrolled([(None, 23 * h + 50), (10, 15), (5 * h, None)]) == [(None, 1430), (1450, 1455), (1740, None)]
    assert unrolled([(23 * h + 50, 30), (24 * h + 46, None)]) == [(1430, 1470), (1486, None)]   # '24.46' as printed
    assert unrolled([(23 * h + 50, 10), (23 * h + 55, None)]) == [(1430, 1450), (1435, None)]   # a step back < 6 h
    assert unrolled([(6 * h, 20 * h), (h, 12 * h), (2 * h, None)]) == [(360, 1200), (1500, 2160), (3000, None)]
    assert unrolled([(99 * h + 99, 0), (None, None)]) == [(6039, 5760), (None, None)]          # the most a print holds
    assert unrolled([]) == []


def test_audit5_a_list_that_cannot_be_read_is_never_written_over(tmp_path, monkeypatch):
    """STK-12: a stabling or depot list with its heading typed over read as empty, and was then written back
    without the user's rows. It is left as it is; a list that reads keeps the user's own columns."""
    from rstools.statspack import stabling
    from rstools.statspack.units import upgrade_user_depots
    path = tmp_path / "stabling.csv"
    monkeypatch.setattr(stabling, "user_stabling_path", lambda: str(path))
    place = [("BRGHTN", "Brighton", "SNGX")]
    for spoilt in (b"Code,Location\r\nMYSDG,My siding\r\n", b"TIPLOC,Location\r\nMYSDG,\x81\x8d\r\n"):
        path.write_bytes(spoilt)
        said = []
        assert stabling.learn(place, lambda t: False, "plan.xml", said.append) == []
        assert path.read_bytes() == spoilt and "could not be read" in said[0]
    path.write_text("TIPLOC,Location,My note\nMYSDG,My siding,Keep clear\n", encoding="utf-8")
    assert stabling.learn(place, lambda t: False, "plan.xml") == ["Brighton (BRGHTN)"]
    rows = stabling.read_rows(str(path))
    assert [(r["TIPLOC"], r["My note"]) for r in rows] == [("MYSDG", "Keep clear"), ("BRGHTN", "")]
    depots = tmp_path / "depots.csv"
    depots.write_text("TIPLOC,Shed\nXYZ123,My depot\n", encoding="utf-8")
    was = depots.read_bytes()
    assert not upgrade_user_depots(str(depots)) and depots.read_bytes() == was


def test_audit5_a_note_for_a_diagram_that_does_not_run_gives_way_to_the_one_that_does():
    """STK-16: the unit reports took a next-day note whose diagram does not run that day."""
    from rstools.statspack.attune import AttuneData, UnitDiagram
    from rstools.statspack.units import xml_links
    x = AttuneData(path="x", plan="", start="", end="", locations={}, trains={}, diagram_days=set(), warnings=[],
                   unit_diagrams=[UnitDiagram("BI", "1", {0}, ["BI7 05+00TO", "BI8 05+30TO"]),
                                  UnitDiagram("BI", "8", {1}, ["Stabld"]), UnitDiagram("BI", "7", {2}, ["Stabld"])])
    assert xml_links(x)[0][(0, "BI1")] == (1, "BI8")


def test_audit5_a_fleet_added_changes_no_other_fleets_total():
    """STK-9: Diagram Summary's totals were matched by their place, so one new fleet changed every other total."""
    from rstools.statspack.compare import diff_table, headers_of
    from rstools.statspack.stats import Row, Table

    def table(fleets, day=None):
        lead = [day] if day else []
        rows = []
        for f, miles in fleets:
            rows.append(Row(lead + [f, "BI", "1", "BRGHTN", "Brighton", None, "VIC", "Victoria", None, miles, None,
                                    1.0, None, None]))
            rows.append(Row(lead + ["Total"] + [None] * 8 + [miles, None, 1.0, None, None], "total"))
        return Table("Diagram Summary", rows, key_cols=3 + bool(day), has_day=bool(day))
    for day in (None, "Monday"):
        old, new = table([("377/4", 5.0), ("700/0", 7.0)], day), table([("313/2", 3.0), ("377/4", 5.0), ("700/0", 7.0)],
                                                                       day)
        marks, removed, diffs = diff_table(old, new, headers_of(new))
        assert len(diffs) == 2                          # (the new fleet's row and its total)
        assert {k[0] for k in marks} == {0, 1} and not removed


def test_audit5_mileage_by_date_counts_only_the_diagrams_of_the_fleets_chosen():
    """STK-22: its diagram counts took every operator's and fleet's, though its miles did not."""
    import dataclasses

    import openpyxl
    from rstools.statspack.engine import period_mileage
    with tempfile.TemporaryDirectory() as d:
        plan = setup_plan(d)
        got = {}
        for name, fleets in (("all", None), ("one", {"377/4"})):
            chosen = dataclasses.replace(opts(d, [0]), fleets=fleets)
            files, _w, _s = period_mileage(plan, chosen, "custom", name, start="14/12/2026", end="14/12/2026")
            got[name] = [r for r in openpyxl.load_workbook(files[0])["Mileage by Date"].iter_rows(
                min_row=4, values_only=True) if hasattr(r[0], "date")][0][2]
        assert got == {"all": 2, "one": 1}


def _without(path, column, value):
    """The row for `value` taken out of a settings list, as Settings saves it."""
    from rstools import csvfile
    names, rows = csvfile.read(path)
    left = [r for r in rows if r[column] != value]
    assert len(left) == len(rows) - 1
    Path(path).write_text(csvfile.text(names, left), encoding="utf-8-sig", newline="")
    return left


def _has(path, column, value):
    from rstools import csvfile
    return value in [r[column] for r in csvfile.read(path)[1]]


def _corridors_of_5_0_35(folder, monkeypatch, change=lambda rows: rows):
    """The corridor list as 5.0.35 made it (hyphens in the built-in names), after `change`; the path of the list."""
    from rstools import csvfile
    from rstools.statspack import seats as S
    monkeypatch.setattr(S, "user_fleet_path", lambda: str(folder / "fleet.csv"))
    columns, rows = csvfile.read(S.DEFAULT_GROUPS)
    for r in rows:
        r["Name"] = r["Name"].replace(" \u2013 ", " - ")
    path = S.user_groups_path()
    assert csvfile.write(path, columns + ["Mine"], change([{**r, "Mine": "x"} for r in rows]))
    return path


def test_the_built_in_corridors_take_their_new_names_in_the_users_list(tmp_path, monkeypatch):
    """The 28 names with a hyphen are written with an en dash, as routes are. A row still as the built-in list had it
    takes the new name; one the user changed keeps its name and values; one they removed stays removed; none is
    there twice; their own rows and columns stay."""
    from rstools import csvfile
    from rstools.statspack import seats as S
    built_in = [g.name for g in S.load_groups(S.DEFAULT_GROUPS)]
    assert len(built_in) == 35 and sum(" \u2013 " in n for n in built_in) == 28
    assert not any(" - " in n for n in built_in)

    def change(rows):
        kept = [r for r in rows if r["Name"] != "Redhill - Tonbridge"]                      # removed
        next(r for r in kept if r["Name"].startswith("Arun Valley"))["Not via"] = "Hove"        # changed
        return kept + [{**rows[0], "Name": "Mine - and yours", "Mine": "own"},               # their own
                       {**rows[0], "Name": "London Victoria \u2013 Crystal Palace"}]          # already the new name
    path = _corridors_of_5_0_35(tmp_path, monkeypatch, change)
    assert S.ensure_user_groups() == path and not (tmp_path / "groups.csv.old").exists()
    headings, rows = csvfile.read(path)
    names = [r["Name"] for r in rows]
    assert "Brighton Main Line (East Croydon \u2013 Brighton)" in names
    assert "Brighton Main Line (East Croydon - Brighton)" not in names
    assert not any(n.startswith("Redhill") for n in names)
    arun = [r for r in rows if r["Name"].startswith("Arun Valley")]
    assert [(r["Name"], r["Not via"]) for r in arun] == [("Arun Valley Line (Three Bridges - Ford)", "Hove")]
    assert names.count("London Victoria \u2013 Crystal Palace") == 1 and "London Victoria - Crystal Palace" in names
    assert rows[names.index("Mine - and yours")]["Mine"] == "own" and headings[-1] == "Mine"
    assert len(rows) == 36 and len({S.name_key(n) for n in names}) == 35      # (the user's own pair the only one alike)
    before = Path(path).read_bytes()
    S.ensure_user_groups()
    assert Path(path).read_bytes() == before                                    # once: nothing written again
    # a name the user puts back in Settings stays as they wrote it
    for r in rows:
        r["Name"] = r["Name"].replace("Hertford Loop (Alexandra Palace \u2013 Stevenage)", "Hertford Loop (Alexandra "
                                                                                       "Palace - Stevenage)")
    csvfile.write(path, headings, rows)
    S.ensure_user_groups()
    assert _has(path, "Name", "Hertford Loop (Alexandra Palace - Stevenage)")


def test_an_untouched_corridor_list_becomes_the_new_built_in_one(tmp_path, monkeypatch):
    from rstools import csvfile
    from rstools.statspack import seats as S
    path = _corridors_of_5_0_35(tmp_path, monkeypatch)
    S.ensure_user_groups()
    assert [{k: v for k, v in r.items() if k != "Mine"} for r in csvfile.read(path)[1]] == \
        csvfile.read(S.DEFAULT_GROUPS)[1]
    os.unlink(path)                                                             # a new list, made afterwards
    S.ensure_user_groups()
    assert csvfile.read(path)[1] == csvfile.read(S.DEFAULT_GROUPS)[1]


def test_a_corridor_is_found_by_its_old_name_or_its_new_one(tmp_path, monkeypatch):
    """A saved choice, a saved setting or a command holds the name with a hyphen; a row the user changed keeps the
    hyphen while a new choice may be written with the en dash."""
    from rstools.statspack import choices, engine, seats as S
    monkeypatch.setattr(S, "user_fleet_path", lambda: str(tmp_path / "fleet.csv"))
    old, new = "Redhill - Tonbridge", "Redhill \u2013 Tonbridge"
    assert engine.seats_group("Corridor", old).name == engine.seats_group("Corridor", new).name == new
    assert engine.seats_group("Corridor", "  redhill -  tonbridge ").name == new
    assert engine.seats_group("Corridor", "East Croydon - Bri", "reverse").name == \
        "Brighton Main Line (East Croydon \u2013 Brighton)"                        # part of a name
    for g in S.load_groups(S.DEFAULT_GROUPS):                                    # every name, as 5.0.35 had it
        assert engine.seats_group("Corridor", g.name.replace("\u2013", "-")).name == g.name
    listed = choices.corridor_list()
    assert choices.corridor_directions(listed, old) == choices.corridor_directions(listed, new) is not None
    assert choices.corridor_name(listed, old) == new and choices.corridor_name(listed, "Nowhere") == "Nowhere"
    # a list holding both: each is found by its own name exactly
    both = [S.Group("Corridor", old, ["A", "B"]), S.Group("Corridor", new, ["C", "D"])]
    assert [S.named(both, n).route[0] for n in (old, new)] == ["A", "C"]
    assert S.named(both, "") is None
    state = choices.normalise({"mode": "seats", "seats": {"kind": "Corridor", "groups": {"Corridor": old}}},
                              choices.defaults())
    assert choices._check_names(state, []) == ("", "")


def test_a_capacity_report_by_the_old_name_and_the_new_compare_as_the_same(tmp_path, monkeypatch):
    """Two reports of one corridor, one made under its old name, hold the same rows under the same keys."""
    import openpyxl
    from rstools.statspack import seats as S
    from rstools.statspack.engine import seats_report
    from rstools.statspack.report_compare import compare_report
    from rstools.statspack.units import Report
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    plan = setup_plan(str(tmp_path))
    hyphen = "Brighton Main Line (East Croydon - Brighton)"
    old = S.Group(**{**S.named(S.load_groups(S.DEFAULT_GROUPS), hyphen).__dict__, "name": hyphen})
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    new_paths, _w, _s = seats_report(plan, opts(str(tmp_path / "b"), [0]), "Corridor", hyphen, True)
    monkeypatch.setattr(S, "load_groups", lambda path=None: [old])
    old_paths, _w, _s = seats_report(plan, opts(str(tmp_path / "a"), [0]), "Corridor", hyphen, True)
    a, b = openpyxl.load_workbook(old_paths[0]), openpyxl.load_workbook(new_paths[0])
    assert a.sheetnames == b.sheetnames
    assert hyphen in a["Capacity Summary"]["A1"].value and "Croydon \u2013 B" in b["Capacity Summary"]["A1"].value
    for tab in a.sheetnames[:-1]:
        reps = []
        for wb in (a, b):
            rows = list(wb[tab].iter_rows(values_only=True))
            at = next(i for i, r in enumerate(rows) if r[0] in ("Day", "Hour", "Time", "Hour from")
                      or (len(r) > 1 and r[1] is not None))
            reps.append(Report(tab, tab, list(rows[at]), [list(r) for r in rows[at + 1:]]))
        got, counts = compare_report(*reps)
        assert not counts["only_old"] and not counts["only_new"], tab
        assert reps[0].rows == reps[1].rows, tab


def test_a_built_in_row_the_user_removes_stays_removed(tmp_path, monkeypatch):
    """A fleet or depot row removed in Settings came back at the next start (and a removed depot still counted). A
    list kept by an earlier version is given what it lacks once, as before; a row a new version brings still arrives;
    Back to built-in brings them all back."""
    from rstools.fsutil import copy_default
    from rstools.statspack import fleet as F, units as U
    monkeypatch.setattr(F, "user_fleet_path", lambda: str(tmp_path / "fleet.csv"))
    monkeypatch.setattr(U, "user_fleet_path", lambda: str(tmp_path / "fleet.csv"))

    def start_fleet():
        F._CHECKED.clear()
        return F.ensure_user_copy()
    for start, column, gone, built_in in ((start_fleet, "Class Name", "387/3", F.DEFAULT_CSV),
                                          (U.ensure_user_depots, "TIPLOC", "HRNSYMD", U.DEFAULT_DEPOTS)):
        path = start()
        assert os.path.dirname(path) == str(tmp_path)
        seen = Path(os.path.splitext(path)[0] + "_seen.json")
        _without(path, column, gone)
        start()
        start()
        assert not _has(path, column, gone)
        # a list with no note of its rows (an earlier version's): all of them are there after the first start
        seen.unlink()
        start()
        assert _has(path, column, gone)
        # a class or depot new in this version: not one the list has been given yet
        _without(path, column, gone)
        noted = json.loads(seen.read_text(encoding="utf-8"))
        noted["rows"].remove(gone)
        seen.write_text(json.dumps(noted), encoding="utf-8")
        start()
        assert _has(path, column, gone)
        _without(path, column, gone)
        assert copy_default(built_in, path)                      # (Back to built-in writes the app's own list)
        start()
        assert _has(path, column, gone)
        # a list with its rows all gone is the built-in one again, not an empty one
        Path(path).write_text(Path(path).read_text(encoding="utf-8-sig").splitlines()[0] + "\n", encoding="utf-8")
        start()
        assert _has(path, column, gone)
    names = {"HRNSYMD": "Hornsey E.M.U.D."}
    assert U.Depots.load(names).depot_of("HRNSYMD") == "Hornsey"
    _without(str(tmp_path / "depots.csv"), "TIPLOC", "HRNSYMD")
    assert U.Depots.load(names).depot_of("HRNSYMD") == "" and U.Depots.load(names).depot_of("LOVRSWS") == "Lovers Walk"
