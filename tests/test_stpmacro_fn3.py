"""The STP macro workbook's function 3, missing activities (rstools/stpmacro/vba/Missing.bas), against the app's own
(rstools.berthing.activities), on made-up Attune XMLs, a CWN and a berthing chart. The macro is run in LibreOffice;
without it these are skipped (the owner's Excel check covers the macro then)."""
import os
from types import SimpleNamespace

import openpyxl
import pytest
from stpmacro_support import NEEDS_LIBREOFFICE, own_folders

import macro_check_fn3 as F
from test_berthing import train, xml

pytestmark = NEEDS_LIBREOFFICE

ALL, MON, TUE = "NYYYYYYYN", "NNYNNNNNN", "NNNYNNNNN"


def move(o, dep, d, arr, hc, units=()):
    cp = "".join(f'<coupled position="{p}"><diagram id="{n}"/><depot id="BI"/></coupled>'
                 for p, n in enumerate(units, 1))
    return (f'<diagMovement><journey origin="{o}" dep="{dep}" dest="{d}" arr="{arr}">'
            f'<activity trainid="{hc}" trainKey="{hc}"></activity>{cp}</journey></diagMovement>')


def stop(loc, *acts):
    return f'<diagStatic loc="{loc}" time="00:00:00">' + "".join(f'<activity id="{a}"/>' for a in acts) + \
        "</diagStatic>"


def diagram(num, parts, days=ALL, plan="L", start="", end="", fleet="377/4"):
    dates = f' startdate="{start}" enddate="{end}"' if start else ""
    return (f'<unitDiagram id="{num}" type="{plan}" daysrun="{days}"{dates}><depot id="BI"/><res id="{fleet}"/>'
            f'<details>{"".join(parts)}</details></unitDiagram>')


def plan_xml():
    """BI1 ends with no STABLD; BI2 ends with it; BI3 grows to two units and back with no ATTACH or DETACH; BI4 has
    CET at Hove Yard on Monday (a dated version) and not on Tuesday; BI6 stands at Brighton longer than BI5, which
    washes there, and has no WASH; BI7's STP version on Monday has its STABLD, the LTP one does not."""
    trains = [train("5A01", "5A01", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "4", "S3")]),
              train("5A02", "5A02", [("BRGHTN", "21:00:00", "HOVEY36", "21:30:00", "4", "S4")]),
              train("2B01", "2B01", [("HOVE", "07:00:00", "BRGHTN", "07:30:00", "1", "2")]),
              train("2B02", "2B02", [("BRGHTN", "08:00:00", "VIC", "09:00:00", "2", "8")]),
              train("2B03", "2B03", [("VIC", "10:00:00", "BRGHTN", "11:00:00", "8", "5")]),
              train("5A04", "5A04", [("BRGHTN", "23:00:00", "HOVEY36", "23:20:00", "5", "S3")]),
              train("5A05", "5A05", [("HOVE", "09:00:00", "BRGHTN", "09:10:00", "", "6")]),
              train("5A06", "5A06", [("BRGHTN", "10:10:00", "HOVE", "10:20:00", "6", "")]),
              train("5A16", "5A16", [("BRGHTN", "10:40:00", "HOVE", "10:50:00", "6", "")]),
              train("5A07", "5A07", [("BRGHTN", "23:30:00", "HOVEY36", "00:10:00", "7", "S5")])]
    diagrams = [diagram(1, [move("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01")]),
                diagram(2, [move("BRGHTN", "21:00:00", "HOVEY36", "21:30:00", "5A02"), stop("HOVEY36", "STABLD")]),
                diagram(3, [move("HOVE", "07:00:00", "BRGHTN", "07:30:00", "2B01"),
                            move("BRGHTN", "08:00:00", "VIC", "09:00:00", "2B02", ["3", "9"]),
                            move("VIC", "10:00:00", "BRGHTN", "11:00:00", "2B03"), stop("BRGHTN", "STABLD")]),
                diagram(4, [move("BRGHTN", "23:00:00", "HOVEY36", "23:20:00", "5A04"),
                            stop("HOVEY36", "STABLD", "CET")], MON, start="2027-05-16", end="2027-09-15"),
                diagram(4, [move("BRGHTN", "23:00:00", "HOVEY36", "23:20:00", "5A04"), stop("HOVEY36", "STABLD")],
                        TUE),
                diagram(5, [move("HOVE", "09:00:00", "BRGHTN", "09:10:00", "5A05"), stop("BRGHTN", "WASH"),
                            move("BRGHTN", "10:10:00", "HOVE", "10:20:00", "5A06"), stop("HOVE", "STABLD")]),
                diagram(6, [move("HOVE", "09:00:00", "BRGHTN", "09:10:00", "5A05"),
                            move("BRGHTN", "10:40:00", "HOVE", "10:50:00", "5A16"), stop("HOVE", "STABLD")]),
                diagram(7, [move("BRGHTN", "23:30:00", "HOVEY36", "00:10:00", "5A07")]),
                diagram(7, [move("BRGHTN", "23:30:00", "HOVEY36", "00:10:00", "5A07"), stop("HOVEY36", "STABLD")],
                        MON, plan="S")]
    # (a long name Attune ran together, as 'Three BridgesTilgate Sdgs': the macro gave it as it came until 5.0.44)
    return xml(trains, diagrams).replace("Hove Yard Sidings", "Hove YardSidings")


