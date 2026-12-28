"""Berthing charts from synthetic Attune XML and a synthetic chart (no real plan data needed)."""
import os
import sys

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.berthing import engine
from rstools.berthing.compare import canonical
from rstools.berthing.stays import build
from rstools.berthing.xmlread import BerthingError, read_xml

ALL = "NNYYYYYYY"            # Attune daysRun: 2nd character Sunday, then Monday..Saturday
WEEKDAYS = "NNYYYYYNN"


def train(tid, key, legs, days=ALL, plan="L"):
    body = "".join(f'<leg origin="{o}" dep="{d}" dest="{t}" arr="{a}" depPlat="{dp}" arrPlat="{ap}"/>'
                   for o, d, t, a, dp, ap in legs)
    return f'<train id="{tid}" trainKey="{key}" daysRun="{days}" planType="{plan}">{body}</train>'


def diagram(num, fleet, moves, note, days=ALL, plan="L", depot="BI", act=" "):
    """moves: (origin, dep, dest, arr, headcode, trainKey, [coupled diagram numbers front first]); act: the end's
    activity code (blank: none)"""
    body = ""
    for i, (o, d, t, a, hc, key, coupled) in enumerate(moves, 1):
        cp = "".join(f'<coupled position="{p}"><diagram id="{n}"/><depot id="{depot}"/></coupled>'
                     for p, n in enumerate(coupled, 1))
        body += (f'<diagMovement legno="{i}"><journey origin="{o}" dep="{d}" dest="{t}" arr="{a}">'
                 f'<activity trainid="{hc}" trainKey="{key}"></activity>{cp}</journey></diagMovement>')
    loc = moves[-1][2] if moves else "BRGHTN"
    body += f'<diagStatic legno="99" loc="{loc}" time="00:00:00"><activity id="{act}"><text>{note}</text></activity>' \
            '</diagStatic>'
    return (f'<unitDiagram id="{num}" type="{plan}" daysrun="{days}"><depot id="{depot}"/><res id="{fleet}"/>'
            f'<details>{body}</details></unitDiagram>')


def xml(trains, diagrams, start="2026-12-13", end="2027-05-15"):
    return (f'<diagramExchange plantype="L" startdate="{start}" enddate="{end}" '
            'xmlns="http://www.tracsis.com/TTVP_Interface">'
            f'<trainList>{"".join(trains)}</trainList><locationList>'
            '<location tiploc="BRGHTN" longDesc="Brighton"/>'
            '<location tiploc="HOVEY36" longDesc="Hove Yard Sidings 3-6"/>'
            f'</locationList><diagramList><unitDiagramList>{"".join(diagrams)}</unitDiagramList></diagramList>'
            '</diagramExchange>')


def base_plan(arrive="02:02:00", plan="L"):
    """BI1 (387/3) berths at Brighton P1 every night, leaving 05:00; BI2 (387/2) + BI3 (377/4) coupled into
    Hove Yard S3; BI4 (377/4) berths at Brighton P7 and leaves as the rear portion of BI5, which moves in."""
    trains = [train("5H73BV", "1", [("HOVE", "01:50:00", "BRGHTN", arrive, "", "1")], plan=plan),
              train("2S02BS", "2", [("BRGHTN", "05:00:00", "HOVE", "05:05:00", "1", "")]),
              train("5S39BR", "3", [("BRGHTN", "23:30:00", "HOVEY36", "23:35:00", "4", "S3")]),
              train("5S40BR", "4", [("HOVEY36", "05:23:00", "BRGHTN", "05:30:00", "S3", "4")]),
              train("1U73BS", "5", [("VIC", "23:00:00", "BRGHTN", "00:30:00", "", "7")]),
              train("5U01BS", "6", [("LOVRSWS", "05:00:00", "BRGHTN", "05:10:00", "", "7")]),
              train("1U04BS", "7", [("BRGHTN", "05:22:00", "VIC", "06:30:00", "7", "")]),
              train("5X99BS", "8", [("HOVE", "02:00:00", "BRGHTN", "02:20:00", "", "2")])]
    diagrams = [diagram(1, "387/3", [("HOVE", "01:50:00", "BRGHTN", arrive, "5H73BV", "1", [])], "BI10 05:00",
                        plan=plan),
                diagram(10, "387/3", [("BRGHTN", "05:00:00", "HOVE", "05:05:00", "2S02BS", "2", [])], "Stabld"),
                diagram(2, "387/2", [("BRGHTN", "23:30:00", "HOVEY36", "23:35:00", "5S39BR", "3", [2, 3])],
                        "BI20 05+23 (F)"),
                diagram(20, "387/2", [("HOVEY36", "05:23:00", "BRGHTN", "05:30:00", "5S40BR", "4", [20, 30])],
                        "Stabld"),
                diagram(3, "377/4", [("BRGHTN", "23:30:00", "HOVEY36", "23:35:00", "5S39BR", "3", [2, 3])],
                        "BI30 05+23 (R)"),
                diagram(30, "377/4", [("HOVEY36", "05:23:00", "BRGHTN", "05:30:00", "5S40BR", "4", [20, 30])],
                        "Stabld"),
                diagram(4, "377/4", [("VIC", "23:00:00", "BRGHTN", "00:30:00", "1U73BS", "5", [])], "BI40 05:22 (R)"),
                diagram(40, "377/4", [("BRGHTN", "05:22:00", "VIC", "06:30:00", "1U04BS", "7", [5, 40])], "Stabld"),
                diagram(5, "377/4", [("LOVRSWS", "05:00:00", "BRGHTN", "05:10:00", "5U01BS", "6", []),
                                     ("BRGHTN", "05:22:00", "VIC", "06:30:00", "1U04BS", "7", [5, 40])], "Stabld"),
                diagram(6, "377/4", [("HOVE", "02:00:00", "BRGHTN", "02:20:00", "5X99BS", "8", [])], "Stabld")]
    return trains, diagrams


def tlgn_xml(start="2026-12-13"):
    """The base plan plus TLGN units: a 700/0 berths at Bedford platform 3 every night (out at 05:00) and a 700/1
    at Bedford Cauldwell depot (left off a TLGN chart, as depots are)."""
    trains, diagrams = base_plan()
    trains += [train("5B01TL", "20", [("STPX", "23:00:00", "BEDFDM", "23:59:00", "", "3")]),
               train("2B02TL", "21", [("BEDFDM", "05:00:00", "STPX", "06:00:00", "3", "")]),
               train("5C01TL", "22", [("STPX", "23:00:00", "BDFDCWD", "23:59:00", "", "")]),
               train("5C02TL", "23", [("BDFDCWD", "06:00:00", "STPX", "07:00:00", "", "")])]
    diagrams += [diagram(50, "700/0", [("STPX", "23:00:00", "BEDFDM", "23:59:00", "5B01TL", "20", [])], "BF51 05:00",
                         depot="BF"),
                 diagram(51, "700/0", [("BEDFDM", "05:00:00", "STPX", "06:00:00", "2B02TL", "21", [])], "BF50 23+00",
                         depot="BF"),
                 diagram(52, "700/1", [("STPX", "23:00:00", "BDFDCWD", "23:59:00", "5C01TL", "22", [])], "BF53 06+00",
                         depot="BF"),
                 diagram(53, "700/1", [("BDFDCWD", "06:00:00", "STPX", "07:00:00", "5C02TL", "23", [])], "BF52 23+00",
                         depot="BF")]
    return xml(trains, diagrams, start).replace(
        "</locationList>", '<location tiploc="BEDFDM" longDesc="Bedford"/>'
                           '<location tiploc="BDFDCWD" longDesc="Bedford Cauldwell T&amp;RSMD"/></locationList>')


def make_chart(path, extra_sheet=None, rdh_name="Hove Yard"):
    """A chart laid out like SNGX's, with the old counting rows and formulas, notes and a spelling slip."""
    wb = openpyxl.Workbook()
    cover = wb.active
    cover.title = "Cover"
    for r, text in enumerate(["Southern/Gatwick Express", "Berthing Chart", "Proof 1", "13/12/26 - 15/05/27",
                              "Updates Highlighted in Yellow", "Issued 20/07/2026"], 1):
        cover.cell(r, 1, text)
        cover.merge_cells(start_row=r, start_column=1, end_row=r, end_column=15)
    cover.cell(9, 2, "377/3")
    cover.cell(9, 3, "1s a 3 car unit")
    heads = ["Siding", "Capacity", "FRI FINISH", "SAT START", "SAT FINISH", "SUN START", "SUN FINISH", "MON START",
             "MON FINISH", "TUE START", "TUE FINISH", "WED START", "WED FINISH", "THUR START", "THUR FINISH",
             "FRI START", "FRI FINISH", "SAT START"]
    ws = wb.create_sheet("Brighton")
    ws.append(heads)
    ws["A2"], ws["B2"], ws["A3"] = "Plat 1", 12, "NO ATTATCH"
    ws["C2"] = "4 387 0000"                                  # old units: replaced by the XML's
    ws["A5"] = "Start1"
    ws["A6"] = "*4 387*"
    ws["C6"] = "=COUNTIF(C$1:C$5,$A6)"
    ws["A7"] = "Finish1"
    ws["A8"], ws["B8"] = "Plat 7", 12
    ws["D10"] = "OUT OF USE UNTIL FUTHER NOTICE"
    hv = wb.create_sheet(rdh_name)
    hv.append(heads)
    hv["A2"], hv["B2"] = "Siding 3", 12
    hv["C2"] = "(4 377) 23+00"
    hv["C2"].fill = openpyxl.styles.PatternFill("solid", fgColor="FFFFFF00")
    if extra_sheet:
        ex = wb.create_sheet(extra_sheet)
        ex.append(heads)
        ex["A2"] = "Plat 1"
    wb.save(path)


def row_of(ws, label, col=1):
    """The row whose column `col` holds `label` (rows move when a sheet's locations have their banner rows)."""
    return next(r for r in range(1, ws.max_row + 1) if ws.cell(r, col).value == label)


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    trains, diagrams = base_plan()
    (tmp_path / "plan.xml").write_text(xml(trains, diagrams))
    make_chart(str(tmp_path / "chart.xlsx"))
    return tmp_path


def test_stays_follow_next_day_workings(data):
    b = build([read_xml(str(data / "plan.xml"))])
    s = {(x.unit, x.first_night): x for x in b.stays}
    p1 = s[("BI1", 0)]                                       # Monday night at Brighton P1
    assert (p1.loc, p1.plat, p1.arrive.ecs, p1.depart.time // 60, p1.depart.ecs) == ("BRGHTN", "1", True, 300, False)
    front, rear = s[("BI2", 0)], s[("BI3", 0)]
    assert front.arrive.coupled == rear.arrive.coupled == ["BI2", "BI3"] and front.plat == "S3"
    assert s[("BI4", 0)].depart.rp and not front.depart.rp   # BI5 moves in and BI4 leaves as its rear portion
    assert front.depart.coupled == ["BI20", "BI30"]


def test_berth_days_and_stp(tmp_path):
    """A note skipping days gives 'Berth' days; an STP diagram replaces the LTP one and is marked."""
    trains, diagrams = base_plan()
    diagrams[0] = diagram(1, "387/3", [("HOVE", "01:50:00", "BRGHTN", "02:02:00", "5H73BV", "1", [])], "BI10 05:00WO",
                          days="NNYNNNNNN")                 # Monday's unit next works on Wednesday
    (tmp_path / "ltp.xml").write_text(xml(trains, diagrams))
    stp_trains = [train("5H73BV", "1", [("HOVE", "01:50:00", "BRGHTN", "03:15:00", "", "1")], plan="S")]
    stp_diagrams = [diagram(1, "387/3", [("HOVE", "01:50:00", "BRGHTN", "03:15:00", "5H73BV", "1", [])],
                            "BI10 05:00", days="NNNNNYNNN", plan="S")]                      # Thursday, STP
    (tmp_path / "stp.xml").write_text(xml(stp_trains, stp_diagrams))
    b = build([read_xml(str(tmp_path / "ltp.xml"), 0), read_xml(str(tmp_path / "stp.xml"), 1)], mark_stp=True)
    mon = next(x for x in b.stays if x.unit == "BI1" and x.first_night == 0)
    assert mon.nights == 2 and mon.depart.day == 2           # Monday night, berthed Tuesday, away Wednesday
    thu = next(x for x in b.stays if x.unit == "BI1" and x.first_night == 3)
    assert thu.arrive.time // 60 == 3 * 60 + 15 and thu.arrive.stp


def test_generate_chart(data):
    r = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data), "", "Proof 2")
    wb = openpyxl.load_workbook(r.chart)
    ws = wb["Brighton"]
    assert [c.value for c in ws[1]][:3] == ["Siding", "Capacity", "FRI FINISH"]
    p1 = row_of(ws, "Plat 1")
    assert ws.cell(p1, 2).value in (12, "12")
    assert ws.cell(p1, 9).value == "4 387 02+02" and ws.cell(p1, 10).value == "4 387 0500"    # Mon finish / Tue start
    assert ws.cell(p1, 9).font.color.rgb == "FF00B050"                                    # 387/3: green
    assert ws.cell(p1 + 1, 1).value == "NO ATTACH"                                        # spelling slip fixed
    assert not any(isinstance(c.value, str) and (c.value.startswith("=") or "COUNTIF" in c.value or
                                                 c.value in ("Start1", "Finish1", "*4 387*"))
                   for row in ws.iter_rows() for c in row)                                 # old counts gone
    texts = [c.value for row in ws.iter_rows() for c in row if c.value]
    assert "OUT OF USE UNTIL FURTHER NOTICE" in texts                                     # notes kept
    assert any(isinstance(t, str) and t.endswith("RP05:22".replace(":", "")) for t in texts)  # BI4 'RP0522'
    assert "4 387 0000" not in texts                                                       # old units replaced
    hv = wb["Hove Yard"]
    col = [hv.cell(r, 9).value for r in range(2, 4)]                                       # Monday finish
    assert col == ["(4 387) 23+35", "(4 377)"] and hv["I2"].font.color.rgb == "FFFF0000"   # coupled, 387/2 red
    assert hv["C2"].fill.fill_type is None                                                 # a new chart starts clean
    assert any("Other – BRGHTN platform/road 2" in str(c.value) for c in ws["A"])          # P2 not on the sheet
    assert wb["Cover"]["A3"].value == "Proof 2" and wb["Cover"]["C9"].value == "is a 3 car unit"


def test_stp_chart_marks_stp_trains(data):
    stp_trains = [train("5H73BV", "1", [("HOVE", "01:50:00", "BRGHTN", "03:15:00", "", "1")], plan="S")]
    stp_diagrams = [diagram(1, "387/3", [("HOVE", "01:50:00", "BRGHTN", "03:15:00", "5H73BV", "1", [])],
                            "BI10 05:00", days="NNNNNYNNN", plan="S")]
    (data / "stp.xml").write_text(xml(stp_trains, stp_diagrams))
    r = engine.generate([str(data / "plan.xml"), str(data / "stp.xml")], str(data / "chart.xlsx"), str(data))
    ws = openpyxl.load_workbook(r.chart)["Brighton"]
    p1 = row_of(ws, "Plat 1")
    thu = ws.cell(p1, 15)                                                                 # Thursday finish
    assert thu.value == "4 387 03+15" and thu.font.b and thu.fill.fgColor.rgb == "FFE4DFEC"
    assert not ws.cell(p1, 13).font.b                                                      # Wednesday: LTP
    assert "STP" in r.chart