def note(loc, text):
    return f'<diagStatic loc="{loc}" time="00:00:00"><activity id=" "><text>{text}</text></activity></diagStatic>'


def nights_xml():
    """Nights at the berth, by Attune's next-day notes. BI1 berths on Bognor's siding 3, where the built-in chart
    does CET up to 12 cars (3 of its 377/4s), with no CET; BI2 (with CET) and BI3 (without) berth on siding 1, which
    is not a CET road there; BI4 has CET at Littlehampton's sidings on Mondays and not on other days, on siding 1,
    not a CET road there either; BI50 and BI53 berth at Hove Yard as one unit each and leave as BI51 and BI52
    coupled, with no ATTACH; BI60 berths there with BI61 or BI62, which run on different dates (a date split, so two
    units, not three) and leaves as BI63 alone, with no DETACH."""
    legs = [("5B01", "BOGNORR", "22:30:00", "BOGNSID", "22:40:00", "1", "S3"),
            ("5B11", "BOGNSID", "06:00:00", "BOGNORR", "06:10:00", "S3", "2"),
            ("5B02", "BOGNORR", "22:50:00", "BOGNSID", "23:00:00", "2", "S1"),
            ("5B21", "BOGNSID", "06:20:00", "BOGNORR", "06:30:00", "S1", "3"),
            ("5B03", "BOGNORR", "23:05:00", "BOGNSID", "23:15:00", "3", "S1"),
            ("5B31", "BOGNSID", "06:30:00", "BOGNORR", "06:40:00", "S1", "4"),
            ("5L01", "LTLHMPN", "21:00:00", "LTLHOSH", "21:10:00", "2", "S1"),
            ("5C50", "BRGHTN", "21:30:00", "HOVEY36", "21:40:00", "4", "S3"),
            ("5C53", "BRGHTN", "21:45:00", "HOVEY36", "21:55:00", "5", "S3"),
            ("5C51", "HOVEY36", "06:40:00", "BRGHTN", "06:50:00", "S3", "5"),
            ("5D60", "BRGHTN", "22:00:00", "HOVEY36", "22:10:00", "6", "S4"),
            ("5D63", "HOVEY36", "06:50:00", "BRGHTN", "07:00:00", "S4", "6")]
    trains = [train(hc, hc, [(o, dep, d, arr, dp, ap)]) for hc, o, dep, d, arr, dp, ap in legs]
    at = {hc: (o, dep, d, arr) for hc, o, dep, d, arr, _dp, _ap in legs}

    def mv(hc, units=()):
        return move(*at[hc], hc, units)
    three = ["60", "61", "62"]
    diagrams = [diagram(1, [mv("5B01"), stop("BOGNSID", "STABLD"), note("BOGNSID", "BI11 06:00")]),
                diagram(11, [mv("5B11"), stop("BOGNORR", "STABLD")]),
                diagram(2, [mv("5B02"), stop("BOGNSID", "STABLD", "CET"), note("BOGNSID", "BI21 06:20")]),
                diagram(21, [mv("5B21"), stop("BOGNORR", "STABLD")]),
                diagram(3, [mv("5B03"), stop("BOGNSID", "STABLD"), note("BOGNSID", "BI31 06:30")]),
                diagram(31, [mv("5B31"), stop("BOGNORR", "STABLD")]),
                diagram(4, [mv("5L01"), stop("LTLHOSH", "STABLD", "CET")], MON),
                diagram(4, [mv("5L01"), stop("LTLHOSH", "STABLD")], "NYNYYYYYN"),
                diagram(50, [mv("5C50"), stop("HOVEY36", "STABLD"), note("HOVEY36", "BI51 06:40")]),
                diagram(53, [mv("5C53"), stop("HOVEY36", "STABLD"), note("HOVEY36", "BI52 06:40")]),
                diagram(51, [mv("5C51", ["51", "52"]), stop("BRGHTN", "STABLD")]),
                diagram(52, [mv("5C51", ["51", "52"]), stop("BRGHTN", "STABLD")]),
                diagram(60, [mv("5D60", three), stop("HOVEY36", "STABLD"), note("HOVEY36", "BI63 06:50")]),
                diagram(61, [mv("5D60", three), stop("HOVEY36", "STABLD")], start="2027-01-01", end="2027-02-28"),
                diagram(62, [mv("5D60", three), stop("HOVEY36", "STABLD")], start="2027-03-01", end="2027-05-01"),
                diagram(63, [mv("5D63"), stop("BRGHTN", "STABLD")])]
    places = "".join(f'<location tiploc="{t}" longDesc="{n}"/>' for t, n in (
        ("BOGNORR", "Bognor Regis"), ("BOGNSID", "Bognor Regis Sidings"), ("LTLHMPN", "Littlehampton"),
        ("LTLHOSH", "Littlehampton Carriage Sidings")))
    return xml(trains, diagrams).replace("</locationList>", places + "</locationList>")


def partners_xml():
    """Attaches and detaches in the other units' diagrams, and maintenance moves (18 Dec 2026, the owner: no false
    errors). BI1 joins BI2, which has the ATTACH; BI10 and BI11 come in together, BI11 goes on with its DETACH where
    they came in, and BI10 leaves alone next day (BI12); BI20 and BI21 come in together and BI21's next diagram
    (BI23) has the DETACH; BI30 and BI31 berth apart and leave together (BI32, BI33), with ATTACH at the end of
    BI31; BI9001, a MAINT diagram, ends with no STABLD. Only BI40 (one unit in the day, then two, no ATTACH) is a
    fault."""
    legs = [("5A01", "BRGHTN", "05:00:00", "HOVE", "05:10:00", "4", "1"),
            ("5A03", "BRGHTN", "05:20:00", "HOVE", "05:30:00", "5", "1"),
            ("1A02", "HOVE", "06:00:00", "VIC", "07:30:00", "1", "8"),
            ("2E35", "HOVE", "21:00:00", "BRGHTN", "21:10:00", "1", "2"),
            ("5T95", "BRGHTN", "21:30:00", "LOVRSWS", "21:40:00", "2", ""),
            ("2K02", "BRGHTN", "06:00:00", "VIC", "07:00:00", "2", "9"),
            ("1C94", "HOVE", "22:00:00", "BRGHTN", "22:10:00", "2", "3"),
            ("1C91", "BRGHTN", "06:30:00", "VIC", "07:20:00", "3", "10"),
            ("1C89", "BRGHTN", "06:40:00", "VIC", "07:40:00", "3", "11"),
            ("5C50", "BRGHTN", "21:30:00", "HOVEY36", "21:40:00", "4", "S3"),
            ("5C53", "BRGHTN", "21:45:00", "HOVEY36", "21:55:00", "5", "S3"),
            ("5C51", "HOVEY36", "06:40:00", "BRGHTN", "06:50:00", "S3", "5"),
            ("5Y01", "HOVE", "10:00:00", "LOVRSWS", "10:20:00", "1", ""),
            ("5D01", "BRGHTN", "11:00:00", "HOVE", "11:10:00", "6", "2"),
            ("5D02", "HOVE", "11:30:00", "VIC", "12:30:00", "2", "12")]
    at = {hc: (o, dep, d, arr) for hc, o, dep, d, arr, _dp, _ap in legs}

    def mv(hc, *units):
        return move(*at[hc], hc, units)
    end = stop("VIC", "STABLD")
    diagrams = [diagram(1, [mv("5A01"), mv("1A02", "2", "1"), end]),
                diagram(2, [mv("5A03"), stop("HOVE", "ATTACH"), mv("1A02", "2", "1"), end]),
                diagram(10, [mv("2E35", "10", "11"), stop("BRGHTN", "STABLD"), note("BRGHTN", "BI12 06:00")]),
                diagram(11, [mv("2E35", "10", "11"), stop("BRGHTN", "DETACH"), mv("5T95"), stop("LOVRSWS", "STABLD")]),
                diagram(12, [mv("2K02"), end]),
                diagram(20, [mv("1C94", "20", "21"), stop("BRGHTN", "STABLD"), note("BRGHTN", "BI22 06:30")]),
                diagram(21, [mv("1C94", "20", "21"), stop("BRGHTN", "STABLD"), note("BRGHTN", "BI23 06:40")]),
                diagram(22, [mv("1C91"), end]),
                diagram(23, [stop("BRGHTN", "DETACH"), mv("1C89"), end]),
                diagram(30, [mv("5C50"), stop("HOVEY36", "STABLD"), note("HOVEY36", "BI32 06:40")]),
                diagram(31, [mv("5C53"), stop("HOVEY36", "ATTACH", "STABLD"), note("HOVEY36", "BI33 06:40")]),
                diagram(32, [mv("5C51", "32", "33"), stop("BRGHTN", "STABLD")]),
                diagram(33, [mv("5C51", "32", "33"), stop("BRGHTN", "STABLD")]),
                diagram(40, [mv("5D01"), mv("5D02", "40", "99"), end]),
                diagram(9001, [mv("5Y01")], fleet="MAINT")]
    return xml([train(hc, hc, [(o, dep, d, arr, dp, ap)]) for hc, o, dep, d, arr, dp, ap in legs], diagrams)