def test_add_round_highlights_only_changes(data):
    first = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data))
    trains, diagrams = base_plan(arrive="02:10:00")
    (data / "plan2.xml").write_text(xml(trains, diagrams))
    # an earlier round's colour on a cell that does not change this time is kept
    wb = openpyxl.load_workbook(first.chart)
    sheet = wb["Brighton"]
    sheet.cell(row_of(sheet, "Plat 1"), 10).fill = openpyxl.styles.PatternFill("solid", fgColor="FF00B0F0")
    wb.save(first.chart)
    r = engine.add_round(first.chart, [str(data / "plan.xml")], [str(data / "plan2.xml")], "92D050", str(data),
                         "", "Proof 3")
    ws = openpyxl.load_workbook(r.chart)["Brighton"]
    p1, p7 = row_of(ws, "Plat 1"), row_of(ws, "Plat 7")
    assert ws.cell(p1, 9).value == "4 387 02+10"
    assert ws.cell(p1, 9).fill.fgColor.rgb == "FF92D050"                                    # changed: new colour
    assert ws.cell(p1, 10).fill.fgColor.rgb == "FF00B0F0"                                   # earlier round kept
    assert ws.cell(p7, 3).fill.fill_type is None                                           # unchanged: no fill
    rep = openpyxl.load_workbook(r.report)["Changes"]
    rows = [[c.value for c in row] for row in rep.iter_rows(min_row=2) if row[0].value]
    assert rows and all(row[:2] == ["Brighton", "Plat 1"] and row[5] == "4 387 02+10" for row in rows)
    assert openpyxl.load_workbook(r.chart)["Cover"]["A5"].value == "Updates Highlighted in light green"


def test_compare_charts(data):
    make_chart(str(data / "old.xlsx"), extra_sheet="Barnham", rdh_name="Hove Yard Sdgs")
    wb = openpyxl.load_workbook(data / "old.xlsx")
    wb["Brighton"]["C2"] = "4 387  00 00"                    # the same unit and time with spacing slips
    wb["Brighton"]["D2"] = "4 387 0500"
    wb.save(data / "old.xlsx")
    make_chart(str(data / "new.xlsx"), rdh_name="Hove Yard Sdg")
    wb = openpyxl.load_workbook(data / "new.xlsx")
    wb["Brighton"]["D2"] = "4 387 0510"
    wb.save(data / "new.xlsx")
    r = engine.compare_charts(str(data / "old.xlsx"), str(data / "new.xlsx"), "FFC000", str(data))
    rows = [[c.value for c in row] for row in openpyxl.load_workbook(r.report)["Changes"].iter_rows(min_row=2)
            if row[0].value]
    assert ["Brighton", "Plat 1", "SAT START", "Changed", "4 387 0500", "4 387 0510"] in rows
    assert ["Barnham", "(whole sheet)", None, "Removed", "Sheet not in the newer chart", None] in rows
    assert len(rows) == 2                                    # spacing and the renamed sheet are not changes
    ws = openpyxl.load_workbook(r.chart)["Brighton"]
    p1 = row_of(ws, "Plat 1")
    assert ws.cell(p1, 4).fill.fgColor.rgb == "FFFFC000" and ws.cell(p1, 3).fill.fill_type is None


def test_canonical_text():
    assert canonical("(4 387) 00 45") == canonical("(4 387) 0045")
    assert canonical("L(4 387) Berth") == canonical("(4 387) berth")
    assert canonical("12700 0228TLK") == canonical("12 700 0228 TLK")
    assert canonical("4 377 RP 0600") == canonical("4 377 RP0600")
    assert canonical("4 387 0500") != canonical("4 387 0510")


def test_bad_inputs_give_plain_messages(data):
    (data / "bad.xml").write_text("<oops>")
    (data / "other.xml").write_text("<root/>")
    (data / "nodiag.xml").write_text(xml([], []))
    _trains, diagrams = base_plan()
    (data / "notrains.xml").write_text(xml([], diagrams))
    for name, says in (("bad.xml", "could not be read"), ("other.xml", "not an Attune"),
                       ("nodiag.xml", "no unit diag"), ("notrains.xml", "has no trains")):
        with pytest.raises(BerthingError, match=says):
            read_xml(str(data / name))
    wb = openpyxl.Workbook()
    wb.active["A1"] = "not a chart"
    wb.save(data / "plain.xlsx")
    with pytest.raises(BerthingError, match="No berthing chart sheets"):
        engine.generate([str(data / "plan.xml")], str(data / "plain.xlsx"), str(data))
    with pytest.raises(BerthingError, match="could not be found"):
        engine.generate([str(data / "missing.xml")], str(data / "chart.xlsx"), str(data))
    with pytest.raises(BerthingError, match="same file"):
        engine.compare_charts(str(data / "chart.xlsx"), str(data / "chart.xlsx"), "FFFF00", str(data))


def _fill(cell):
    return cell.fill.fgColor.rgb[-6:] if cell.fill is not None and cell.fill.fill_type == "solid" else ""


def test_maint_units_are_left_off_the_chart(tmp_path, monkeypatch):
    """MAINT moves are not berthed, and a location that only has MAINT units does not get an 'Other' block."""
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    trains, diagrams = base_plan()
    trains.append(train("5M01XX", "20", [("HOVE", "01:00:00", "BRGHTN", "01:10:00", "", "9")]))
    diagrams.append(diagram(50, "MAINT", [("HOVE", "01:00:00", "BRGHTN", "01:10:00", "5M01XX", "20", [])],
                            "MAINT 04+45"))
    (tmp_path / "plan.xml").write_text(xml(trains, diagrams))
    make_chart(str(tmp_path / "chart.xlsx"))
    assert any(s.fleet.upper() == "MAINT" for s in build([read_xml(str(tmp_path / "plan.xml"))]).stays)
    res = engine.generate([str(tmp_path / "plan.xml")], str(tmp_path / "chart.xlsx"), str(tmp_path), "maint", "P")
    ws = openpyxl.load_workbook(res.chart)["Brighton"]
    text = [str(c.value) for row in ws.iter_rows() for c in row if c.value]
    assert not any(t.startswith("Other – BRGHTN platform/road 9") for t in text)    # only MAINT berths there
    assert not any("MAINT" in t.upper() for t in text)


def test_original_style_formatting_sections_and_counts(data):
    """Siding names and capacities on light blue, notes in red bold, every berth's box the same height, a coloured
    line between siding locations (from the old Start/Finish counting rows) and, as an option, unit counts per
    location with the cars red where they are over its capacity."""
    from rstools.berthing.layout import read_chart
    from rstools.berthing.mapping import load
    from rstools.berthing.writer import NOTE_COLOUR, OVER_FILL, SIDING_FILL, SECTION_LINE
    lay = read_chart(str(data / "chart.xlsx"), load())
    bri = next(s for s in lay.sheets if s.name == "Brighton")
    assert [(b.label, b.section) for b in bri.blocks] == [("Plat 1", 0), ("Plat 7", 1)]   # split by the old counts
    wb = openpyxl.load_workbook(str(data / "chart.xlsx"))
    wb["Brighton"]["B8"] = 2                                 # Plat 7 holds 2 cars: BI4's 4 cars are too many
    wb.save(str(data / "chart2.xlsx"))
    plain = engine.generate([str(data / "plan.xml")], str(data / "chart2.xlsx"), str(data), "plain", "Proof 2")
    counted = engine.generate([str(data / "plan.xml")], str(data / "chart2.xlsx"), str(data), "counts", "Proof 2",
                              counts=True)
    ws = openpyxl.load_workbook(plain.chart)["Brighton"]
    labels = {ws.cell(r, 1).value: r for r in range(1, ws.max_row + 1) if ws.cell(r, 1).value}
    p1, p7 = labels["Plat 1"], labels["Plat 7"]
    assert _fill(ws.cell(p1, 1)) == _fill(ws.cell(p1, 2)) == SIDING_FILL and ws.cell(p1, 1).font.b
    note = ws.cell(labels["NO ATTACH"], 1)
    assert note.font.b and note.font.color.rgb[-6:] == NOTE_COLOUR and _fill(note) == SIDING_FILL
    assert ws.cell(p7 - 2, 1).border.bottom.color.rgb[-6:] == SECTION_LINE      # line under the first location
    assert ws.cell(p7 - 1, 1).value == "Location \u2013 Platform 7"
    assert ws.cell(p1 - 1, 1).value == "Location \u2013 Platform 1"
    assert _fill(ws.cell(p7 - 1, 1)) == SECTION_LINE and ws.cell(p7 - 1, 1).font.b      # a banner above each location
    other = labels[next(k for k in labels if str(k).startswith("Other –"))]
    in_box = [r for r in range(p7, other) if ws.cell(r, 3).value == "OUT OF USE UNTIL FURTHER NOTICE"]
    assert in_box and any(str(rng).startswith(f"C{in_box[0]}:R") for rng in ws.merged_cells.ranges)
    assert ws.cell(in_box[0], 3).font.b and ws.cell(in_box[0], 3).font.color.rgb[-6:] == NOTE_COLOUR
    assert not any(ws.cell(r, 1).value == "OUT OF USE UNTIL FURTHER NOTICE" for r in range(1, ws.max_row + 1))
    assert not any(str(v).startswith("Location") and "Other" in str(v) for v in labels)    # 'Other' is its own name
    assert p7 - 1 - p1 == other - p7                          # every box the same height (a banner lies between)
    assert len({ws.column_dimensions[c].width for c in "CDEFGHIJKLMNOPQR"}) == 1
    assert not any(str(v).startswith("Unit counts") for v in labels)            # counts only when asked for
    ws = openpyxl.load_workbook(counted.chart)["Brighton"]
    rows = {ws.cell(r, 1).value: r for r in range(1, ws.max_row + 1) if ws.cell(r, 1).value}
    heads = [k for k in rows if str(k).startswith("Unit counts")]
    assert heads == ["Unit counts – Platform 1", "Unit counts – Platform 7",
                     "Unit counts – Other – BRGHTN platform/road 2"] \
        or heads[:2] ==["Unit counts – Platform 1", "Unit counts – Platform 7"]
    cars7 = [r for r in range(rows["Unit counts – Platform 7"], ws.max_row + 1) if ws.cell(r, 1).value == "Cars"][0]
    assert ws.cell(cars7, 2).value == "of 2"
    mon_finish = 9                                            # column I
    assert ws.cell(cars7, mon_finish).value == 4 and _fill(ws.cell(cars7, mon_finish)) == OVER_FILL
    unit_row = [r for r in range(rows["Unit counts – Platform 7"], cars7) if ws.cell(r, 1).value == "4 377"][0]
    assert ws.cell(unit_row, mon_finish).value == 1
    for path in (plain.chart, counted.chart):                # charts made by the app read back the same
        again = next(s for s in read_chart(path, load()).sheets if s.name == "Brighton")
        assert [(b.label, b.section) for b in again.blocks][:2] == [("Plat 1", 0), ("Plat 7", 1)]
        assert not any(b.label in ("4 377", "Cars") or b.label.startswith(("Unit counts", "Location"))
                       for b in again.blocks)
    round_ = engine.add_round(counted.chart, [str(data / "plan.xml")], [str(data / "plan.xml")], "92D050",
                              str(data), "round", counts=True)
    assert round_.summary.startswith("No changes")


def test_built_in_default_layout(data, monkeypatch):
    """With no chart chosen, the chart is made in the app's built-in layout (no trains stored in it); the layout
    file can be remade from a chart and reads back the same."""
    import gzip
    import json
    from rstools.berthing import layout as L
    info = L.default_info()
    assert info and info["sheets"] >= 20 and info["source"].lower().endswith(".xlsx")
    data_ = json.load(gzip.open(L.DEFAULT_FILE, "rt", encoding="utf-8"))
    blocks = [b for sh in data_["sheets"] for b in sh.get("blocks", [])]
    assert blocks and not any("units" in b or "cells" in b for b in blocks)              # no trains stored
    r = engine.generate([str(data / "plan.xml")], "", str(data), "default", "Proof 3")
    wb = openpyxl.load_workbook(r.chart)
    assert "Brighton" in wb.sheetnames and "Three Bridges" in wb.sheetnames
    assert any("built-in layout" in str(c.value) for c in wb["Notes"]["A"])
    tb = next(s for s in L.load_default().sheets if s.name == "Three Bridges")
    assert [b.label for b in tb.blocks][-5:] == [f"Tilgate No {n}" for n in range(1, 6)]
    out = data / "layout.json.gz"
    made = L.save_default(str(data / "chart.xlsx"), str(out))
    assert made["sheets"] == 2
    monkeypatch.setattr(L, "DEFAULT_FILE", str(out))
    L._default_cache.clear()
    try:
        again = L.load_default()
        first = L.read_chart(str(data / "chart.xlsx"), None)
        assert [s.name for s in again.sheets] == [s.name for s in first.sheets]
        assert [[(b.label, b.capacity, b.section) for b in s.blocks] for s in again.sheets] == \
            [[(b.label, b.capacity, b.section) for b in s.blocks] for s in first.sheets]
        assert all(not b.units for s in again.sheets for b in s.blocks)
    finally:
        L._default_cache.clear()


# --------------------------------------------------------------------------- departures on Friday night, label widths
def _stay(first_night, nights, depart=True):
    """A stay that arrives at 23+30 on `first_night` and leaves at 0500 `nights` nights later."""
    from rstools.berthing.stays import End, Stay
    arrive = End(first_night, 23 * 3600 + 30 * 60, "5A01XX", "1", True, False, (0, "1"), [])
    leave = End((first_night + nights) % 7, 5 * 3600, "2B02XX", "1", False, False, (0, "2"), []) if depart else None
    return Stay("BI1", "387/3", "BRGHTN", "1", first_night, nights, arrive, leave)


def _written(first_night, nights, depart=True):
    """The 16 cells of the stay's row as the chart writer fills them (index = column, 0 = FRI FINISH)."""
    from rstools.berthing.chart import Placed, Units, _write_stay
    from rstools.berthing.layout import Block
    blk = Block("Plat 1")
    p = Placed(_stay(first_night, nights, depart), 0, 0)
    _write_stay(blk, p, Units(), [p])
    return blk.units[0]


def _where(row, text):
    return [i for i, cell in enumerate(row) if cell is not None and text in cell.text]


def test_a_stay_ending_on_friday_night_leaves_once_not_in_both_friday_pairs():
    """Friday night is shown twice (columns 0-1 and 14-15). A stay that began before Saturday and leaves after
    Friday night shows its departure only at the end of the week, not also in the week-opening SAT START."""
    thursday = _written(3, 2)                              # Thursday night, then Friday night: leaves Saturday
    assert _where(thursday, "0500") == [15] and thursday[1] is None
    assert _where(thursday, "23+30") == [12]               # arrival intact (Thursday FINISH)
    assert thursday[13].text.endswith("Berth") and thursday[14].text.endswith("Berth")
    saturday = _written(5, 7)                              # a whole week: Saturday night to Friday night
    assert _where(saturday, "0500") == [15] and saturday[1] is None
    tuesday_start = _written(1, 4)                         # Tuesday to Friday night
    assert _where(tuesday_start, "0500") == [15]


def test_departures_elsewhere_are_unchanged():
    """Only the doubled Friday departure moved: a stay that starts on Friday still shows in both Friday pairs, and
    stays that end on any other night write one departure as before."""
    friday = _written(4, 1)
    assert _where(friday, "23+30") == [0, 14] and _where(friday, "0500") == [1, 15]
    weekend = _written(4, 3)                               # Friday, Saturday, Sunday night
    assert _where(weekend, "23+30") == [0, 14] and _where(weekend, "0500") == [5]
    assert _where(_written(1, 2), "0500") == [11]          # Tuesday night, then Wednesday night
    one = _written(3, 1)                                   # a single Thursday night
    assert _where(one, "23+30") == [12] and _where(one, "0500") == [13]
    assert _where(one, "Berth") == [] and one[0] is None and one[14] is None
    unknown = _written(3, 2, depart=False)                 # the XML does not say what it works next
    assert _where(unknown, "0500") == [] and unknown[1] is None and unknown[15] is None


def _old_width(labels, capacity=()):
    """Column A's width as it was calculated before the 'Other – ' / counts labels were handled."""
    a = max([len(x) for x in labels] + [0])
    b = max([len(x) for x in capacity] + [0])
    return max(14.0, min(a * 1.15 + 3, 30.0)), max(10.0, min(b * 1.15 + 3, 18.0))


def _layout(blocks, sections=()):
    from rstools.berthing.layout import GridSheet, Layout
    return Layout("", sheets=[GridSheet("Sheet", blocks=list(blocks), sections=list(sections))])


def test_siding_widths_are_unchanged_without_other_or_counts_labels():
    from rstools.berthing.layout import Block
    from rstools.berthing.writer import _siding_widths
    for labels in (["Plat 1"], ["Plat 1", "Up Horsham Siding"], ["A very long ordinary label that is clipped here"],
                   ["x" * 70]):
        layout = _layout([Block(label, "12") for label in labels])
        assert _siding_widths(layout) == _old_width(labels, ["12"] * len(labels)), labels
        # with counts on, the plain 'Unit counts' heading (no location named) must fit too; nothing else changes
        assert _siding_widths(layout, counts=True)[0] == max(_siding_widths(layout)[0], len("Unit counts") * 1.15 + 3)
        assert _siding_widths(layout, counts=True)[1] == _siding_widths(layout)[1]


def test_other_labels_and_counts_headings_are_not_clipped_beside_column_b():
    from rstools.berthing.layout import COUNTS_HEAD, Block
    from rstools.berthing.writer import WIDE_LABEL_CAP, _siding_widths
    other = "Other – HORSHAM platform/road 2 (no platform)"
    layout = _layout([Block("Plat 1", "12"), Block(other, "")])
    a, b = _siding_widths(layout)
    assert a >= len(other) * 1.15 + 3 > 30 and a == min(len(other) * 1.15 + 3, WIDE_LABEL_CAP)
    assert b == _old_width(["Plat 1"], ["12"])[1]                                  # column B as before
    far = _layout([Block("Other – " + "X" * 80)])
    assert _siding_widths(far)[0] == WIDE_LABEL_CAP                               # never wider than the cap
    heading = f"{COUNTS_HEAD} – Three Bridges Up Siding North and Tilgate"
    sections = ["Three Bridges Up Siding North and Tilgate"]
    plain = _layout([Block("Plat 1", "12")], sections)
    assert _siding_widths(plain)[0] == _old_width(["Plat 1"])[0]                 # counts off: heading ignored
    assert _siding_widths(plain, counts=True)[0] == min(len(heading) * 1.15 + 3, WIDE_LABEL_CAP)
    assert _siding_widths(plain, counts=True)[0] >= len(heading) * 1.15 + 3


def test_chart_column_a_fits_the_counts_heading_and_other_label(tmp_path):
    from rstools.berthing import writer
    from rstools.berthing.layout import COUNTS_HEAD, Block
    other = "Other – HORSHAM platform/road 2 (no platform)"
    name = "Three Bridges Up Siding North and Tilgate"
    layout = _layout([Block("Plat 1", "12", section=0), Block(other, "", section=0)], [name])
    narrow, wide = str(tmp_path / "narrow.xlsx"), str(tmp_path / "wide.xlsx")
    writer.write(layout, narrow)
    writer.write(layout, wide, counts=True)
    plain_a = openpyxl.load_workbook(narrow)["Sheet"].column_dimensions["A"].width
    counts_a = openpyxl.load_workbook(wide)["Sheet"].column_dimensions["A"].width
    heading = f"{COUNTS_HEAD} – {name}"
    assert plain_a >= len(other) * 1.15 + 3                    # the 'Other – ' label always fits now
    assert counts_a >= len(heading) * 1.15 + 3 and counts_a >= plain_a


# --------------------------------------------------------------------------- a banner above each siding location
def _banners(ws):
    return [(r, ws.cell(r, 1).value) for r in range(1, ws.max_row + 1)
            if str(ws.cell(r, 1).value or "").startswith("Location \u2013 ")]


def test_each_location_on_a_multi_location_sheet_has_a_banner(data):
    r = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data), "banners", "Proof 2")
    wb = openpyxl.load_workbook(r.chart)
    brighton = wb["Brighton"]
    banners = _banners(brighton)
    assert [text for _r, text in banners] == [                 # not for 'Other -'
        "Location \u2013 Platform 1", "Location \u2013 Platform 7"]
    first = banners[0][0]
    assert any(str(rng) == f"A{first}:R{first}" for rng in brighton.merged_cells.ranges)           # across the sheet
    assert brighton.row_dimensions[first].height > 15 and brighton.cell(first, 1).font.color.rgb[-6:] == "FFFFFF"
    assert _banners(wb["Hove Yard"]) == []                    # one location: the sheet looks as it did
    assert wb["Hove Yard"]["A2"].value == "Siding 3"


def test_banners_on_the_built_in_layout_read_back_the_same(data):
    from rstools.berthing import layout as L
    from rstools.berthing.mapping import load
    first = engine.generate([str(data / "plan.xml")], "", str(data), "one", "Proof 1")
    wb = openpyxl.load_workbook(first.chart)
    three = wb["Three Bridges"]
    assert [text for _r, text in _banners(three)] == [
        "Location \u2013 Back Road", "Location \u2013 Up Horsham Siding", "Location \u2013 Up Siding North",
        "Location \u2013 Tilgate Sidings"]
    built = {s.name: s for s in L.load_default().sheets}
    again = {s.name: s for s in L.read_chart(first.chart, load()).sheets}
    for name in ("Brighton", "Three Bridges"):
        assert again[name].sections == built[name].sections                   # names survive the round trip
        assert [(b.label, b.section) for b in again[name].blocks] == [(b.label, b.section) for b in built[name].blocks]
        assert again[name].lead == built[name].lead                           # a banner is never kept as a note
    multi = [sh for sh in built.values() if len(getattr(sh, "sections", [])) > 1]
    assert sum(len(_banners(ws)) for ws in wb.worksheets) == sum(len(sh.sections) for sh in multi) >= 20


def test_rounds_and_comparisons_ignore_the_banners(data):
    first = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data), "r1", "Proof 1")
    second = engine.add_round(first.chart, [str(data / "plan.xml")], [str(data / "plan.xml")], "92D050", str(data),
                              "r2")
    third = engine.add_round(second.chart, [str(data / "plan.xml")], [str(data / "plan.xml")], "92D050", str(data),
                             "r3", counts=True)
    sheets = [openpyxl.load_workbook(p.chart)["Brighton"] for p in (first, second, third)]
    assert [len(_banners(ws)) for ws in sheets] == [2, 2, 2]                 # no banner lost or doubled
    assert sheets[0].max_row == sheets[1].max_row                             # nothing grew round to round
    notes = [ws.cell(r, 1).value for ws in sheets[:2] for r in range(1, ws.max_row + 1)]
    assert "Plat 1" in notes and not any(str(n).startswith("Location") and "NO ATTACH" in str(n) for n in notes)
    assert second.summary.startswith("No changes") and third.summary.startswith("No changes")
    cmp = engine.compare_charts(first.chart, second.chart, "FFC000", str(data), "same")
    assert cmp.summary.startswith("No differences")


def test_changes_name_the_siding_location(data):
    from rstools.berthing.compare import diff
    from rstools.berthing.layout import read_chart
    from rstools.berthing.mapping import load
    old, new = str(data / "old.xlsx"), str(data / "new.xlsx")
    make_chart(old)
    make_chart(new)
    wb = openpyxl.load_workbook(new)
    wb["Brighton"]["D2"] = "4 387 0510"                       # Plat 1, the first location
    wb["Brighton"]["D8"] = "4 377 0600"                       # Plat 7, the second
    wb["Hove Yard"]["D2"] = "(4 377) 0300"                    # a sheet with one location
    wb.save(new)
    changes, _marked = diff(read_chart(old, load()), read_chart(new, load()))
    got = {(c.sheet, c.berth): (c.section, c.rank) for c in changes}
    assert got[("Brighton", "Plat 1")] == ("Platform 1", 0) and got[("Brighton", "Plat 7")] == ("Platform 7", 1)
    assert got[("Hove Yard", "Siding 3")] == ("", 0)


def test_upcoming_timetables():
    import datetime
    from rstools.berthing import notes
    assert notes.upcoming_timetables(datetime.date(2026, 11, 27)) == ["MAY26", "DEC26", "MAY27", "DEC27", "MAY28",
                                                                      "DEC28"]
    assert notes.upcoming_timetables(datetime.date(2026, 12, 13), 2) == ["DEC26", "MAY27"]
    assert notes.timetable_label("DEC26") == "Dec 26" and notes.timetable_of_start("2026-12-13") == "DEC26"


def _texts(path, sheet="Brighton"):
    ws = openpyxl.load_workbook(path)[sheet]
    return [c for row in ws.iter_rows() for c in row if c.value is not None]


def test_location_notes_edited_for_a_timetable(data):
    """Notes saved for the XML's timetable replace a berth's own (formula-like text stays text), notes for another
    timetable are not used, a removed berth has none, and show_notes=False leaves every note off."""
    from rstools.berthing import notes
    long = "ATTACHMENTS ARE NOT PERMITTED IN THIS SIDING AT ANY TIME"
    assert notes.save({"DEC26": {"Brighton|Plat 1": notes.entry("", ["=SUM(A1)", "Max 8 car", long, "\x07"])},
                       "MAY27": {"Brighton|Plat 8": notes.entry("", ["NOT THIS TIMETABLE"])}})
    saved = notes.load()
    assert saved["DEC26"]["Brighton|Plat 1"]["notes"] == ["=SUM(A1)", "Max 8 car", long]   # control char dropped
    r = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data), "edited", "P")
    cells = _texts(r.chart)
    values = [c.value for c in cells]
    assert "Max 8 car" in values and long in values and "NO ATTACH" not in values
    assert "NOT THIS TIMETABLE" not in values and "OUT OF USE UNTIL FURTHER NOTICE" in values
    formula = next(c for c in cells if c.value == "=SUM(A1)")
    assert formula.data_type == "s"
    notes.save({"DEC26": {"brighton|PLAT 7": notes.entry(removed=True)}})
    r = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data), "removed", "P")
    values = [c.value for c in _texts(r.chart)]
    assert "NO ATTACH" in values and "OUT OF USE UNTIL FURTHER NOTICE" not in values
    r = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data), "none", "P", show_notes=False)
    values = [c.value for c in _texts(r.chart)]
    assert "NO ATTACH" not in values and "Plat 1" in values


def test_location_notes_entry_round_trip():
    from rstools.berthing import notes
    from rstools.berthing.layout import Block, GridSheet, Layout
    blk = Block("Sdg 3", "12", notes={0: ("", "CET"), 1: ("Max 12", "CET"), 2: ("Short", "")},
                data_notes={(3, 4): "OUT OF USE"})
    e = notes.entry_of(blk)
    assert e == {"label_note": "CET", "notes": ["Max 12 | CET", "Short", "OUT OF USE"], "removed": False}
    layout = Layout("x", "Cover", [], [GridSheet("Bognor", blocks=[blk])])
    assert notes.apply(layout, "DEC26", {"DEC26": {"Bognor|Sdg 3": e}}) == 1
    assert blk.notes == {0: ("", "CET"), 1: ("Max 12", "CET"), 2: ("Short", ""), 3: ("OUT OF USE", "")}
    assert notes.apply(layout, "MAY27", {"DEC26": {"Bognor|Sdg 3": e}}) == 0
def _cover(path):
    ws = openpyxl.load_workbook(path)["Cover"]
    return [ws.cell(r, 1).value for r in range(1, 5)]


def test_cover_title_is_the_timetable_and_the_built_in_issue_is_not_used(data):
    """The title reads '<timetable> Berthing Chart' (from the XML's start date); the built-in chart's 'Proof 2'
    is not copied onto a new chart; the issue chosen goes under the title; a later round keeps it or changes it."""
    plain = engine.generate([str(data / "plan.xml")], "", str(data), "plain")
    title, issue, dates = _cover(plain.chart)[1:4]
    assert title == "December 2026 Berthing Chart" and not issue and dates == "13/12/26 \u2013 15/05/27"
    final = engine.generate([str(data / "plan.xml")], "", str(data), "final", "Final")
    assert _cover(final.chart)[1:3] == ["December 2026 Berthing Chart", "Final"]
    kept = engine.add_round(final.chart, [str(data / "plan.xml")], [str(data / "plan.xml")], "92D050", str(data),
                            "kept")
    assert _cover(kept.chart)[2] == "Final"
    typed = engine.add_round(plain.chart, [str(data / "plan.xml")], [str(data / "plan.xml")], "92D050", str(data),
                             "typed", "Timetable change 2")
    assert _cover(typed.chart)[1:4] == ["December 2026 Berthing Chart", "Timetable change 2",
                                        "13/12/26 \u2013 15/05/27"]
    trains, diagrams = base_plan()
    (data / "may.xml").write_text(xml(trains, diagrams, start="2027-05-16", end="2027-12-11"))
    may = engine.generate([str(data / "may.xml")], str(data / "chart.xlsx"), str(data), "may", "Proof 1")
    assert _cover(may.chart)[1:3] == ["May 2027 Berthing Chart", "Proof 1"]
    assert "May 27 Proof 1" in engine.generate([str(data / "may.xml")], "", str(data), "", "Proof 1").chart


def test_locations_can_be_left_out_and_added(data):
    """A sheet can be left off the chart and a location in the XML added (by name or TIPLOC): it gets a sheet with
    a berth for each platform its units use, and a later round of changes still fills it."""
    (data / "tl.xml").write_text(tlgn_xml())
    r = engine.generate([str(data / "tl.xml")], str(data / "chart.xlsx"), str(data), "places",
                        leave_out=["hove yard"], add=["Bedford", "Nowhere", "BRGHTN"])
    wb = openpyxl.load_workbook(r.chart)
    assert "Hove Yard" not in wb.sheetnames and "Brighton" in wb.sheetnames and "Bedford" in wb.sheetnames
    bed = wb["Bedford"]
    assert bed["A1"].value == "TIPLOC BEDFDM"
    p3 = row_of(bed, "Plat 3")
    assert bed.cell(p3, 9).value == "8 700 23+59 TLK" and bed.cell(p3, 10).value == "8 700 0500 TLK"
    assert any("'Nowhere' is not a location" in w for w in r.warnings)
    assert any("Brighton (BRGHTN) is already on the chart" in w for w in r.warnings)
    trains, diagrams = base_plan()
    later = tlgn_xml().replace('dep="05:00:00" dest="STPX" arr="06:00:00"', 'dep="05:10:00" dest="STPX" arr="06:00:00"')
    (data / "tl2.xml").write_text(later)
    rnd = engine.add_round(r.chart, [str(data / "tl.xml")], [str(data / "tl2.xml")], "92D050", str(data), "round")
    bed = openpyxl.load_workbook(rnd.chart)["Bedford"]
    assert bed.cell(row_of(bed, "Plat 3"), 10).value == "8 700 0510 TLK"
    rows = [[c.value for c in row] for row in openpyxl.load_workbook(rnd.report)["Changes"].iter_rows(min_row=2)
            if row[0].value]
    assert rows and all(row[0] == "Bedford" for row in rows)
    with pytest.raises(BerthingError, match="No locations are left"):
        engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data), "none",
                        leave_out=["Brighton", "Hove Yard"])
    # K16: a TLGN chart from an XML with no TLGN units says so, not that the planner left every location out
    (data / "sngx.xml").write_text(xml(trains, diagrams))
    with pytest.raises(BerthingError, match="The XML has no location where TLGN units berth overnight"):
        engine.generate([str(data / "sngx.xml")], "", str(data), "none", operator="TLGN")