def parts_xml():
    """A date split on the chart: BI1 berths on Bognor's siding 3 with CET from May to September and without it in
    the shorter autumn part, and BI2 the other way round, so the chart (which shows the longer part) has only BI2's
    missing CET; BI3, whose chart berth is Hove's platform 2, comes back there in its day and couples with no
    ATTACH, which is not at its berth."""
    legs = [("5B01", "BOGNORR", "22:30:00", "BOGNSID", "22:40:00", "1", "S3"),
            ("5B02", "BOGNORR", "22:50:00", "BOGNSID", "23:00:00", "2", "S3"),
            ("2C01", "HOVE", "06:00:00", "BRGHTN", "06:10:00", "2", "4"),
            ("2C02", "BRGHTN", "07:00:00", "HOVE", "07:10:00", "4", "2"),
            ("2C03", "HOVE", "08:00:00", "BRGHTN", "08:10:00", "2", "4")]
    at = {hc: (o, dep, d, arr) for hc, o, dep, d, arr, _dp, _ap in legs}
    summer, autumn = dict(start="2027-05-16", end="2027-09-15"), dict(start="2027-09-16", end="2027-11-01")

    def berths(num, hc, has, **dates):
        return diagram(num, [move(*at[hc], hc), stop("BOGNSID", "STABLD", *(["CET"] if has else []))], **dates)
    diagrams = [berths(1, "5B01", True, **summer), berths(1, "5B01", False, **autumn),
                berths(2, "5B02", False, **summer), berths(2, "5B02", True, **autumn),
                diagram(3, [move(*at["2C01"], "2C01"), move(*at["2C02"], "2C02"),
                            move(*at["2C03"], "2C03", ["3", "9"]), stop("BRGHTN", "STABLD")])]
    places = "".join(f'<location tiploc="{t}" longDesc="{n}"/>' for t, n in (
        ("BOGNORR", "Bognor Regis"), ("BOGNSID", "Bognor Regis Sidings")))
    return xml([train(hc, hc, [(o, dep, d, arr, dp, ap)]) for hc, o, dep, d, arr, dp, ap in legs],
               diagrams).replace("</locationList>", places + "</locationList>")