def test_tlgn_chart_is_laid_out_from_the_xml_without_depots(data):
    """A TLGN chart has a sheet for each place TLGN units berth (not depots), only TLGN units, and a TLGN cover with
    its own unit types; a round of changes keeps to TLGN units."""
    (data / "tl.xml").write_text(tlgn_xml())
    r = engine.generate([str(data / "tl.xml")], "", str(data), "", "Proof 1", operator="tlgn",
                        leave_out=["STPX"])
    wb = openpyxl.load_workbook(r.chart)
    assert wb.sheetnames == ["Cover", "Bedford", "Notes"]                  # no depot, no SNGX-only Brighton
    assert os.path.basename(r.chart) == "TLGN Berthing Chart Dec 26 Proof 1.xlsx"
    cover = wb["Cover"]
    assert _cover(r.chart)[:3] == ["Thameslink/Great Northern", "December 2026 Berthing Chart", "Proof 1"]
    lines = {(cover.cell(i, 2).value, cover.cell(i, 3).value) for i in range(1, cover.max_row + 1)}
    assert ("700/0", "is an 8 car unit") in lines and ("700/1", "is a 12 car unit") in lines
    assert not any(a in ("377/4", "387/2") for a, _b in lines)
    texts = [c.value for row in cover.iter_rows() for c in row if isinstance(c.value, str)]
    assert not any("Gatwick Express red" in t for t in texts) and "[Cambridge]" in texts
    rnd = engine.add_round(r.chart, [str(data / "tl.xml")], [str(data / "tl.xml")], "92D050", str(data), "round")
    assert openpyxl.load_workbook(rnd.chart).sheetnames == ["Cover", "Bedford", "Notes"]
    with pytest.raises(BerthingError, match="laid out from the XML"):
        engine.generate([str(data / "tl.xml")], str(data / "chart.xlsx"), str(data), operator="TLGN")
    with pytest.raises(BerthingError, match="not a chart type"):
        engine.generate([str(data / "tl.xml")], "", str(data), operator="XYZ")


def test_find_places_and_the_choose_locations_ticks(data):
    from rstools.berthing import auto
    (data / "tl.xml").write_text(tlgn_xml())
    tl = {p.tiploc: p for p in engine.find_places([str(data / "tl.xml")], "TLGN")}
    assert set(tl) == {"BEDFDM", "BDFDCWD", "STPX"} and tl["BDFDCWD"].depot and not tl["BEDFDM"].depot
    sn = {p.tiploc: p for p in engine.find_places([str(data / "tl.xml")], "SNGX")}
    assert sn["BRGHTN"].on_chart and not sn["BEDFDM"].on_chart
    rows = auto.initial_choices("SNGX", ["Brighton", "Hove Yard"], ["Hove Yard"], ["XYZ"])
    rows = auto.merge_places(rows, list(sn.values()), "SNGX")
    for r in rows:
        if r.key == "BEDFDM":
            r.ticked = True
    leave, add = auto.chosen(rows)
    assert leave == ["Hove Yard"] and set(add) == {"XYZ", "BEDFDM"}
    rows = auto.merge_places(auto.initial_choices("TLGN", [], [], []), list(tl.values()), "TLGN")
    assert {r.key: r.ticked for r in rows} == {"BEDFDM": True, "STPX": True, "BDFDCWD": False}


def test_command_line_operator_and_locations(data, capsys):
    import TrainPlanningTools as cli
    (data / "tl.xml").write_text(tlgn_xml())
    cli.main(["berthing", "--xml", str(data / "tl.xml"), "--chart-operator", "tlgn", "--leave-out", "STPX", "--out",
              str(data), "--name", "cli_tl"])
    assert openpyxl.load_workbook(str(data / "cli_tl.xlsx")).sheetnames == ["Cover", "Bedford", "Notes"]
    cli.main(["berthing", "--blank", "--chart-operator", "TLGN", "--add", "Brighton", "--timetable", "May 2027",
              "--out", str(data), "--name", "cli_blank"])
    assert openpyxl.load_workbook(str(data / "cli_blank.xlsx")).sheetnames == ["Cover", "Brighton", "Notes"]
    for bad in (["--compare", "a", "b", "--add", "X"], ["--xml", "a", "--layout", "b", "--chart-operator", "TLGN"],
                ["--blank", "--xml", "a", "--timetable", "May 2027"], ["--blank", "--counts"],
                ["--xml", "a", "--timetable", "May 2027"], ["--blank", "--from", "2027-05-16"], []):
        with pytest.raises(SystemExit):
            cli.main(["berthing", *bad])


def _all_text(path):
    wb = openpyxl.load_workbook(path)
    return wb, [c.value for ws in wb.worksheets if ws.title not in ("Cover", "Notes") for row in ws.iter_rows()
                for c in row if isinstance(c.value, str)]


def test_blank_sngx_chart_keeps_the_layout_and_notes_with_no_units(data):
    """A blank SNGX chart: every built-in sheet, berth, capacity and note, no units; the built-in chart's issue and
    dates are not carried over; locations can be left out and added (berths from the berth list)."""
    import re
    r = engine.blank("SNGX", out_dir=str(data), issue="Proof 1", timetable="May 2027", leave_out=["Barnham"],
                     add=["Nowhere at all"])
    wb, texts = _all_text(r.chart)
    assert os.path.basename(r.chart) == "Blank Berthing Chart May 2027 Proof 1.xlsx"
    assert "Barnham" not in wb.sheetnames and "Brighton" in wb.sheetnames and wb.sheetnames[-1] == "Notes"
    assert not any(re.search(r"\b\d{3}/\d\b|\(\d{3}|\bBerth\b", t) for t in texts)     # no units, no 'Berth'
    cover = [t for t in _cover(r.chart) if t]
    assert cover[1:3] == ["May 2027 Berthing Chart", "Proof 1"]
    assert "Proof 2" not in cover
    assert not any(re.fullmatch(r"\d\d/\d\d/\d\d [-\u2013] \d\d/\d\d/\d\d", t) for t in cover)
    every = [c.value for row in wb["Cover"].iter_rows() for c in row if isinstance(c.value, str)]
    assert any("Units/diagrams shown in brackets" in t for t in every)                 # the notes are kept
    assert not any(re.fullmatch(r"\d\d/\d\d/\d\d [-\u2013] \d\d/\d\d/\d\d", t) for t in every)
    assert any("Nowhere at all" in w for w in r.warnings)
    ws = wb["Bognor"]
    caps = [c.value for row in ws.iter_rows() for c in row if str(c.value or "").isdigit()]
    assert caps                                                                        # capacities are kept
    dated = engine.blank("SNGX", out_dir=str(data), name="dated", start="2027-05-16", end="2027-12-11")
    assert "16/05/27 \u2013 11/12/27" in [c.value for row in openpyxl.load_workbook(dated.chart)["Cover"].iter_rows()
                                     for c in row]


def test_blank_tlgn_chart_from_an_xml_or_from_the_locations_added(data):
    (data / "tl.xml").write_text(tlgn_xml())
    r = engine.blank("TLGN", xml_paths=[str(data / "tl.xml")], out_dir=str(data), leave_out=["STPX"])
    wb, texts = _all_text(r.chart)
    assert wb.sheetnames == ["Cover", "Bedford", "Notes"]
    assert not any("700" in t for t in texts)
    assert _cover(r.chart)[:2] == ["Thameslink/Great Northern", "December 2026 Berthing Chart"]
    typed = engine.blank("TLGN", out_dir=str(data), name="typed", add=["Brighton", "BEDFDM"])
    wb = openpyxl.load_workbook(typed.chart)
    assert wb.sheetnames[0] == "Cover" and "Brighton" in wb.sheetnames and len(wb.sheetnames) == 4
    labels = [c.value for row in wb["Brighton"].iter_rows() for c in row if isinstance(c.value, str)]
    assert "Plat 1" in labels                                       # berths from the berth list
    with pytest.raises(BerthingError, match="only the locations you add"):
        engine.blank("TLGN", out_dir=str(data))
    with pytest.raises(BerthingError, match="no layout of its own"):
        engine.blank("TLGN", str(data / "x.xlsx"), out_dir=str(data))
    with pytest.raises(BerthingError, match="not a date"):
        engine.blank("SNGX", out_dir=str(data), start="16/05/27", end="2027-12-11")


def test_tlgn_location_set_made_from_an_xml_and_used_for_charts(data):
    """A TLGN location set made from an XML is saved in the settings folder and then used for TLGN charts (with a
    capacity column), for blank TLGN charts with no XML, and for the Choose locations list; leave-out and add apply
    on top of it; resetting it lays charts out from each XML again."""
    from rstools.berthing import auto, sets
    (data / "tl.xml").write_text(tlgn_xml())
    assert not sets.has_set("TLGN") and sets.info("TLGN")["sheets"] == 0
    sheets = engine.make_location_set([str(data / "tl.xml")], "TLGN")
    tip = {s.name: (auto.sheet_tiplocs(s) or [("", "")])[0][0] for s in sheets}
    assert [(s.name, tip[s.name], [(b.label, b.codes) for b in s.blocks]) for s in sheets] == [
        ("Bedford", "BEDFDM", [("Plat 3", "3;3F")]), ("STPX", "STPX", [("Siding (none given)", "")])]
    rows = [dict(r) for r in sets.rows("TLGN")]
    assert rows == []                                            # nothing saved yet
    assert sets.save("TLGN", sheets, "tl.xml")
    rows = sets.rows("TLGN")
    assert {r["TIPLOC"] for r in rows} >= {"BEDFDM"} and all(set(r) == set(sets.FIELDS) for r in rows)
    bedford = [r for r in rows if r["TIPLOC"] == "BEDFDM"]
    bedford[0]["Capacity"] = "=12"                               # formula-like text stays text
    edited = bedford + [{"Sheet": "Luton", "Berth": "Plat 4", "Capacity": "8", "TIPLOC": "LUTON", "Codes": "4;4F"}]
    assert sets.save_rows("TLGN", edited)
    info = sets.info("TLGN")
    assert info["saved"] and info["sheets"] == 2 and info["made"]
    assert engine.layout_sheets("", "TLGN") == ["Bedford", "Luton"]
    r = engine.generate([str(data / "tl.xml")], "", str(data), "set", operator="TLGN", leave_out=["Luton"])
    wb = openpyxl.load_workbook(r.chart)
    assert wb.sheetnames == ["Cover", "Bedford", "Notes"]
    ws = wb["Bedford"]
    assert any(c.value == "Capacity" for row in ws.iter_rows() for c in row)
    cap = next(c for row in ws.iter_rows() for c in row if c.value == "=12")
    assert cap.data_type == "s"
    b = engine.blank("TLGN", "", [], str(data), "blank", timetable="May 2027")
    assert openpyxl.load_workbook(b.chart).sheetnames[1:3] == ["Bedford", "Luton"]
    rows_ = auto.initial_choices("TLGN", engine.layout_sheets("", "TLGN"), ["Luton"], [])
    assert [(c.key, c.ticked) for c in rows_] == [("Bedford", True), ("Luton", False)]
    sets.reset("TLGN")
    assert not sets.has_set("TLGN") and engine.layout_sheets("", "TLGN") == []


def test_sngx_location_set_overrides_the_built_in_layout(data):
    """An SNGX set saved from the Settings rows replaces the built-in sheets (other berths' notes kept), and its
    TIPLOCs and codes go in the berth list; resetting goes back to the built-in layout."""
    from rstools.berthing import mapping, sets
    rows = sets.rows("SNGX")
    assert rows and not sets.info("SNGX")["saved"]
    brighton = [r for r in rows if r["Sheet"] == "Brighton"]
    brighton[0]["Capacity"] = "10"
    brighton.append({"Sheet": "Brighton", "Berth": "Plat 9", "Capacity": "8", "TIPLOC": "BRGHTN", "Codes": "9"})
    assert sets.save_rows("SNGX", brighton)
    assert engine.layout_sheets() == ["Brighton"]                # only the rows saved
    loc = mapping.load()
    assert loc.berth("Brighton", "Plat 9").tiploc == "BRGHTN" and loc.berth("Brighton", "Plat 9").codes == ("9",)
    base = sets.base_layout("SNGX")
    blk = next(b for s in base.sheets if s.name == "Brighton" for b in s.blocks)
    assert blk.capacity == "10"
    sets.reset("SNGX")
    assert len(engine.layout_sheets()) > 20


def test_tlgn_locations_at_one_station_share_a_sheet():
    """Locations that are part of one station or siding go on one sheet, a siding location each (like SNGX's
    Brighton); other stations keep their own sheets, and 'London ...' names are not lumped together."""
    from rstools.berthing import auto
    P = auto.Place
    found = [P("BEDFDM", "Bedford", 3, False, False), P("BEDFDCS", "Bedford Carriage Sidings", 2, False, False),
             P("HITCUS", "Hitchin Up Sidings", 1, False, False), P("HITCDS", "Hitchin Down Sidings", 1, False, False),
             P("STPX", "London St Pancras International", 1, False, False),
             P("LNDNBDE", "London Bridge", 1, False, False)]
    groups = [(name, [p.tiploc for p in ps]) for name, ps in auto.station_groups(found)]
    assert groups == [("Bedford", ["BEDFDM", "BEDFDCS"]), ("Hitchin", ["HITCDS", "HITCUS"]),
                      ("London Bridge", ["LNDNBDE"]), ("London St Pancras International", ["STPX"])]


def _two_place_tlgn_xml():
    """tlgn_xml with the second Bedford location as carriage sidings (not a depot)."""
    return tlgn_xml().replace('tiploc="BDFDCWD" longDesc="Bedford Cauldwell T&amp;RSMD"',
                              'tiploc="BDFDCWD" longDesc="Bedford Carriage Sidings"')


def test_tlgn_chart_puts_a_station_and_its_sidings_on_one_sheet(data):
    """A TLGN chart has one Bedford sheet with a banner each for its platforms and its carriage sidings; a round
    of changes finds both again; leaving one location out (by TIPLOC) keeps the other on the sheet."""
    from rstools.berthing import auto, sets
    (data / "tl.xml").write_text(_two_place_tlgn_xml())
    r = engine.generate([str(data / "tl.xml")], "", str(data), "grouped", operator="TLGN", leave_out=["STPX"])
    wb = openpyxl.load_workbook(r.chart)
    assert wb.sheetnames == ["Cover", "Bedford", "Notes"]
    ws = wb["Bedford"]
    texts = [str(c.value) for row in ws.iter_rows() for c in row if c.value]
    assert any("Platforms" in t and t.startswith("Location") for t in texts)
    assert any("Bedford Carriage Sidings" in t and t.startswith("Location") for t in texts)
    assert any(t.startswith("TIPLOC BEDFDM") for t in texts) and any(t.startswith("TIPLOC BDFDCWD") for t in texts)
    assert sum("700/1" in t or "(12 700)" in t or "12 700" in t for t in texts) >= 1          # the sidings' unit
    rnd = engine.add_round(r.chart, [str(data / "tl.xml")], [str(data / "tl.xml")], "92D050", str(data), "round")
    assert openpyxl.load_workbook(rnd.chart).sheetnames == ["Cover", "Bedford", "Notes"]
    assert "no XML location" not in " ".join(rnd.warnings)
    r2 = engine.generate([str(data / "tl.xml")], "", str(data), "less", operator="TLGN", leave_out=["STPX", "BDFDCWD"])
    texts2 = [str(c.value) for row in openpyxl.load_workbook(r2.chart)["Bedford"].iter_rows() for c in row if c.value]
    assert not any("Carriage Sidings" in t for t in texts2) and any("Plat 3" in t for t in texts2)
    sheets = engine.make_location_set([str(data / "tl.xml")], "TLGN", leave_out=["STPX"])
    assert sets.save("TLGN", sheets, "tl.xml")
    rows = sets.rows("TLGN")
    assert [(r["Sheet"], r["Location"], r["Berth"], r["TIPLOC"]) for r in rows] == [
        ("Bedford", "Platforms", "Plat 3", "BEDFDM"), ("Bedford", "Bedford Carriage Sidings", auto.NO_ROAD, "BDFDCWD")]
    assert sets.save_rows("TLGN", rows)
    again = sets.stored_sheets("TLGN")[0]
    assert again.sections == ["Platforms", "Bedford Carriage Sidings"]
    assert [auto.berth_tiploc(again, b) for b in again.blocks] == ["BEDFDM", "BDFDCWD"]
    r3 = engine.generate([str(data / "tl.xml")], "", str(data), "fromset", operator="TLGN")
    assert openpyxl.load_workbook(r3.chart).sheetnames == ["Cover", "Bedford", "Notes"]
    sets.reset("TLGN")