def write_chart(path):
    """An LTP berthing chart with the berths the nights plan uses (named as the built-in berth list names them)."""
    wb = openpyxl.Workbook()
    wb.active.title = "Cover"
    for sheet, labels in (("Bognor", ["Sdg 1", "Sdg 3"]), ("Hove Yard", ["Siding 3", "Siding 4"]),
                          ("Littlehampton", ["3 Sdg"])):
        ws = wb.create_sheet(sheet)
        ws.append(["Siding", "Capacity", "FRI FINISH", "SAT START"])
        for label in labels:
            ws.append([label, 12])
    wb.save(path)


def write_cwn(path):
    """A CWN with Hove Yard's tab (5A01 and 5A07 arrive there) and Brighton's (2B02 leaves there)."""
    wb = openpyxl.Workbook()
    wb.active.title = "Cover"
    for tab, title, rows in (("HOVEY36", "Hove Yard (HOVEY36)", [("5A01", "22/30"), ("5A07", "00/10"), ("5Z99", "")]),
                             ("BRGHTN", "Brighton (BRGHTN)", [("2B02", "08/00"), ("2B03", "11/00")])):
        ws = wb.create_sheet(tab)
        ws["A1"] = title
        for c, h in enumerate(["ID", "DAYS", "TIME", "PL", "DESTINATION", "UNIT"], 1):
            ws.cell(2, c, h)
        for r, (hc, t) in enumerate(rows, 3):
            ws.cell(r, 1, hc)
            ws.cell(r, 3, t)
    wb.save(path)


@pytest.fixture
def files(tmp_path, monkeypatch):
    own_folders(monkeypatch, tmp_path)
    (tmp_path / "STP week.xml").write_text(plan_xml(), encoding="utf-8")
    (tmp_path / "nights.xml").write_text(nights_xml(), encoding="utf-8")
    (tmp_path / "partners.xml").write_text(partners_xml(), encoding="utf-8")
    write_cwn(str(tmp_path / "CWN.xlsx"))
    write_chart(str(tmp_path / "chart.xlsx"))
    return tmp_path


@pytest.fixture(scope="module")
def macro(tmp_path_factory):
    """The macro run on the week's plan with the CWN, the nights with the chart and an XML without unit diagrams,
    each in a LibreOffice of its own: one LibreOffice for all three crashed mid-call on a busy PC (5.0.1's
    pre-push run), failing every test here."""
    base = tmp_path_factory.mktemp("missing")
    with pytest.MonkeyPatch.context() as mp:
        own_folders(mp, base)
        (base / "STP week.xml").write_text(plan_xml(), encoding="utf-8")
        (base / "nights.xml").write_text(nights_xml(), encoding="utf-8")
        (base / "bare.xml").write_text(xml([], []), encoding="utf-8")
        write_cwn(str(base / "CWN.xlsx"))
        write_chart(str(base / "chart.xlsx"))
        cases = [(str(base / "STP week.xml"), str(base / "CWN.xlsx"), "", str(base / "week")),
                 (str(base / "nights.xml"), "", str(base / "chart.xlsx"), str(base / "nights")),
                 (str(base / "bare.xml"), "", "", str(base / "bare"))]
        said = [F.macro_runs([case], str(base / f"run{k}"))[0] for k, case in enumerate(cases)]
        yield SimpleNamespace(base=base, week=said[0], nights=said[1], bare=said[2])


def test_stage14_the_macro_finds_the_missing_activities_the_app_finds(files, macro):
    """Every kind the macro checks, the STP version chosen over the LTP one, a dated version's dates in the words:
    the same Activities rows and summary as the app's."""
    rows, summary = F.app_side(str(files / "STP week.xml"))
    kinds = sorted((r[1], r[5]) for r in rows)
    assert kinds == [("Attach", "BI3"), ("CET", "BI4"), ("Detach", "BI3"), ("Stabled", "BI1"), ("Stabled", "BI7"),
                     ("Wash", "BI6")]
    assert next(r for r in rows if r[5] == "BI7")[6] == "TWThFSSuO"           # (Monday's STP version has STABLD)
    assert "on Monday (16/05/27 to 15/09/27)" in next(r for r in rows if r[1] == "CET")[9]
    assert summary.startswith("6 activities could or should be in the diagrams")
    assert F.check(str(files / "STP week.xml"), "", said=macro.week) == []


def test_stage14_the_macro_marks_each_train_on_the_cwn_and_saves_new_files(macro):
    """The train each missing activity is on is marked on its location's tab (the CWN's own file unchanged), and
    the list and the marked copy are new files in the folder asked for."""
    done, _rows, marks, _notes, _fills = macro.week
    assert done.startswith("6 activities")
    got = {tuple(x.split("\t")[:3]) for x in marks.splitlines()}
    assert got == {("HOVEY36", "A3", "FF99CC"), ("HOVEY36", "A4", "FF99CC"), ("BRGHTN", "A3", "FFFF00")}
    note = next(x for x in marks.splitlines() if x.startswith("HOVEY36\tA3")).split("\t")[3]
    assert note == "Hove Yard Sidings 3-6, S3, MTWThFSSuO: BI1 (5A01): Stabled \u2013 It ends here with no STABLD."
    out = os.listdir(macro.base / "week")
    assert any(n.startswith("STP week (missing activities)") for n in out)
    assert any(n.startswith("CWN (missing activities)") for n in out)
    assert openpyxl.load_workbook(macro.base / "CWN.xlsx")["HOVEY36"]["A3"].fill.fill_type is None


def test_stage14_an_xml_without_unit_diagrams_is_refused_in_the_apps_words(macro):
    said = macro.bare[:1]
    assert said == ["'bare.xml' has no unit diagrams, which this task needs. Export the XML from Attune with its unit "
                    "diagrams."]


def test_stage14_the_macro_checks_the_nights_where_the_chart_says_cet_is_done(files, macro):
    """Overnight at the berth, by Attune's next-day notes: CET within the reach the chart gives a CET road (none on
    a road that is not one, even where the plan has CET there), across versions only on a CET road, ATTACH and
    DETACH by the formations it berths and leaves as, a date split's alternate units counted once; the same rows
    and summary as the app's, and the same lines on the berthing chart."""
    rows, summary = F.app_side(str(files / "nights.xml"))
    got = sorted((r[1], r[5], r[9]) for r in rows)
    assert got == [
        ("Attach", "BI50", "It berths as 1 and leaves as 2 units, with no ATTACH."),
        ("Attach", "BI53", "It berths as 1 and leaves as 2 units, with no ATTACH."),
        ("CET", "BI1", "CET is done on this road up to the 3rd unit from the end units leave by; this unit stands "
                       "the first unit, with no CET."),
        ("Detach", "BI60", "It berths as 2 and leaves as 1 units, with no DETACH.")]
    assert summary.startswith("4 activities could or should be in the diagrams")
    assert F.check(str(files / "nights.xml"), "", "", "chart", said=macro.nights) == []