def test_a_left_over_change_report_never_stops_the_chart_being_saved(data):
    """An earlier change report whose chart was moved away: the new chart and report take a free name together."""
    make_chart(str(data / "old.xlsx"))
    make_chart(str(data / "new.xlsx"))
    first = engine.compare_charts(str(data / "old.xlsx"), str(data / "new.xlsx"), "FFC000", str(data), name="Cmp")
    os.remove(first.chart)                                   # only the report is left in the folder
    second = engine.compare_charts(str(data / "old.xlsx"), str(data / "new.xlsx"), "FFC000", str(data), name="Cmp")
    assert os.path.exists(second.chart) and os.path.exists(second.report) and second.report != first.report
    assert os.path.splitext(second.chart)[0] + " \u2013 Change Report.xlsx" == second.report


def test_control_characters_in_a_chart_never_stop_it_being_saved(data):
    """Text in a chart read in can carry control characters (Excel's '_x0001_'): they are dropped, the chart is
    saved and the rest of the text kept."""
    from rstools.berthing import writer
    assert writer._clean("Plat\x01 1") == "Plat 1"
    from rstools.berthing.chart import fix_text
    assert fix_text("Hove\x02 Yard") == "Hove Yard"


def test_an_export_whose_diagram_ids_name_their_depot_links_the_same(tmp_path):
    """MED-05 / TEST-17: some exports write the diagram id as 'BI7' (its depot already in it). The keys stay
    'BI7', not 'BIBI7', so every next-day link and coupled formation is found as with plain numbers."""
    import re
    trains, diagrams = base_plan()
    plain = xml(trains, diagrams)
    named = re.sub(r'(<(?:unitDiagram|diagram) id=")(\d+)"', r'\1BI\2"', plain)
    assert 'unitDiagram id="BI1"' in named and '<diagram id="BI20"/>' in named
    (tmp_path / "plain.xml").write_text(plain)
    (tmp_path / "named.xml").write_text(named)

    def stays(name):
        b = build([read_xml(str(tmp_path / name))])
        return sorted((x.unit, x.first_night, x.nights, x.depart.time if x.depart else -1,
                       tuple(x.arrive.coupled), tuple(x.depart.coupled if x.depart else ())) for x in b.stays), \
            b.warnings
    got, warned = stays("named.xml")
    assert ("BI2", 0) in {(u, n) for u, n, *_ in got} and not any("BIBI" in w for w in warned)
    assert (got, warned) == stays("plain.xml")
    from rstools.attune_xml import diagram_key
    assert (diagram_key("BI", "7"), diagram_key("BI", "BI7")) == ("BI7", "BI7")


def test_a_chart_saved_with_notes_off_keeps_its_tiploc_lines_for_a_later_round(data):
    """MED-06 / TEST-17: "Show location notes" off takes the notes off, but not the 'TIPLOC <code>' line a sheet
    made from the XML needs, so a later round of changes still fills that sheet."""
    (data / "tl.xml").write_text(tlgn_xml())
    r = engine.generate([str(data / "tl.xml")], str(data / "chart.xlsx"), str(data), "places",
                        leave_out=["hove yard"], add=["Bedford"], show_notes=False)
    bed = openpyxl.load_workbook(r.chart)["Bedford"]
    assert bed["A1"].value == "TIPLOC BEDFDM"
    later = tlgn_xml().replace('dep="05:00:00" dest="STPX" arr="06:00:00"', 'dep="05:10:00" dest="STPX" arr="06:00:00"')
    (data / "tl2.xml").write_text(later)
    rnd = engine.add_round(r.chart, [str(data / "tl.xml")], [str(data / "tl2.xml")], "92D050", str(data), "round",
                           show_notes=False)
    bed = openpyxl.load_workbook(rnd.chart)["Bedford"]
    assert bed["A1"].value == "TIPLOC BEDFDM"
    assert bed.cell(row_of(bed, "Plat 3"), 10).value == "8 700 0510 TLK"


def _soffice():
    import shutil
    for path in (shutil.which("soffice"), r"C:\Program Files\LibreOffice\program\soffice.exe"):
        if path and os.path.exists(path):
            return path
    return None


def test_front_page_counts_each_location_as_formulas(data):
    """The front page (an option): after the cover, a row per siding location (a sheet can hold several: Brighton's
    Plat 1 and Plat 7 here) with Out, In, Stabled and Full for each day,
    the units of each type against the diagrams, all as formulas over hidden columns of the location sheets, so
    they follow changes made in Excel. Only these formulas of the app's own are live: a note that looks like a
    formula stays text. The chart reads back as before (a compare with the same chart finds nothing)."""
    from rstools.berthing import summary
    wb0 = openpyxl.load_workbook(str(data / "chart.xlsx"))
    wb0["Brighton"]["D11"] = '=HYPERLINK("http://example.com","x")'      # a note that looks like a formula
    wb0.save(str(data / "chart_f.xlsx"))
    r = engine.generate([str(data / "plan.xml")], str(data / "chart_f.xlsx"), str(data), "front", "Proof 2",
                        summary=True)
    wb = openpyxl.load_workbook(r.chart)
    assert wb.sheetnames[:2] == ["Cover", summary.SHEET_NAME]
    page = wb[summary.SHEET_NAME]
    names = [page.cell(row, 1).value for row in range(1, page.max_row + 1)]
    assert "Brighton – Platform 1" in names and "Brighton – Platform 7" in names and "All siding locations" in names
    row = names.index("Brighton – Platform 1") + 1
    assert page.cell(row, 3).data_type == "f" and "COUNTIF('Brighton'!" in page.cell(row, 3).value
    p1, p7 = row_of(wb["Brighton"], "Plat 1"), row_of(wb["Brighton"], "Plat 7")
    assert page.cell(row, 2).value == f"=SUM(IFERROR(--'Brighton'!B{p1},0))"           # its own berths only
    assert page.cell(row, 1).hyperlink.location == f"'Brighton'!A{p1 - 1}"            # to its place on the sheet
    assert f"!Z{p7}:" in page.cell(row + 1, 3).value                                  # Plat 7: its own rows
    bri = wb["Brighton"]
    p1 = row_of(bri, "Plat 1")
    assert bri.cell(p1, summary.CODE_COL).data_type == "f" and bri.column_dimensions["U"].hidden
    assert all(c.data_type != "f" for c in bri["D"] if c.value and "HYPERLINK" in str(c.value))   # text, not a formula
    types = [page.cell(rr, 1).value for rr in range(1, page.max_row + 1)]
    assert "4 377" in types and "4 387" in types                                        # the diagram check
    import zipfile
    with zipfile.ZipFile(r.chart) as z:
        assert b'fullCalcOnLoad="1"' in z.read("xl/workbook.xml")                       # Excel works them out
    plain = engine.generate([str(data / "plan.xml")], str(data / "chart_f.xlsx"), str(data), "plainchart", "Proof 2")
    assert summary.SHEET_NAME not in openpyxl.load_workbook(plain.chart).sheetnames      # an option: off by default
    same = engine.compare_charts(plain.chart, r.chart, "FFFF00", str(data), "back")
    assert same.summary.startswith("No differences")                                   # read back the same


def test_front_page_numbers_follow_the_chart(data, tmp_path):
    """The front page's numbers, worked out by LibreOffice (where installed): Out, In and Stabled each day, with the
    coupled pair, a platform over its capacity (Full), and nothing leaving where the units were cleared."""
    import subprocess
    soffice = _soffice()
    if soffice is None:
        pytest.skip("LibreOffice is not installed")
    from rstools.berthing import summary
    wb0 = openpyxl.load_workbook(str(data / "chart.xlsx"))
    wb0["Brighton"]["B8"] = 2                                 # Plat 7 holds 2 cars: BI4's 4 cars are too many
    wb0.save(str(data / "chart2.xlsx"))
    r = engine.generate([str(data / "plan.xml")], str(data / "chart2.xlsx"), str(data), "front2", "Proof 2",
                        summary=True)
    wb = openpyxl.load_workbook(r.chart)
    hv = wb["Hove Yard"]
    hv["F2"] = None                                          # Sunday morning: the coupled pair left nowhere
    hv["F3"] = None
    edited = str(tmp_path / "edited.xlsx")
    wb.save(edited)
    out = tmp_path / "calc"
    profile = (tmp_path / "lo").as_uri()
    subprocess.run([soffice, "--headless", "--norestore", f"-env:UserInstallation={profile}", "--convert-to", "xlsx",
                    "--outdir", str(out), edited], check=True, capture_output=True, timeout=180)
    page = openpyxl.load_workbook(str(out / "edited.xlsx"), data_only=True)[summary.SHEET_NAME]
    rows = {page.cell(rr, 1).value: rr for rr in range(1, page.max_row + 1) if page.cell(rr, 1).value}

    def day(name, d):
        c = 3 + 4 * d
        return tuple(page.cell(rows[name], c + k).value or 0 for k in range(4))
    # Monday (0): Brighton - BI1 (4 387) leaves P1 at 05:00 and arrives 02:02 next night; BI4 (4 377) arrives at
    # P7 00:30, over its 2 cars, and leaves as a rear portion
    out_, in_, stabled, full = day("Brighton – Platform 7", 0)
    assert full == 1 and in_ >= 1 and stabled == 0
    # Hove Yard: the coupled pair (2 units) arrives each night and leaves each morning, none stays all day
    assert day("Hove Yard", 0)[:3] == (2, 2, 0)
    assert day("Hove Yard", 6)[0] == 0                       # Sunday: nothing leaves (cleared above)
    assert page.cell(rows["Hove Yard"], 2).value == 12


def test_berthing_command_line_takes_summary(data, capsys):
    """--summary adds the front page on the command line, for a new chart and for a comparison."""
    import TrainPlanningTools as cli
    from rstools.berthing import summary
    cli.berthing_cli(["--xml", str(data / "plan.xml"), "--layout", str(data / "chart.xlsx"), "--summary",
                      "--out", str(data), "--name", "cli_front"])
    assert summary.SHEET_NAME in openpyxl.load_workbook(str(data / "cli_front.xlsx")).sheetnames
    cli.berthing_cli(["--compare", str(data / "cli_front.xlsx"), str(data / "chart.xlsx"), "--summary",
                      "--out", str(data), "--name", "cli_cmp"])
    assert summary.SHEET_NAME in openpyxl.load_workbook(str(data / "cli_cmp.xlsx")).sheetnames


def test_front_page_reads_only_berth_rows_and_never_errs(data):
    """Audit (3.42.135): with unit counts also on, the count rows under each siding location fell inside the front
    page's range and their numbers were read as units; a capacity edited to a note gave #VALUE!; a berth's first
    row could take 'Berth' from the berth above; Saturday was read from the week-opening pair, which leaves out
    the stays that began before Friday night; a unit type's key goes into a formula's quotes."""
    from openpyxl.utils import get_column_letter
    from rstools.berthing import summary
    r = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data), "front_counts", "Proof 2",
                        summary=True, counts=True)
    wb = openpyxl.load_workbook(r.chart)
    bri = wb["Brighton"]
    code = summary.CODE_COL
    count_rows = [rr for rr in range(1, bri.max_row + 1) if bri.cell(rr, 1).value == "Cars"]
    assert count_rows and all(bri.cell(rr, code).value is None for rr in count_rows)   # counts never read
    p1, p7 = row_of(bri, "Plat 1"), row_of(bri, "Plat 7")
    assert "RIGHT(TRIM" not in bri.cell(p1, code).value and "RIGHT(TRIM" in bri.cell(p1 + 1, code).value
    assert "ISNUMBER(-MID(" in bri.cell(p1, code).value                                # a 3-digit class
    page = wb[summary.SHEET_NAME]
    row = next(rr for rr in range(1, page.max_row + 1) if page.cell(rr, 1).value == "Brighton – Platform 1")
    assert "IFERROR(--'Brighton'!B" in page.cell(row, 2).value
    sat_out = page.cell(row, 3 + 4 * 5).value                                           # Saturday's Out
    assert get_column_letter(code + 15) + str(p1) in sat_out                            # the end-of-week pair
    assert summary.unit_key(4, '3"7') == "0437" and summary.unit_key(12, "700") == "12700"
    assert p7 > p1


def test_front_page_numbers_with_counts_notes_and_odd_cells(data, tmp_path):
    """The front page's numbers through LibreOffice (where installed): the same with unit counts on as off, a
    capacity edited to a note gives no error, '3 car max' in a day column is not a unit, and 'L 5 377' is."""
    import subprocess
    soffice = _soffice()
    if soffice is None:
        pytest.skip("LibreOffice is not installed")
    from rstools.berthing import summary

    def figures(path, edit=None):
        if edit is not None:
            wb = openpyxl.load_workbook(path)
            edit(wb)
            path = str(tmp_path / ("e_" + os.path.basename(path)))
            wb.save(path)
        out = tmp_path / ("calc_" + os.path.splitext(os.path.basename(path))[0])
        subprocess.run([soffice, "--headless", "--norestore", f"-env:UserInstallation={(tmp_path / 'lo').as_uri()}",
                        "--convert-to", "xlsx", "--outdir", str(out), path], check=True, capture_output=True,
                       timeout=180)
        page = openpyxl.load_workbook(str(out / os.path.basename(path)), data_only=True)[summary.SHEET_NAME]
        return {page.cell(rr, 1).value: [page.cell(rr, c).value for c in range(2, 3 + 4 * 7)]
                for rr in range(1, page.max_row + 1) if page.cell(rr, 1).hyperlink}
    plain = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data), "f_plain", "Proof 2",
                            summary=True)
    counted = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data), "f_counts", "Proof 2",
                              summary=True, counts=True)
    base = figures(plain.chart)
    assert figures(counted.chart) == base                                  # the count rows are not units

    def odd(wb):
        ws = wb["Brighton"]
        p1 = row_of(ws, "Plat 1")
        ws.cell(p1, 2).value = "12 (CET)"                                  # a capacity turned into a note
        ws.cell(p1 + 1, 9).value = "3 car max"                             # a note in Monday FINISH
        ws.cell(p1 + 2, 9).value = "L 5 377 Berth"                          # a unit, written with a space
    edited = figures(plain.chart, odd)
    assert all(not isinstance(v, str) or not v.startswith("#") for v in edited["Brighton – Platform 1"])   # no errors
    mon_stabled = 3 - 2 + 4 * 0 + 2                                        # Stabled, Monday (columns from B)
    p1 = "Brighton – Platform 1"
    assert edited[p1][mon_stabled] == base[p1][mon_stabled] + 1             # only 'L 5 377 Berth'


def test_front_page_totals_types_and_quoted_sheet_names(data, tmp_path):
    """Through LibreOffice (where installed): a location sheet whose name has an apostrophe works in every formula,
    All siding locations adds up each column, and the diagram table counts each unit type on the chart each night."""
    import re
    import subprocess
    soffice = _soffice()
    if soffice is None:
        pytest.skip("LibreOffice is not installed")
    from rstools.berthing import summary
    make_chart(str(tmp_path / "quoted.xlsx"), extra_sheet="St John's")
    r = engine.generate([str(data / "plan.xml")], str(tmp_path / "quoted.xlsx"), str(tmp_path), "quoted", "Proof 2",
                        summary=True)
    out = tmp_path / "calc"
    subprocess.run([soffice, "--headless", "--norestore", f"-env:UserInstallation={(tmp_path / 'lo').as_uri()}",
                    "--convert-to", "xlsx", "--outdir", str(out), r.chart], check=True, capture_output=True,
                   timeout=180)
    wb = openpyxl.load_workbook(str(out / os.path.basename(r.chart)), data_only=True)
    page = wb[summary.SHEET_NAME]
    values = [page.cell(rr, c).value for rr in range(1, page.max_row + 1) for c in range(1, 31)]
    assert not [v for v in values if isinstance(v, str) and v.startswith(("#", "Err:"))]      # no formula errors
    rows = {page.cell(rr, 1).value: rr for rr in range(1, page.max_row + 1) if page.cell(rr, 1).value}
    assert "St John's" in rows
    locations = [rr for rr in range(1, page.max_row + 1) if page.cell(rr, 1).hyperlink]
    for c in range(3, 3 + 4 * 7):
        total = page.cell(rows["All siding locations"], c).value or 0
        assert total == sum(page.cell(rr, c).value or 0 for rr in locations)
    # the diagram table: each type's units on the location sheets each night (Monday night: MON FINISH, column I)
    unit = re.compile(r"^\s*L?\s*\(?\s*(\d{1,2}) (\d{3})")
    on_chart = {}
    for ws in wb.worksheets[2:]:
        if ws.cell(1, 9).value != "MON FINISH":
            continue
        for rr in range(2, ws.max_row + 1):
            m = unit.match(str(ws.cell(rr, 9).value or ""))
            if m and ws.cell(rr, 1).value not in ("Cars",):
                key = f"{m.group(1)} {m.group(2)}"
                on_chart[key] = on_chart.get(key, 0) + 1
    start = rows["Unit type"]
    table = {page.cell(rr, 1).value: page.cell(rr, 3).value for rr in range(start + 1, page.max_row + 1)
             if page.cell(rr, 1).value}
    assert table and all(table[k] == on_chart.get(k, 0) for k in table), (table, on_chart)


def test_front_page_lists_every_siding_location_on_a_sheet():
    """Several siding locations can share a sheet (Streatham Hill's shed and down sidings): each is a row of its
    own, over its own berths' rows. A name that says where it is stands alone; one that does not ('Platforms')
    gets the sheet's name in front; a sheet with one siding location is listed by the sheet's name."""
    from rstools.berthing.summary import Berth, LocationSheet, siding_locations

    def names(title, sections, groups):
        berths = [Berth(10 * i + 3, 10 * i + 5, 12, sec) for i, sec in enumerate(groups)]
        rows = siding_locations(LocationSheet(title, title, 3, berths[-1].last, berths, sections))
        return [(r.name, r.first, r.last) for r in rows]
    assert names("Streatham Hill", ["Streatham Shed", "Streatham Dn Sdgs"], [0, 0, 1]) == [
        ("Streatham Shed", 3, 15), ("Streatham Dn Sdgs", 23, 25)]
    assert [n for n, _a, _b in names("Brighton", ["Platforms", "Brighton Wall Siding"], [0, 1])] == [
        "Brighton – Platforms", "Brighton Wall Siding"]
    assert [n for n, _a, _b in names("Three Bridges", ["Back Road", "Tilgate"], [0, 1, 1])] == [
        "Three Bridges – Back Road", "Three Bridges – Tilgate"]
    assert names("Hove Yard", ["Hove Yard"], [0, 0]) == [("Hove Yard", 3, 15)]


def test_siding_locations_get_names_written_out_in_full():
    """A siding location's name is made from its berths without their numbers and with the chart's short forms
    written out, and the built-in layout's names read the same way."""
    from rstools.berthing.layout import _name_from, load_default, tidy_name
    assert _name_from(["Plat1", "Plat 2", "Plat 3"]) == "Platforms"
    assert _name_from(["Sdg 1", "Sdg 2", "Sdg 3"]) == "Sidings"
    assert _name_from(["No 1 Down N", "No 2 Down N"]) == "Down North Sidings"
    assert _name_from(["No 1 Carriage", "No 3 Carriage"]) == "Carriage Sidings"
    assert _name_from(["1 Up Sdg", "2 Up Sdg"]) == "Up Sidings"
    assert _name_from(["Shed 1", "Shed 8"]) == "Shed"
    assert _name_from(["Middle Rd"]) == "Middle Road"
    assert tidy_name("Batt Pier Sdgs") == "Battersea Pier Sidings"
    assert tidy_name("Down Sdg S") == "Down Siding South"
    assert tidy_name("Sdg S") == "Siding South"
    names = {s.name: s.sections for s in load_default().sheets}
    assert names["Bognor"] == ["Platforms", "Sidings", "Middle Road"]
    assert names["Horsham"][3:] == ["Down North Sidings", "Carriage Sidings"]
    assert all(" to " not in n and "Sdg" not in n for secs in names.values() if len(secs) > 1 for n in secs)
    assert names["Brighton"] == ["Platforms", "Wall Sidings", "Down Sidings"]      # (Down Sidings: Q-029, 5.0.0)


def test_a_chart_read_back_keeps_each_siding_locations_tiploc():
    """A chart made from an XML names each siding location in its TIPLOC line as the XML does ('Hitchin Up
    Sdgs'); read back, its banner's name is written out ('Hitchin Up Sidings') and still finds that TIPLOC."""
    from rstools.berthing import auto
    from rstools.berthing.layout import Block, GridSheet
    sheet = GridSheet("Hitchin", preface=[("TIPLOC HITCHIN – Platforms", ""),
                                          ("TIPLOC HITCUS – Hitchin Up Sdgs", "")],
                      blocks=[Block("Plat 1", section=0), Block("1", section=1)],
                      sections=["Platforms", "Hitchin Up Sidings"])
    assert [auto.berth_tiploc(sheet, b) for b in sheet.blocks] == ["HITCHIN", "HITCUS"]


def test_two_siding_locations_on_a_sheet_never_share_a_name():
    """Names made without the berths' numbers could clash ('Sidings' twice); the berth list and the TIPLOC lines
    find a siding location by its name, so each keeps a name of its own."""
    from rstools.berthing.layout import Block, GridSheet, _name_from, _section_names
    sheet = GridSheet("Foo", blocks=[Block("Sdg 1", section=0), Block("Sdg 2", section=0),
                                     Block("Sdg 3", section=1), Block("Sdg 4", section=1)])
    assert _section_names(sheet, {}, 2) == ["Siding 1 to Siding 2", "Siding 3 to Siding 4"]
    two = GridSheet("Foo", blocks=[Block("A", section=0), Block("B", section=1)])
    assert _section_names(two, {0: "Up Sdgs", 1: "Up Sidings"}, 2) == ["Up Sdgs", "Up Sidings"]
    same = GridSheet("Foo", blocks=[Block("Siding", section=0), Block("Siding", section=1)])
    assert _section_names(same, {}, 2) == ["Siding", "Siding (2)"]
    assert _name_from(["Sdg 1 (BTN)", "Sdg 2 (BTN)"]) == "Sidings (BTN)"
    assert _name_from(["-", "-"]) == "- to -"


def test_a_chart_with_one_stray_cell_far_down_is_read_at_once(tmp_path):
    """One stray value in Excel's last row made a 5 KB chart take minutes and gigabytes to read: only rows that
    hold cells are walked, and rows with no cells between them still count as the berth's empty rows."""
    import time
    from rstools.berthing.layout import read_chart
    p = tmp_path / "tall.xlsx"
    wb = openpyxl.Workbook()
    wb.active.title = "Cover"
    wb.active["A1"] = "Berthing Chart"
    ws = wb.create_sheet("Brighton")
    ws.append(["Siding", "Capacity", "FRI FINISH", "SAT START"])
    ws["A2"] = "Plat 1"
    ws["A6"] = "Plat 2"                     # rows 3 to 5 have no cells at all: Plat 1 is four rows high
    ws.cell(1048576, 1, "x")
    wb.save(p)
    start = time.perf_counter()
    lay = read_chart(str(p))
    assert time.perf_counter() - start < 10
    sheet = next(s for s in lay.sheets if s.name == "Brighton")
    assert [(b.label, b.height) for b in sheet.blocks][0] == ("Plat 1", 4)
    assert sheet.blocks[1].label == "Plat 2"


def test_unit_stays_count_friday_night_once():
    """The chart shows Friday night first and last (layout.NIGHTS): one unit there every night is 7 stays, not 8."""
    from rstools.berthing.layout import Block, Cell, GridSheet, Layout
    blk = Block("Plat 1")
    row = []
    for _night in range(8):
        row += [Cell("4 377"), Cell("5A01 05+00")]
    blk.units = {0: row}
    assert engine._count(Layout("x", sheets=[GridSheet("Brighton", blocks=[blk])])) == 7


def test_a_typed_chart_name_ending_xlsx_is_not_doubled(tmp_path):
    assert os.path.basename(engine._out(str(tmp_path), "My chart.xlsx", "x")) == "My chart.xlsx"
    assert os.path.basename(engine._out(str(tmp_path), "", "Default name")) == "Default name.xlsx"


def test_berthing_picks_a_days_diagram_by_the_shared_rule(tmp_path):
    """Two LTP versions of BI1 running on one day in one XML: the first of equals is kept, as
    statspack.model.on_day keeps it (berthing kept the last); a later XML still wins over an earlier one."""
    from rstools.berthing.stays import _choose
    from rstools.statspack.model import on_day
    trains = [train("5H73BV", "1", [("HOVE", "01:50:00", "BRGHTN", "02:02:00", "", "1")]),
              train("5H74BV", "9", [("HOVE", "22:50:00", "BRGHTN", "23:02:00", "", "2")])]
    main = diagram(1, "387/3", [("HOVE", "01:50:00", "BRGHTN", "02:02:00", "5H73BV", "1", [])], "Stabld")
    main = main.replace('daysrun=', 'startdate="2026-12-13" enddate="2027-05-15" daysrun=')
    week = diagram(1, "387/3", [("HOVE", "22:50:00", "BRGHTN", "23:02:00", "5H74BV", "9", [])], "Stabld")
    week = week.replace('daysrun=', 'startdate="2026-12-20" enddate="2026-12-26" daysrun=')
    p = tmp_path / "tie.xml"
    p.write_text(xml(trains, [main, week]))
    x = read_xml(str(p))
    shared = next(d for d in on_day(x.diagrams, 0)[0] if d.key == "BI1")
    assert _choose([x])[(0, "BI1")] is shared and shared.moves[-1].train == "5H73BV"
    later = read_xml(str(p), 1)
    assert _choose([x, later])[(0, "BI1")].source == 1


def test_a_round_takes_the_first_colour_the_chart_does_not_use(data):
    """Stage 12 (a parked gap): one default for the window and the command line, Light green on a chart with no
    round yet, then the next preset colour no cell uses."""
    first = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data))
    assert engine.unused_colour(first.chart) == "92D050"
    trains, diagrams = base_plan(arrive="02:10:00")
    (data / "plan2.xml").write_text(xml(trains, diagrams))
    second = engine.add_round(first.chart, [str(data / "plan.xml")], [str(data / "plan2.xml")],
                              engine.unused_colour(first.chart), str(data), "", "Proof 2")
    assert engine.unused_colour(second.chart) == "FFFF00"                 # (Light green taken: Yellow next)


def test_a_unit_that_goes_out_in_place_of_one_leaves_no_gap():
    """(17 Dec 2026, the owner: a gap between the top and bottom portions at Bognor in leaf fall) a coupled pair
    comes in on Monday night; its rear unit leaves from another road (arrival only here) and a unit with no arrival
    here goes out with the front unit. The unit that goes out shares the rear unit's row: their cells do not meet."""
    from rstools.berthing import chart
    from rstools.berthing.stays import End, Stay

    def end(day, time, train, group, coupled):
        return End(day, time, train, "S2", True, False, (0, group), list(coupled))
    came = end(0, 3600, "5A01", "in", ["BI1", "BI2"])
    went = end(1, 18000, "5A02", "out", ["BI1", "BI9"])
    front = Stay("BI1", "377/4", "SDG", "S2", 0, 1, came, went)
    rear = Stay("BI2", "377/4", "SDG", "S2", 0, 1, came, None, only="in")
    instead = Stay("BI9", "377/4", "SDG", "S2", 0, 1, came, went, only="out")
    assert chart._offsets([front, rear, instead]) == [0, 1, 1]
    # two units that come in and go out together never share a row
    both = Stay("BI3", "377/4", "SDG", "S2", 0, 1, came, went)
    assert chart._offsets([front, both]) == [0, 1]


def test_stage14_the_built_in_chart_has_the_owner_s_corrections_q029():
    """Q-029 (the owner, 17 Dec 2026: all 21, from the rule book and the TPRs; Ore Siding has no stabling)."""
    from rstools.berthing import layout as L
    from rstools.berthing.mapping import load, norm
    sheets = {s.name: s for s in L.load_default().sheets}

    def berth(sheet, label):
        return next(b for b in sheets[sheet].blocks if b.label == label)

    def says(b):
        return " ".join(t for a, c in b.notes.values() for t in (a, c)) + " " + " ".join(b.data_notes.values())
    assert "No 3 Carriage" not in [b.label for b in sheets["Horsham"].blocks]               # out of use
    assert berth("Horsham", "No 2 Carriage").capacity == "8/4" and "More Than 8" in says(berth("Horsham", "Down Sdg S"))
    assert {berth("Three Bridges", f"Tilgate No {n}").capacity for n in range(1, 6)} == {"8"}
    assert {berth("Brighton", f"Plat {n}").capacity for n in range(1, 9)} == {"12"}
    assert [b.label for b in sheets["Brighton"].blocks][-2:] == ["Down Sdg No 1", "Down Sdg No 2"]
    assert {berth("St Leonards", str(n)).capacity for n in range(1, 5)} == {"12"}
    assert {berth("Tattenham Corner", f"Platform {n}").capacity for n in range(1, 4)} == {"8"}
    assert "LE" in says(berth("Oxted", "3")).split() and "CE" not in says(berth("Oxted", "3")).split()
    assert "LE" in says(berth("Dorking", "Down Sdg")).split() and "No Permissive" in says(berth("Dorking", "Down Sdg"))
    # (Victoria P15: the owner, 22 Dec 2026, "Victoria P15 is 12 cars", in place of the rule book's 10)
    assert berth("Victoria", "Plat 15").capacity == "12" and berth("Stew Lane Berth Siding", "1").capacity == "10"
    assert [b.label for b in sheets["Haywards Heath"].blocks] == ["Plat 1", "Plat 4", "Down Siding"]
    listed = load(os.path.join(os.path.dirname(os.path.abspath(__file__)), "no-such-list.csv")).sheets
    assert listed[norm("Haywards Heath")][norm("Plat 4")].tiploc == "HYWRDSH"
    assert listed[norm("Hove Yard")][norm("Up Loop (Plat 1)")].tiploc == "HOVE"
    # (5.0.20) Brighton Down Siding, the Thameslink top yard: No 1 is roads 1N and 1S, No 2 is road 2
    assert (listed[norm("Brighton")][norm("Down Sdg No 1")].tiploc,
            listed[norm("Brighton")][norm("Down Sdg No 1")].codes) == ("BRGHTTY", ("1N", "1S"))
    assert listed[norm("Brighton")][norm("Down Sdg No 2")].codes == ("2",)
    assert norm("No 3 Carriage") not in listed[norm("Horsham")]


# ---- 18 Dec 2026: the owner's sweep (no unit linked flags, notes per day code, where trains start and end) ----
def _bx(diagrams):
    from rstools.berthing.xmlread import BerthXML
    return BerthXML("made-up.xml", "", "", {}, {}, diagrams)


def _ud(key, day, moves, notes=(), fleet="377"):
    from rstools.berthing.xmlread import UnitDiagram
    return UnitDiagram(key, fleet, {day}, "L", 0, moves=list(moves), notes=list(notes))


def _mv(train, key, origin, dest, dep, arr):
    from rstools.berthing.xmlread import Move
    return Move(train, key, origin, dest, dep, arr, [])