def test_the_macro_counts_the_partners_attaches_and_leaves_out_maintenance_moves(files):
    """(5.0.36) On May 2027's XML the macro listed 26 maintenance diagrams with no STABLD that the app does not."""
    rows, _summary = F.app_side(str(files / "partners.xml"))
    assert [(r[1], r[5]) for r in rows] == [("Attach", "BI40")]
    assert F.check(str(files / "partners.xml"), str(files / "run")) == []


def test_the_macros_chart_shows_the_date_part_the_apps_chart_shows(files):
    """(26 Dec 2026) With a date split the macro's chart named a part the chart does not show, and marked a berth
    whose own version is right; and an attach in the middle of the day was marked where the diagram starts. The
    list still has every one."""
    path = files / "parts.xml"
    path.write_text(parts_xml(), encoding="utf-8")
    rows, _summary = F.app_side(str(path))
    assert sorted((r[1], r[5]) for r in rows) == [("Attach", "BI3"), ("CET", "BI1"), ("CET", "BI2")]
    lines = F.app_chart_lines(str(path))
    assert len(lines) == 1 and "BI2" in lines[0]
    said = F.macro_side(str(path), "", str(files / "run"), str(files / "chart.xlsx"))
    assert F.check(str(path), "", "", "chart", said=said) == []
    assert [x.split("\t")[:3] for x in said[4].splitlines()] == [["Bognor", "Sdg 3", "9BC2E6"]]


def test_stage14_the_macro_marks_the_berths_on_a_new_copy_of_the_chart(files, macro):
    """Each berth the app's chart marks for a missing activity, its label filled in the kind's colour with a note of
    the Notes' lines (the chart's own file unchanged)."""
    done, _rows, _marks, notes, fills = macro.nights
    assert sorted(notes.split("\n")) == sorted(F.app_chart_lines(str(files / "nights.xml")))
    got = {tuple(x.split("\t")[:3]) for x in fills.splitlines()}
    assert got == {("Bognor", "Sdg 3", "9BC2E6"), ("Hove Yard", "Siding 3", "FFFF00"),
                   ("Hove Yard", "Siding 4", "FFC000")}
    note = next(x for x in fills.splitlines() if x.startswith("Hove Yard\tSiding 3")).split("\t")[3]
    assert note.count(" / ") == 1 and "BI50 (5C50 to 5C51): Attach \u2013 It berths as 1" in note
    assert any(n.startswith("chart (missing activities)") for n in os.listdir(macro.base / "nights"))
    assert done.splitlines()[-1].endswith(".xlsx") and "chart (missing activities)" in done
    assert openpyxl.load_workbook(macro.base / "chart.xlsx")["Bognor"]["A3"].fill.fill_type is None


def test_stage14_the_app_finds_cet_on_other_roads_without_the_charts_facilities(files):
    """What the facilities change: without them (no chart's notes), the app would flag BI3's CET on Bognor's siding
    1 and BI4's at Littlehampton; with them it does not, and the macro (above) agrees with it."""
    from rstools.berthing import activities as A
    from rstools.berthing import nextday
    from rstools.berthing.xmlread import platform, read_xml
    x = read_xml(str(files / "nights.xml"))
    best, trains = nextday.chosen([x])
    road = A.road_finder(trains)
    worked = nextday.work_out(best, trains, platform, mode="attune", places=nextday.Places({}, []), ends={})
    bare = A.check(best, worked.links, road) + A.across_versions(list(x.diagrams), road)
    assert {(m.kind, m.key) for m in bare if m.kind == A.CET} == {(A.CET, "BI3"), (A.CET, "BI4")}