def test_a_diagram_with_a_note_per_day_code_follows_the_one_for_its_day():
    from rstools.berthing.stays import WEEK, next_note
    notes = ["HE321 05:45SO (R)", "HE321 06:45MSX (R)"]
    m, day = next_note(notes, 0, WEEK)                  # Monday: Tuesday's, not Saturday's
    assert m is not None and m.group(5) == "MSX" and day == 1
    m, day = next_note(notes, 4, WEEK)                  # Friday: Saturday's
    assert m is not None and m.group(5) == "SO" and day == 5
    assert next_note(["Stabld"], 0, WEEK) == (None, None)
    came = _ud("HE308", 0, [_mv("5A01", "t1", "AAA", "BBB", 70000, 80000)], notes)
    goes = _ud("HE321", 1, [_mv("5A02", "t2", "BBB", "CCC", 20000, 21000)])
    b = build([_bx([came, goes])])
    stay = next(s for s in b.stays if s.unit == "HE308")
    assert stay.depart is not None and stay.depart.unit == "HE321" and stay.depart.day == 1
    assert not any(s.flag for s in b.alone)             # (Monday's own departure: Sunday is not in the XML)


def test_a_train_out_names_where_it_ends_not_a_signal_on_the_way():
    from rstools.berthing.stays import came_from, goes_to
    d = _ud("BI108", 5, [_mv("5B14", "k", "BOGNSID", "BOGNS55", 26940, 27000),
                         _mv("5B14", "k", "BOGNS55", "BOGNORR", 27000, 27100),
                         _mv("1B19", "j", "BOGNORR", "HORSHAM", 28000, 31000)])
    assert goes_to(d, 0) == "BOGNORR" and goes_to(d, 2) == "HORSHAM"
    assert came_from(None, d, 1) == "BOGNSID" and came_from(None, d, 2) == "BOGNORR"
    came = _ud("BI109", 4, [_mv("5B70", "a", "BOGNORR", "BOGNSID", 80000, 81000)], ["BI108 07+29SO (R)"])
    b = build([_bx([came, d])])
    stay = next(s for s in b.stays if s.unit == "BI109")
    assert stay.depart is not None and stay.depart.place == "BOGNORR"


def test_a_departure_after_a_day_the_xml_leaves_out_is_not_flagged():
    # only Wednesday's diagrams: who comes in on Tuesday night is not known, so nothing is flagged
    b = build([_bx([_ud("BI1", 2, [_mv("2K05", "a", "BOGNORR", "BRHM", 19680, 20000)], ["Stabld"])])])
    assert [(s.before, s.flag) for s in b.alone] == [(1, "")]
    # with Tuesday there and nothing leading to it, it is (a unit stabled at Bognor Regis would form it: Barnham)
    tue = _ud("BI9", 1, [_mv("2K01", "b", "BOGNORR", "BRHM", 70000, 71000)], ["Stabld"])
    b = build([_bx([tue, _ud("BI1", 2, [_mv("2K05", "a", "BOGNORR", "BRHM", 19680, 20000)])])])
    flagged = [s for s in b.alone if s.unit == "BI1"]
    assert [s.before for s in flagged] == [-1] and flagged[0].flag.startswith("Leaves on 2K05")


def test_a_unit_standing_several_days_counts_every_standing_diagram():
    # Friday to Sunday each stands and names Monday's working directly ('BI17 04+53MO')
    stands = [_ud(k, day, [], ["BI17 04+53MO (F)"]) for k, day in (("BI16", 4), ("BI16", 5), ("BI15", 6))]
    thu = _ud("BI26", 3, [_mv("5A05", "x", "LOVRSWS", "BTN", 80000, 84900)], ["Stabld"])     # (not at HYWRDSN)
    mon = _ud("BI17", 0, [_mv("5A93", "y", "HYWRDSN", "BTN", 17580, 19000)])
    b = build([_bx([thu, mon] + stands)])
    s = next(s for s in b.alone if s.unit == "BI17")
    assert s.stood == 3 and s.first_night == 4 and s.before == -1 and s.flag


def test_split_diagrams_that_form_one_running_the_whole_timetable_both_link_to_it():
    # BI1 runs to mid-September and BI2 from then on; each ends at Bognor on Monday night and forms Tuesday's BI5,
    # which runs the whole timetable: two units on dates that never meet, not a clash
    import dataclasses

    def mon(key, start, end, at=80000):
        d = _ud(key, 0, [_mv("2K01", key, "BRHM", "BOGNORR", at, at + 1000)], ["BI5 05:30MSX (R)"])
        return dataclasses.replace(d, start=start, end=end)
    tue = dataclasses.replace(_ud("BI5", 1, [_mv("2K05", "a", "BOGNORR", "BRHM", 19800, 21000)]),
                              start="2027-05-16", end="2027-12-11")
    b = build([_bx([mon("BI1", "2027-05-16", "2027-09-15"), mon("BI2", "2027-09-16", "2027-12-11", 82000), tue])])
    linked = sorted(s.unit for s in b.stays if s.depart is not None and s.depart.unit == "BI5")
    assert linked == ["BI1", "BI2"] and not any("another" in w for w in b.warnings)
    # arriving at the same time, they are one stay with each one's dates
    b = build([_bx([mon("BI1", "2027-05-16", "2027-09-15"), mon("BI2", "2027-09-16", "2027-12-11"), tue])])
    joined = [s for s in b.stays if s.depart is not None and s.depart.unit == "BI5"]
    assert [[k for k, _r in s.versions] for s in joined] == [["BI1", "BI2"]]
    # dates that meet: still two units for one diagram, so the second is a clash
    b = build([_bx([mon("BI1", "2027-05-16", "2027-09-15"), mon("BI2", "2027-09-01", "2027-12-11", 82000), tue])])
    linked = [s.unit for s in b.stays if s.depart is not None and s.depart.unit == "BI5"]
    assert linked == ["BI1"] and any("another" in w for w in b.warnings)


def test_a_departure_another_date_version_forms_is_not_flagged():
    # BI1 forms BI5 to mid-September and BI6 after: the week shows BI1's first version, so BI6 has no unit linked,
    # but it is formed, so it is not flagged and its hover note says by what
    import dataclasses
    from rstools.berthing.chart import about

    def v(key, day, moves, notes, start, end):
        return dataclasses.replace(_ud(key, day, moves, notes), start=start, end=end)
    a1 = v("BI1", 0, [_mv("2K01", "x", "BRHM", "BOGNORR", 80000, 81000)], ["BI5 05:30MSX (R)"], "2027-05-16",
           "2027-09-15")
    a2 = v("BI1", 0, [_mv("2K01", "x", "BRHM", "BOGNORR", 80000, 81000)], ["BI6 06:30MSX (R)"], "2027-09-16",
           "2027-12-11")
    b5 = v("BI5", 1, [_mv("2K05", "a", "BOGNORR", "BRHM", 19800, 21000)], [], "2027-05-16", "2027-09-15")
    b6 = v("BI6", 1, [_mv("2K07", "b", "BOGNORR", "BRHM", 23400, 24000)], [], "2027-09-16", "2027-12-11")
    b = build([_bx([a1, a2, b5, b6])])
    s = next(s for s in b.alone if s.unit == "BI6")
    assert not s.flag and s.fed == ("BI1", (("2027-09-16", "2027-12-11"),))
    assert about(s).issue == "Leaves on 2K07, formed by BI1 (16/09/27 to 11/12/27)."
    # with no such version, it is flagged
    b = build([_bx([a1, b5, b6])])
    assert next(s for s in b.alone if s.unit == "BI6").flag.startswith("Leaves on 2K07, but no unit")
    # an LTP version the shown STP version replaces on the same dates is not another split: still flagged
    ltp = dataclasses.replace(a2, plan="L", start="2027-05-16", end="2027-09-15")
    b = build([_bx([dataclasses.replace(a1, plan="S"), ltp, b5, b6])])
    assert next(s for s in b.alone if s.unit == "BI6").flag.startswith("Leaves on 2K07, but no unit")


def test_a_dated_chart_across_a_timetable_change():
    # the old timetable ends on Saturday 12/12/26, the new one starts on Sunday 13/12
    import dataclasses
    import datetime as dt
    from rstools.berthing.stays import Calendar
    from rstools.berthing.xmlread import BerthXML

    def new(d):
        return dataclasses.replace(d, source=1, start="2026-12-13", end="2027-05-15")

    def gone(d):
        return dataclasses.replace(d, start="2026-05-17", end="2026-12-12")
    old = [gone(_ud("BI1", 5, [_mv("2K01", "a", "BRHM", "BOGNORR", 82800, 83400)], ["BI2 05+00 (R)"])),    # first
           gone(_ud("BI4", 5, [_mv("2K03", "b", "BRHM", "HOVE", 82000, 82600)], ["BI5 05+30MO (R)"]))]   # old Mon
    fresh = [new(_ud("BI2", 6, [_mv("2K05", "c", "BOGNORR", "BRHM", 18000, 19000)])),
             new(_ud("BI6", 6, [_mv("2K07", "d", "BRHM", "HOVE", 80000, 80600)], ["BI5 05+30 (R)"])),  # its own
             new(_ud("BI5", 0, [_mv("2K09", "e", "HOVE", "BRHM", 19800, 20400)])),
             new(_ud("BI8", 6, [_mv("2K11", "f", "LEWES", "BRHM", 21600, 22000)])),
             new(_ud("BI7", 5, [_mv("2K13", "g", "BRHM", "LEWES", 82000, 82600)], ["BI8 06+00 (R)"]))]
    xs = [BerthXML("old.xml", "2026-05-17", "2026-12-12", {}, {}, old),
          BerthXML("new.xml", "2026-12-13", "2027-05-15", {}, {}, fresh)]
    b = build(xs, cal=Calendar([dt.date(2026, 12, 11) + dt.timedelta(i) for i in range(10)]))   # Fri 11/12 on
    linked = {(s.unit, s.depart.unit) for s in b.stays if s.depart is not None}
    assert ("BI1", "BI2") in linked                       # the last night ties to the new first morning
    assert ("BI6", "BI5") in linked and ("BI4", "BI5") not in linked    # the new plan's own Sunday forms it
    assert next(s for s in b.stays if s.unit == "BI4").nights == 1
    assert not any("another" in w for w in b.warnings)
    lewes = next(s for s in b.alone if s.unit == "BI8" and s.depart.day == 2)
    assert not lewes.flag and lewes.before == 1           # formed by the new Saturday, which does not run yet


def _yard_chart(tmp_path, trains, diagrams, extra=None):
    """A chart of the plan (and an STP XML `extra`: (trains, diagrams)) and its Hove Yard sheet's Siding 3 rows:
    Monday FINISH and Tuesday START, top down."""
    (tmp_path / "plan.xml").write_text(xml(trains, diagrams))
    paths = [str(tmp_path / "plan.xml")]
    if extra:
        (tmp_path / "stp.xml").write_text(xml(*extra))
        paths.append(str(tmp_path / "stp.xml"))
    make_chart(str(tmp_path / "chart.xlsx"))
    r = engine.generate(paths, str(tmp_path / "chart.xlsx"), str(tmp_path))
    hv = openpyxl.load_workbook(r.chart)["Hove Yard"]
    top = row_of(hv, "Siding 3")
    return [(hv.cell(top + i, 9).value or "", hv.cell(top + i, 10).value or "") for i in range(3)]


def _in(num, hc, key, arr, note, coupled=()):
    """A unit coming into Hove Yard road S3 from Hove on train hc (key), arriving at arr."""
    return diagram(num, "377/4", [("HOVE", "20:00:00", "HOVEY36", arr, hc, key, list(coupled))], note)


def _out(num, hc, key, dep, coupled=()):
    return diagram(num, "377/4", [("HOVEY36", dep, "HOVE", dep, hc, key, list(coupled))], "Stabld")


def test_units_that_leave_together_stay_together_though_they_came_in_apart(tmp_path):
    """(18 Dec 2026, the owner: units that are attached stay together) BI2 and BI3 come in together and BI7 on its
    own; BI7 leaves in front of BI2, BI3 later. Ordered by arrival alone, BI3 stood between the two units of the
    05+23 and the time went on the rear unit."""
    trains = [train("5S01BR", "1", [("HOVE", "20:00:00", "HOVEY36", "21:05:00", "4", "S3")]),
              train("5S39BR", "2", [("HOVE", "20:00:00", "HOVEY36", "23:35:00", "4", "S3")]),
              train("5S40BR", "3", [("HOVEY36", "05:23:00", "HOVE", "05:30:00", "S3", "4")]),
              train("5S41BR", "4", [("HOVEY36", "08:00:00", "HOVE", "08:05:00", "S3", "4")])]
    diagrams = [_in(7, "5S01BR", "1", "21:05:00", "BI70 05+23 (F)"),
                _in(2, "5S39BR", "2", "23:35:00", "BI20 05+23 (R)", [2, 3]),
                _in(3, "5S39BR", "2", "23:35:00", "BI31 08+00", [2, 3]),
                _out(70, "5S40BR", "3", "05:23:00", [70, 20]), _out(20, "5S40BR", "3", "05:23:00", [70, 20]),
                _out(31, "5S41BR", "4", "08:00:00")]
    assert _yard_chart(tmp_path, trains, diagrams) == [("4 377 21+05", "(4 377) 05+23"),     # BI7, the front
                                                       ("(4 377) 23+35", "(4 377)"),         # BI2
                                                       ("(4 377)", "4 377 08+00")]           # BI3


def test_a_departure_no_unit_is_linked_into_goes_beside_its_train(tmp_path):
    """The front unit of the 05+23 has no unit linked into it; it goes in the empty START cell just above the rear
    one, which BI2 forms, not in the first empty cell on the road (two rows away)."""
    trains = [train("5S01BR", "1", [("HOVE", "20:00:00", "HOVEY36", "21:05:00", "4", "S3")]),
              train("5S38BR", "2", [("HOVE", "20:00:00", "HOVEY36", "23:50:00", "4", "S3")]),
              train("5S39BR", "5", [("HOVE", "20:00:00", "HOVEY36", "23:55:00", "4", "S3")]),
              train("5S40BR", "3", [("HOVEY36", "05:23:00", "HOVE", "05:30:00", "S3", "4")])]
    diagrams = [_in(2, "5S01BR", "1", "21:05:00", "BI20 05+23 (R)"), _in(5, "5S38BR", "2", "23:50:00", "Stabld"),
                _in(6, "5S39BR", "5", "23:55:00", "Stabld"),
                _out(70, "5S40BR", "3", "05:23:00", [70, 20]), _out(20, "5S40BR", "3", "05:23:00", [70, 20])]
    assert _yard_chart(tmp_path, trains, diagrams) == [("4 377 23+55", ""), ("4 377 23+50", "(4 377) 05+23"),
                                                       ("4 377 21+05", "(4 377)")]


def test_units_of_an_ltp_and_an_stp_diagram_on_one_train_are_coupled(tmp_path):
    """Each export numbers its trains its own way, so BI3's STP diagram names the 5S39BR by another trainKey (and
    the STP moves it to road S4): BI2 and BI3 are still one train, on one road, in the chart and the next-day
    check alike."""
    from rstools.berthing import nextday
    trains = [train("5S39BR", "2", [("HOVE", "20:00:00", "HOVEY36", "23:35:00", "4", "S3")]),
              train("5S40BR", "3", [("HOVEY36", "05:23:00", "HOVE", "05:30:00", "S3", "4")])]
    diagrams = [_in(2, "5S39BR", "2", "23:35:00", "BI20 05+23", [2, 3]),
                _in(3, "5S39BR", "2", "23:35:00", "BI30 05+23", [2, 3]),
                _out(20, "5S40BR", "3", "05:23:00", [20, 30]), _out(30, "5S40BR", "3", "05:23:00", [20, 30])]
    stp = ([train("5S39BR", "92", [("HOVE", "20:00:00", "HOVEY36", "23:35:00", "4", "S4")], plan="S"),
            train("5S40BR", "93", [("HOVEY36", "05:23:00", "HOVE", "05:30:00", "S4", "4")], plan="S")],
           [diagram(3, "377/4", [("HOVE", "20:00:00", "HOVEY36", "23:35:00", "5S39BR", "92", [2, 3])], "BI30 05+23",
                    plan="S"),
            diagram(30, "377/4", [("HOVEY36", "05:23:00", "HOVE", "05:30:00", "5S40BR", "93", [20, 30])], "Stabld",
                    plan="S")])
    (tmp_path / "ltp.xml").write_text(xml(trains, diagrams))
    (tmp_path / "stp.xml").write_text(xml(*stp))
    xs = [read_xml(str(tmp_path / "ltp.xml"), 0), read_xml(str(tmp_path / "stp.xml"), 1)]
    b = build(xs)
    front, rear = (next(s for s in b.stays if s.unit == u and s.first_night == 0) for u in ("BI2", "BI3"))
    assert front.arrive.group == rear.arrive.group and front.depart.group == rear.depart.group
    assert front.plat == rear.plat == "S4" and front.depart.plat == rear.depart.plat == "S4"   # the STP's road
    best, trs = nextday.chosen(xs)
    leaving = [e for e in nextday.events(best, trs, nextday.Places(), lambda t, loc, a: "")
               if not e.arriving and e.loc == "HOVEY36" and e.day == 1]
    assert [[k for k, _f in e.units] for e in leaving] == [["BI20", "BI30"]]             # one train, not two


def test_a_note_for_a_diagram_that_does_not_run_gives_way_to_one_that_does():
    """(18 Dec 2026, the owner: no false notes) one note per day code: where the soonest names a diagram that does
    not run on that day, the unit follows the next note rather than being shown with no next working. Of two notes
    for the same day, the one whose day code names it comes first."""
    from rstools.berthing.stays import WEEK, next_note
    notes = ["BI20 05+23SO", "BI21 06:00MO"]
    m, day = next_note(notes, 4, WEEK)                    # Friday: Saturday's comes soonest
    assert (m.group(1) + m.group(2), day) == ("BI20", 5)
    m, day = next_note(notes, 4, WEEK, lambda d, k: (d, k) != (5, "BI20"))      # BI20 does not run on Saturday
    assert (m.group(1) + m.group(2), day) == ("BI21", 0)
    m, day = next_note(["BI8 05:00", "BI9 06:00SO"], 4, WEEK)
    assert (m.group(1) + m.group(2), day) == ("BI9", 5)
    m, day = next_note(["Stabld\nBI8 05:00TO"], 0, WEEK)  # (a note on a line of its own in the text)
    assert (m.group(1) + m.group(2), day) == ("BI8", 1)


def _notes(path):
    return [str(r[0]) for r in openpyxl.load_workbook(path)["Notes"].iter_rows(values_only=True) if r and r[0]]


def test_maint_units_are_left_off_the_chart_unless_asked_for(tmp_path):
    """(18 Dec 2026, the owner) a MAINT diagram's move out of Hove Yard (no unit is linked into it) is not on the
    chart or in its Notes by default; with maint it is shown, as planned."""
    trains = [train("5S01BR", "1", [("HOVE", "20:00:00", "HOVEY36", "21:05:00", "4", "S3")]),
              train("5S40BR", "3", [("HOVEY36", "05:23:00", "HOVE", "05:30:00", "S3", "4")]),
              train("5Y01GQ", "9", [("HOVEY36", "04:00:00", "HOVE", "04:05:00", "S3", "4")])]
    diagrams = [_in(7, "5S01BR", "1", "21:05:00", "BI70 05+23"), _out(70, "5S40BR", "3", "05:23:00"),
                diagram(9001, "MAINT", [("HOVEY36", "04:00:00", "HOVE", "04:05:00", "5Y01GQ", "9", [])], "Stabld")]
    (tmp_path / "plan.xml").write_text(xml(trains, diagrams))
    make_chart(str(tmp_path / "chart.xlsx"))

    def made(name, **kw):
        r = engine.generate([str(tmp_path / "plan.xml")], str(tmp_path / "chart.xlsx"), str(tmp_path), name, **kw)
        hv = openpyxl.load_workbook(r.chart)["Hove Yard"]
        cells = [str(c.value) for row in hv.iter_rows() for c in row if c.value]
        return cells, _notes(r.chart)
    cells, notes = made("plain")
    assert not any("MAINT" in c for c in cells) and not any("BI9001" in n for n in notes)
    cells, notes = made("maint", maint=True)
    assert any("MAINT" in c for c in cells) and any("BI9001" in n for n in notes)


def test_a_departure_a_stabled_unit_can_form_is_not_flagged(tmp_path):
    """(18 Dec 2026, the owner: no false errors) BI7 ends at Hove Yard road S3 with 'Stabld' and BI70 leaves road S3
    the next morning with no unit linked into it in Attune's notes: Attune balances stock by place, so BI7 forms
    it. The departure is shown as planned, without the light orange fill, and listed apart in the Notes."""
    trains = [train("5S01BR", "1", [("HOVE", "20:00:00", "HOVEY36", "21:05:00", "4", "S3")]),
              train("5S40BR", "3", [("HOVEY36", "05:23:00", "HOVE", "05:30:00", "S3", "4")])]
    diagrams = [_in(7, "5S01BR", "1", "21:05:00", "Stabld"), _out(70, "5S40BR", "3", "05:23:00")]
    (tmp_path / "plan.xml").write_text(xml(trains, diagrams))
    b = build([read_xml(str(tmp_path / "plan.xml"))])
    out = [s for s in b.alone if s.first_night == 0 and s.loc == "HOVEY36"]
    assert [(s.unit, s.stabled, s.flag) for s in out] == [("BI70", ("BI7", "S3", 0), "")]
    make_chart(str(tmp_path / "chart.xlsx"))
    r = engine.generate([str(tmp_path / "plan.xml")], str(tmp_path / "chart.xlsx"), str(tmp_path))
    notes = _notes(r.chart)
    assert "Departures formed by a unit stabled there:" in notes
    assert not any("no unit is linked into it: no diagram" in n for n in notes)
    assert any("BI7 (377/4) ends here on road S3 on Monday night with no next working ('Stabld')" in n
               for n in notes)
    # a unit of another type does not form it
    diagrams = [diagram(7, "387/3", [("HOVE", "20:00:00", "HOVEY36", "21:05:00", "5S01BR", "1", [])], "Stabld"),
                _out(70, "5S40BR", "3", "05:23:00")]
    (tmp_path / "plan.xml").write_text(xml(trains, diagrams))
    b = build([read_xml(str(tmp_path / "plan.xml"))])
    assert [(s.stabled, bool(s.flag)) for s in b.alone if s.first_night == 0 and s.loc == "HOVEY36"] == \
        [(None, True)]


def test_of_two_notes_for_one_day_the_working_from_the_same_siding_is_taken(tmp_path):
    """(18 Dec 2026) BI7 has a note for each date split, 'BI50 07+17' and 'BI20 06+31'; on the dates shown BI50
    leaves from Brighton and BI20 from Hove Yard, where BI7 berths: BI20 is its next working, not the first note's
    (which showed the unit starting away from its berth and BI20 with no unit linked into it)."""
    trains = [train("5S01BR", "1", [("HOVE", "20:00:00", "HOVEY36", "21:05:00", "4", "S3")]),
              train("5S40BR", "3", [("HOVEY36", "06:31:00", "HOVE", "06:36:00", "S3", "4")]),
              train("2S50BS", "5", [("BRGHTN", "07:17:00", "HOVE", "07:22:00", "1", "")])]
    diagrams = [_in(7, "5S01BR", "1", "21:05:00", "BI50 07+17\nBI20 06+31"), _out(20, "5S40BR", "3", "06:31:00"),
                diagram(50, "377/4", [("BRGHTN", "07:17:00", "HOVE", "07:22:00", "2S50BS", "5", [])], "Stabld")]
    (tmp_path / "plan.xml").write_text(xml(trains, diagrams))
    b = build([read_xml(str(tmp_path / "plan.xml"))])
    stay = next(s for s in b.stays if s.unit == "BI7" and s.first_night == 0)
    assert stay.depart is not None and stay.depart.unit == "BI20"
    assert not any(s.unit == "BI20" and s.only == "out" for s in b.alone)


def test_audit5_a_round_shows_the_part_the_chart_was_made_with(tmp_path, monkeypatch):
    """STK-8: another operator's date split, not on the chart, moved the main part for a round only, so the round's
    chart showed other times than the chart made from the same XML."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))

    def dates(text, start, end):
        return text.replace("<unitDiagram ", f'<unitDiagram startdate="{start}" enddate="{end}" ', 1)
    trains, _ = base_plan()
    trains += [train("5B01TL", "20", [("STPX", "23:00:00", "BEDFDM", "23:59:00", "", "3")]),
               train("5B09TL", "29", [("STPX", "22:00:00", "BEDFDM", "22:59:00", "", "3")])]
    diagrams = [dates(diagram(1, "387/3", [("HOVE", "01:50:00", "BRGHTN", arr, "5H73BV", "1", [])], "BI10 05:00"), a, b)
                for arr, a, b in (("02:02:00", "2026-12-13", "2027-02-20"), ("02:10:00", "2027-02-21", "2027-05-15"))]
    diagrams.append(diagram(10, "387/3", [("BRGHTN", "05:00:00", "HOVE", "05:05:00", "2S02BS", "2", [])], "Stabld"))
    for n in range(50, 62):
        for train_, at, to, a, b in (("5B01TL", "23:00:00", "23:59:00", "2026-12-13", "2027-04-17"),
                                     ("5B09TL", "22:00:00", "22:59:00", "2027-04-18", "2027-05-15")):
            key = "20" if train_ == "5B01TL" else "29"
            diagrams.append(dates(diagram(n, "700/0", [("STPX", at, "BEDFDM", to, train_, key, [])], "Stabld",
                                          depot="BF"), a, b))
    plan = tmp_path / "plan.xml"
    plan.write_text(xml(trains, diagrams))
    first = engine.generate([str(plan)], out_dir=str(tmp_path), name="first")
    round_ = engine.add_round(first.chart, [str(plan)], [str(plan)], "92D050", str(tmp_path), name="round")

    def cells(path):
        ws = openpyxl.load_workbook(path)["Brighton"]
        return [[c.value for c in row] for row in ws.iter_rows(min_row=3)]
    assert any("02+10" in str(c) for row in cells(first.chart) for c in row)
    assert cells(round_.chart) == cells(first.chart)


def test_audit5_a_detach_missing_in_the_day_does_not_fill_the_nights_cell(tmp_path):
    """STK-20: a unit with no DETACH at platform 1 at 11:00 had its cell on platform 7 that night filled for it."""
    from rstools.berthing import activities as A
    trains = [train("1A01BS", "1", [("VIC", "09:00:00", "BRGHTN", "10:00:00", "", "1")]),
              train("2B02BS", "2", [("BRGHTN", "11:00:00", "HOVE", "11:05:00", "1", "")]),
              train("5C03BS", "3", [("HOVE", "22:50:00", "BRGHTN", "23:00:00", "", "7")]),
              train("1D04BS", "4", [("BRGHTN", "05:22:00", "VIC", "06:30:00", "7", "")]),
              train("1E05BS", "5", [("BRGHTN", "12:00:00", "VIC", "13:00:00", "1", "")])]
    together = [("VIC", "09:00:00", "BRGHTN", "10:00:00", "1A01BS", "1", [7, 8])]
    diagrams = [diagram(7, "377/4", [*together, ("BRGHTN", "11:00:00", "HOVE", "11:05:00", "2B02BS", "2", []),
                                     ("HOVE", "22:50:00", "BRGHTN", "23:00:00", "5C03BS", "3", [])], "BI70 05:22",
                        act="STABLD"),
                diagram(70, "377/4", [("BRGHTN", "05:22:00", "VIC", "06:30:00", "1D04BS", "4", [])], "Stabld",
                        act="STABLD"),
                diagram(8, "377/4", [*together, ("BRGHTN", "12:00:00", "VIC", "13:00:00", "1E05BS", "5", [])],
                        "Stabld", act="STABLD")]
    path = tmp_path / "p.xml"
    path.write_text(xml(trains, diagrams), encoding="utf-8")
    from rstools.berthing import engine
    _xmls, berthing = engine._stays([str(path)], lambda m: None)
    engine._mark_activities(_xmls, None, berthing, {A.DETACH: "FFC000"})
    night = [s for s in berthing.stays if s.unit == "BI7"]
    assert night and all(s.marks == ("", "") for s in night)


def test_audit5_an_stp_file_dated_past_the_ltps_end_makes_no_date_split(tmp_path):
    """STK-23: the weeks after the LTP's end counted as a part of the timetable with no diagrams."""
    from rstools.berthing import engine
    paths = []
    for name, plan, start, end in (("l", "L", "2026-12-13", "2027-05-15"), ("s", "S", "2027-05-01", "2027-06-12")):
        path = tmp_path / f"{name}.xml"
        text = xml(*base_plan(plan=plan), start=start, end=end).replace('type="L"', f'type="{plan}"')
        path.write_text(text.replace("<unitDiagram ", f'<unitDiagram startdate="{start}" enddate="{end}" '),
                        encoding="utf-8")
        paths.append(str(path))
    assert len(engine.date_spans([engine.read_xml(p, i) for i, p in enumerate(paths)])) == 1


def test_audit5_saving_each_part_finds_them_with_the_chart_chosen_as_its_layout(tmp_path, monkeypatch):
    """STK-18: the parts were found from the built-in layout, the chart made from the chosen one, and it stopped."""
    from rstools.berthing import engine
    path = tmp_path / "p.xml"
    path.write_text(xml(*base_plan()), encoding="utf-8")
    seen = []
    real = engine.on_chart
    monkeypatch.setattr(engine, "on_chart", lambda x, op, layout, table: (seen.append(layout), real(x, op, layout,
                                                                                                   table))[1])
    make_chart(tmp_path / "mine.xlsx")
    engine.each_part([str(path)], lambda part: engine.Result("c.xlsx", "", "", [], []), "SNGX",
                     layout_path=str(tmp_path / "mine.xlsx"))
    assert "Lovers Walk" not in [s.name for s in seen[0].sheets] and len(seen[0].sheets) < 5


def test_the_splits_reports_parts_tab_prints_one_a3_page_wide():
    """Its columns came to 429 characters, two A3 pages across at 60%; the text wraps in the narrower ones."""
    from rstools.berthing import splitcheck
    from rstools.timetable.xlstyle import A3_WIDE, add_sheet, new_workbook
    words = "Diagram SL101 works 1A05 in place of 1A03, " * 6
    row = [words if h in ("What changes", "Area", "Service groups") else "x" for h in splitcheck.PART_HEADERS]
    ws = add_sheet(new_workbook(), "Parts", ["Part"] + splitcheck.PART_HEADERS, [["Leaf fall"] + row],
                   [24] + splitcheck.PART_WIDTHS)
    assert len(splitcheck.PART_WIDTHS) == len(splitcheck.PART_HEADERS)
    assert 24 + sum(splitcheck.PART_WIDTHS) <= A3_WIDE                                # a named part's column too
    assert ws.page_setup.paperSize == 8 and ws.page_setup.fitToWidth == 1 and ws.sheet_properties.pageSetUpPr.fitToPage
    assert all(c.alignment.wrap_text for c in ws[2]) and ws["K2"].value == words
    assert ws.row_dimensions[2].height is None                        # no fixed height, so Excel shows every line


def test_audit5_an_xml_with_no_dates_makes_a_splits_report_with_its_crew_tab(tmp_path):
    from rstools.berthing import splitcheck
    path = tmp_path / "p.xml"
    path.write_text(xml(*base_plan(), start="", end=""), encoding="utf-8")
    assert os.path.exists(splitcheck.check([str(path)], str(tmp_path), "r", tabs=["crew"]).chart)


def test_audit5_a_chart_with_a_cell_excel_made_a_date_is_read():
    """STK-24: '10/12' typed in a day column becomes 10 December in Excel, and the chart could not be read."""
    import datetime as dt
    from rstools.berthing.layout import _cell
    ws = openpyxl.Workbook().active
    for value, text in ((dt.datetime(2026, 12, 10), "10/12"), (dt.time(6, 30), "06:30"),
                        (dt.timedelta(hours=25), "25:00")):
        ws["A1"] = value
        assert _cell(ws["A1"]).text == text
