"""Berthing chart marks (4.37.26): hover notes on each cell, cells a unit has left, and highlights on only the
words that changed. Synthetic plans only (the helpers of test_berthing.py)."""
import os
import shutil
import subprocess
import sys

import openpyxl
import pytest
from openpyxl.cell.rich_text import CellRichText

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from test_berthing import base_plan, make_chart, row_of, xml

from rstools.berthing import engine, layout
from rstools.berthing.xmlread import BerthingError

GREEN = "92D050"


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    trains, diagrams = base_plan()
    (tmp_path / "plan.xml").write_text(xml(trains, diagrams))
    make_chart(str(tmp_path / "chart.xlsx"))
    return tmp_path


def _plan(path, arrive="02:02:00", drop_bi1=False, cet=False, divide=False):
    trains, diagrams = base_plan(arrive=arrive)
    if cet:                                  # BI1 has a CET and a wash where it stands overnight
        diagrams[0] = diagrams[0].replace(
            '<diagStatic legno="99"',
            '<diagStatic legno="98" loc="BRGHTN" time="22:40:00"><activity id="CET"/><activity id="WASH"/>'
            '<activity id="STABLD"/></diagStatic><diagStatic legno="99"')
    if divide:                               # 5S40BR divides: BI30, its rear, runs on to Lewes
        diagrams[5] = diagrams[5].replace('dest="BRGHTN" arr="05:30:00"', 'dest="LEWES" arr="05:50:00"')
    if drop_bi1:
        trains = [t for t in trains if 'trainKey="1"' not in t]
        diagrams = diagrams[1:]
    path.write_text(xml(trains, diagrams).replace(
        "</locationList>", '<location tiploc="LEWES" longDesc="Lewes"/></locationList>'))
    return str(path)


def _notes(path, sheet):
    ws = openpyxl.load_workbook(path)[sheet]
    return {c.coordinate: c.comment.text for row in ws.iter_rows() for c in row if c.comment}


def _notes_sheet(path):
    return [c.value for c in openpyxl.load_workbook(path)["Notes"]["A"] if c.value]


def test_by_default_a_chart_has_no_hover_notes(data):
    r = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data))
    wb = openpyxl.load_workbook(r.chart)
    assert not any(c.comment for ws in wb for row in ws.iter_rows() for c in row)


def test_hover_notes_show_units_activities_and_trains(data):
    plan = _plan(data / "cet.xml", cet=True)
    r = engine.generate([plan], str(data / "chart.xlsx"), str(data), cell_notes=["units", "acts", "trains"])
    ws = openpyxl.load_workbook(r.chart)["Brighton"]
    p1 = row_of(ws, "Plat 1")
    assert ws.cell(p1, 3).comment.text == ("BI1\nNext day BI10\nCET 22:40, WASH 22:40\n"
                                           "5H73BV HOVE in 02:02 → 2S02BS HOVE out 05:00\n"
                                           "Not at the London end of platform 1 when 2S02BS leaves (2nd of 2).")
    # the train out's cell names its own units and the diagram the unit came in on (18 Dec 2026, the owner)
    assert ws.cell(p1, 4).comment.text == ws.cell(p1, 3).comment.text.replace("BI1\nNext day BI10",
                                                                              "BI10\nPrevious day BI1")
    hove = _notes(r.chart, "Hove Yard")
    assert hove["C2"] == "BI2 + BI3\nNext day BI20\n5S39BR Brighton in 23:35 → 5S40BR Brighton out 05:23"
    assert hove["C3"] == hove["C2"].replace("BI20", "BI30")          # coupled, front first; each unit's next day
    assert hove["D2"] == "BI20 + BI30\nPrevious day BI2\n5S39BR Brighton in 23:35 → 5S40BR Brighton out 05:23"
    assert hove["D3"] == hove["D2"].replace("day BI2", "day BI3")


def test_each_kind_of_note_can_be_shown_alone(data):
    r = engine.generate([_plan(data / "cet.xml", cet=True)], str(data / "chart.xlsx"), str(data),
                        cell_notes=["units"])
    assert set(_notes(r.chart, "Hove Yard").values()) == {"BI2 + BI3\nNext day BI20", "BI2 + BI3\nNext day BI30",
                                                          "BI20 + BI30\nPrevious day BI2",
                                                          "BI20 + BI30\nPrevious day BI3"}
    r = engine.generate([_plan(data / "cet.xml", cet=True)], str(data / "chart.xlsx"), str(data),
                        cell_notes=["acts"])
    brighton = _notes(r.chart, "Brighton")
    assert any(v.split("\n")[0] == "CET 22:40, WASH 22:40" for v in brighton.values())
    assert all("CET" in v or v.startswith("Leaves on ") for v in brighton.values())   # only BI1 has activities (an
    #                                                    orange cell also says why it is filled)
    with pytest.raises(BerthingError, match="not a note a cell can show"):
        engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data), cell_notes=["colours"])


def test_a_divide_names_where_each_portion_goes(data):
    r = engine.generate([_plan(data / "div.xml", divide=True)], str(data / "chart.xlsx"), str(data),
                        cell_notes=["trains"])
    note = _notes(r.chart, "Hove Yard")["C2"]
    assert note.startswith("5S39BR Brighton in 23:35 → 5S40BR out 05:23 to ")
    assert "Brighton (BI20)" in note and "Lewes (BI30)" in note


def test_a_round_marks_only_the_changed_words_when_asked(data):
    first = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data))
    r = engine.add_round(first.chart, [str(data / "plan.xml")], [_plan(data / "late.xml", "02:10:00")], GREEN,
                         str(data), "", "Proof 3", only_changed=True)
    ws = openpyxl.load_workbook(r.chart, rich_text=True)["Brighton"]
    cell = ws.cell(row_of(ws, "Plat 1"), 3)
    assert cell.fill.fill_type is None
    assert isinstance(cell.value, CellRichText) and str(cell.value) == "4 387 02+10"
    marked = [(run.text, run.font.color.rgb) for run in cell.value if not isinstance(run, str) and run.font.b]
    assert marked == [("02+10", "FF" + layout.text_shade(GREEN))] and layout.text_shade(GREEN) == "496828"
    # a fill that marks what a cell is (here a next-day working that does not work) stays a fill
    flagged = ws.cell(row_of(ws, "Plat 1"), 4)
    assert flagged.value == "4 387 0500" and flagged.fill.fgColor.rgb == "FFFCE4D6"
    # without the choice the whole cell is filled, as before
    r = engine.add_round(first.chart, [str(data / "plan.xml")], [_plan(data / "late.xml", "02:10:00")], GREEN,
                         str(data), "", "Proof 4")
    ws = openpyxl.load_workbook(r.chart, rich_text=True)["Brighton"]
    cell = ws.cell(row_of(ws, "Plat 1"), 3)
    assert cell.fill.fgColor.rgb == "FF" + GREEN and cell.value == "4 387 02+10"


def test_marked_words_are_read_back_and_kept_in_a_later_round(data):
    first = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data))
    late = _plan(data / "late.xml", "02:10:00")
    r = engine.add_round(first.chart, [str(data / "plan.xml")], [late], GREEN, str(data), "", "Proof 3",
                         only_changed=True)
    chart = layout.read_chart(r.chart)
    cells = [c for s in chart.sheets for b in s.blocks for row in b.units.values() for c in row
             if c and c.text == "4 387 02+10"]
    assert cells and all(c.fill == GREEN and c.words == (2,) for c in cells)
    # a round with no change keeps the earlier marks
    again = engine.add_round(r.chart, [late], [late], "FFC000", str(data), "", "Proof 4", only_changed=True)
    ws = openpyxl.load_workbook(again.chart, rich_text=True)["Brighton"]
    cell = ws.cell(row_of(ws, "Plat 1"), 3)
    assert isinstance(cell.value, CellRichText)
    assert [run.text for run in cell.value if not isinstance(run, str) and run.font.b] == ["02+10"]


def test_cells_a_unit_has_left_are_filled_with_a_note(data):
    first = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data))
    gone = _plan(data / "gone.xml", drop_bi1=True)
    r = engine.add_round(first.chart, [str(data / "plan.xml")], [gone], GREEN, str(data), "", "Proof 3")
    ws = openpyxl.load_workbook(r.chart)["Brighton"]
    cell = ws.cell(row_of(ws, "Plat 1"), 3)
    assert cell.value is None and cell.fill.fgColor.rgb == "FF" + GREEN
    assert cell.comment.text == "Vacated: was 4 387 02+02 (BI1, in on 5H73BV)"
    notes = _notes_sheet(r.chart)
    head = notes.index("Cells a unit has left, filled in the round's colour with a note:")
    assert notes[head + 1].startswith("Brighton, Plat 1, FRI FINISH: Vacated: was 4 387 02+02")


def test_a_chart_comparison_fills_the_cells_a_unit_has_left(data):
    old = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data)).chart
    os.makedirs(data / "new")
    new = engine.generate([_plan(data / "gone.xml", drop_bi1=True)], str(data / "chart.xlsx"),
                          str(data / "new")).chart
    r = engine.compare_charts(old, new, "FFC000", str(data))
    ws = openpyxl.load_workbook(r.chart)["Brighton"]
    cell = ws.cell(row_of(ws, "Plat 1"), 3)
    assert cell.value is None and cell.fill.fgColor.rgb == "FFFFC000"
    assert cell.comment.text.startswith("Vacated: was 4 387 02+02")


def test_libreoffice_opens_a_chart_with_notes_and_marked_words(data, tmp_path):
    office = shutil.which("soffice") or next((p for p in (r"C:\Program Files\LibreOffice\program\soffice.exe",)
                                              if os.path.exists(p)), None)
    if not office:
        pytest.skip("LibreOffice is not installed")
    first = engine.generate([_plan(data / "cet.xml", cet=True)], str(data / "chart.xlsx"), str(data),
                            cell_notes=["units", "acts", "trains"])
    r = engine.add_round(first.chart, [str(data / "cet.xml")], [_plan(data / "gone.xml", drop_bi1=True)], GREEN,
                         str(data), "", "Proof 3", cell_notes=["units", "trains"], only_changed=True)
    out = tmp_path / "csv"
    subprocess.run([office, "--headless", f"-env:UserInstallation=file:///{tmp_path.as_posix()}/lo", "--convert-to",
                    "csv", "--outdir", str(out), r.chart], check=True, timeout=120, capture_output=True)
    assert list(out.iterdir())


def test_the_command_line_takes_the_marks(data):
    import TrainPlanningTools as cli
    cli.main(["berthing", "--xml", str(data / "plan.xml"), "--layout", str(data / "chart.xlsx"), "--cell-notes",
              "units", "--out", str(data), "--name", "cli_notes"])
    assert set(_notes(str(data / "cli_notes.xlsx"), "Hove Yard").values()) == {
        "BI2 + BI3\nNext day BI20", "BI2 + BI3\nNext day BI30", "BI20 + BI30\nPrevious day BI2",
        "BI20 + BI30\nPrevious day BI3"}
    cli.main(["berthing", "--chart", str(data / "cli_notes.xlsx"), "--original", str(data / "plan.xml"),
              "--updated", _plan(data / "late.xml", "02:10:00"), "--only-changed", "--out", str(data), "--name",
              "cli_round"])
    ws = openpyxl.load_workbook(str(data / "cli_round.xlsx"), rich_text=True)["Brighton"]
    assert isinstance(ws.cell(row_of(ws, "Plat 1"), 3).value, CellRichText)
    for bad in (["--blank", "--cell-notes", "units"], ["--compare", "a", "b", "--cell-notes", "units"],
                ["--xml", "a", "--only-changed"], ["--xml", "a", "--cell-notes", "colours"],
                ["--xml", "a", "--next-list", "--cell-notes", "acts"]):
        with pytest.raises(SystemExit):
            cli.main(["berthing", *bad])


def test_a_vacated_cell_never_makes_a_box_taller():
    from rstools.berthing.compare import put_vacated
    full = {o: [layout.Cell(f"4 377 0{o}00") if c == 2 else None for c in range(16)] for o in range(3)}
    blk = layout.Block("Plat 1", height=3, units=full)
    put_vacated(blk, 1, 3, "Vacated: was A", GREEN, room=3)           # its own place is free
    assert blk.units[1][3].vacated == "Vacated: was A" and blk.units[1][3].fill == GREEN
    put_vacated(blk, 4, 3, "Vacated: was B", GREEN, room=3)           # a row the box no longer has: a free row
    assert blk.units[0][3].vacated == "Vacated: was B"
    put_vacated(blk, 4, 3, "Vacated: was C", GREEN, room=3)
    put_vacated(blk, 5, 3, "Vacated: was D", GREEN, room=3)           # no room left: joins a vacated cell
    assert blk.height == 3 and sorted(blk.units) == [0, 1, 2]
    put_vacated(blk, 1, 2, "Vacated: was E", GREEN, room=3)           # column full of units: on the one in its place
    assert blk.units[1][2].text == "4 377 0100" and blk.units[1][2].vacated == "Vacated: was E"
    notes = [c.vacated for row in blk.units.values() for c in row if c is not None and c.vacated]
    assert sum(n.count("Vacated: was") for n in notes) == 5


# ------------------------------------------------------------- the colour key (4.45.1, the owner's choice)
def _key(path, sheet):
    """The colour key beside a sheet's grid (column T): (text, fill, text colour) of each line under its title."""
    ws = openpyxl.load_workbook(path)[sheet]
    assert ws["T1"].value == "Colour key", [c.value for c in ws["T"]]
    return [(c.value, c.fill.fgColor.rgb[-6:] if c.fill.fill_type else "",
             c.font.color.rgb[-6:] if c.font.color is not None and isinstance(c.font.color.rgb, str) else "")
            for c in ws["T"][1:] if c.value]


def test_by_default_a_chart_has_no_colour_key(data):
    r = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data))
    assert not any(ws["T1"].value for ws in openpyxl.load_workbook(r.chart))


def test_the_colour_key_lists_only_the_colours_a_sheet_shows(data):
    r = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data), colour_key=True)
    key = _key(r.chart, "Brighton")
    meanings = [k[0] for k in key]
    assert key[:2] == [("387/2 Gatwick Express units", "", "FF0000"), ("387/3 Southern units", "", "00B050")]
    assert meanings[2].startswith("Not as planned at the berth") and key[2][1] == "FCE4D6"
    assert not any("STP" in m or "Other operators" in m or "Changed" in m for m in meanings)   # none on the sheet
    wb = openpyxl.load_workbook(r.chart)
    shown = {c.fill.fgColor.rgb[-6:] for row in wb["Brighton"].iter_rows(max_col=18) for c in row
             if c.value and c.fill.fill_type}
    assert {k[1] for k in key if k[1]} <= shown


def test_a_rounds_colour_key_names_the_round_and_earlier_ones(data):
    first = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data), colour_key=True)
    second = engine.add_round(first.chart, [str(data / "plan.xml")], [_plan(data / "late.xml", "02:10:00")],
                              GREEN, str(data), "second", "Proof 3", colour_key=True)
    assert ("Changed in Proof 3", GREEN, "") in _key(second.chart, "Brighton")
    third = engine.add_round(second.chart, [_plan(data / "late.xml", "02:10:00")],
                             [_plan(data / "later.xml", "02:20:00")], "FFFF00", str(data), "third", "Proof 4",
                             colour_key=True)
    key = _key(third.chart, "Brighton")
    assert ("Changed in Proof 4", "FFFF00", "") in key
    same = engine.add_round(second.chart, [_plan(data / "late.xml", "02:10:00")],
                            [_plan(data / "late.xml", "02:10:00")],
                            "FFFF00", str(data), "same", "Proof 4", colour_key=True)
    assert ("Changed in Proof 3", GREEN, "") in _key(same.chart, "Brighton")   # (carried, with its own words)
    # the key is beside the grid, not on it: the chart reads back the same with it as without
    plain = engine.add_round(second.chart, [_plan(data / "late.xml", "02:10:00")],
                             [_plan(data / "later.xml", "02:20:00")], "FFFF00", str(data), "plain", "Proof 4")
    a, b = openpyxl.load_workbook(third.chart)["Brighton"], openpyxl.load_workbook(plain.chart)["Brighton"]
    assert [[c.value for c in row] for row in a.iter_rows(max_col=18)] == \
           [[c.value for c in row] for row in b.iter_rows(max_col=18)]


def test_a_comparisons_colour_key_names_its_highlight(data):
    first = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data), name="old")
    later = engine.generate([_plan(data / "late.xml", "02:10:00")], str(data / "chart.xlsx"), str(data), name="new")
    r = engine.compare_charts(first.chart, later.chart, GREEN, str(data), "cmp", colour_key=True)
    assert ("Changed from the older chart", GREEN, "") in _key(r.chart, "Brighton")
    words = engine.compare_charts(first.chart, later.chart, GREEN, str(data), "words", colour_key=True,
                                  only_changed=True)          # (only the changed words: the key shows their shade)
    assert ("Changed from the older chart", "", layout.text_shade(GREEN)) in _key(words.chart, "Brighton")
    left = [k for k in _key(words.chart, "Brighton") if k[1] == GREEN]
    assert all(k[0] == "Changed from the older chart – a cell a unit has left" for k in left)


# ------------------------------------------------------- a chart read back and used again (5.0.32, BER-2, 3 and 6)
BLUE, ORANGE = "00B0F0", "FFC000"


def _grid_cells(path):
    """{(sheet, cell): (text, fill, hover note)} of a chart's location sheets."""
    return {(ws.title, c.coordinate): (c.value, c.fill.fgColor.rgb if c.fill.fill_type else "",
                                       c.comment.text if c.comment else "")
            for ws in openpyxl.load_workbook(path) if ws.title not in ("Cover", "Notes")
            for row in ws.iter_rows() for c in row if c.value is not None or c.fill.fill_type or c.comment}


def _vacated(path):
    """{(sheet, berth, column letter): (fill, note)} of the cells a unit has left."""
    out = {}
    for ws in openpyxl.load_workbook(path):
        berth = ""
        for row in ws.iter_rows():
            berth = row[0].value if row[0].value and not row[0].font.color else berth
            out |= {(ws.title, berth, c.column_letter): (c.fill.fgColor.rgb[-6:], c.comment.text)
                    for c in row if c.comment and "Vacated: " in c.comment.text}
    return out


def test_ber2_rounds_with_no_change_move_nothing_on_the_built_in_chart(data):
    """Notes in the day columns lower down than the units made some boxes shorter once the chart was read back."""
    plan = str(data / "plan.xml")
    path = engine.generate([plan], "", str(data), "first").chart
    before = _grid_cells(path)
    for n in range(3):
        path = engine.add_round(path, [plan], [plan], GREEN, str(data), f"round{n}").chart
        assert _grid_cells(path) == before
    r = engine.compare_charts(str(data / "first.xlsx"), path, GREEN, str(data), "cmp")
    assert r.summary.startswith("No differences") and _grid_cells(r.chart) == before


def test_ber2_a_new_chart_from_a_layout_is_as_tall_as_its_own_units_need(data):
    chart = layout.read_chart(engine.generate([str(data / "plan.xml")], "", str(data)).chart)
    assert {s.name: s.box_rows for s in chart.sheets}["Preston Park"] == 6
    engine._clear_units(chart)
    assert not any(s.box_rows for s in chart.sheets)
    assert not any(s.box_rows for s in layout.read_chart(str(data / "chart.xlsx")).sheets)     # (not made by the app)


def test_ber2_a_depot_sheet_reads_back_to_the_same_rows(data):
    from rstools.berthing import writer
    depot = layout.DepotSheet("Depot", blocks=[
        layout.DepotBlock("4 377", 3, [[layout.Cell("22+00", fill=GREEN, vacated="")] + [None] * 15]),
        layout.DepotBlock("4 387", 4, [[layout.Cell("", fill=GREEN, vacated="Vacated: was 23+00")] + [None] * 15])])
    writer.write(layout.Layout("", "Cover", [], [depot]), str(data / "depot.xlsx"))
    back = layout.read_chart(str(data / "depot.xlsx")).sheets[0]
    assert [(b.title, b.rows) for b in back.blocks] == [("4 377", 3), ("4 387", 4)]
    left = back.blocks[1].cells[0][0]
    assert (left.text, left.fill, left.vacated) == ("", GREEN, "Vacated: was 23+00")


def _other(sheet):
    return [b.label for b in sheet.blocks if b.label.startswith("Other")]


def test_ber3_a_berth_the_app_made_is_read_back_as_a_berth(data):
    plan = str(data / "plan.xml")
    path = first = engine.generate([plan], str(data / "chart.xlsx"), str(data), "first").chart
    before = _grid_cells(first)
    sheet = next(s for s in layout.read_chart(first).sheets if s.name == "Brighton")
    labels = ["Other – BRGHTN platform/road 2", "Other – BRGHTN platform/road 4"]
    assert _other(sheet) == labels and sheet.sections[-2:] == labels
    assert [b.section for b in sheet.blocks] == [0, 1, 2, 3]
    for n in range(3):                                      # no stale line is left, however many rounds
        path = engine.add_round(path, [plan], [plan], GREEN, str(data), f"round{n}").chart
        assert _grid_cells(path) == before
    # a change on such a berth is reported under it, by a round and by a comparison alike
    trains, diagrams = base_plan()
    late = data / "late.xml"
    late.write_text(xml([t.replace("02:20:00", "02:25:00") for t in trains],
                        [d.replace("02:20:00", "02:25:00") for d in diagrams]))
    r = engine.add_round(path, [plan], [str(late)], GREEN, str(data), "changed")
    c = engine.compare_charts(first, r.chart, GREEN, str(data), "compared")
    for report in (r.report, c.report):
        rows = list(openpyxl.load_workbook(report)["Changes"].iter_rows(min_row=2, max_col=2, values_only=True))
        assert rows and set(rows) == {("Brighton", labels[0])}


def test_ber3_older_charts_other_berths_and_stale_lines_are_read(data):
    """A chart from before en dashes names the berth with a hyphen; one that had a round before 5.0.32 has the name
    left as a red note under the berth above."""
    first = engine.generate([str(data / "plan.xml")], str(data / "chart.xlsx"), str(data), "first").chart
    wb = openpyxl.load_workbook(first)
    ws = wb["Brighton"]
    for r in range(1, ws.max_row + 1):
        if str(ws.cell(r, 1).value).startswith("Other – "):
            ws.cell(r, 1).value = ws.cell(r, 1).value.replace(" – ", " - ")
    stale = ws.cell(row_of(ws, "Plat 7") + 1, 1)
    stale.value, stale.font = "Other – BRGHTN platform/road 2", openpyxl.styles.Font(bold=True, color="FFFF0000")
    wb.save(data / "older.xlsx")
    sheet = next(s for s in layout.read_chart(str(data / "older.xlsx")).sheets if s.name == "Brighton")
    assert _other(sheet) == ["Other – BRGHTN platform/road 2", "Other – BRGHTN platform/road 4"]
    assert not any(a.startswith("Other") for b in sheet.blocks for a, _b in b.notes.values())
    assert engine.compare_charts(first, str(data / "older.xlsx"), GREEN, str(data)).summary.startswith("No diff")
    # used as a layout, only the berths its own units need are made
    r = engine.generate([_plan(data / "gone.xml", drop_bi1=True)], str(data / "older.xlsx"), str(data), "again")
    assert _other(next(s for s in layout.read_chart(r.chart).sheets if s.name == "Brighton")) == _other(sheet)
    assert _other(engine._layout_for(str(data / "older.xlsx"), "SNGX", print).sheets[0]) == _other(sheet)
    blank = engine.blank("SNGX", str(data / "older.xlsx"), out_dir=str(data), name="blank").chart
    assert not any(_other(s) for s in layout.read_chart(blank).sheets)


def test_ber6_earlier_vacated_cells_are_kept_until_the_berth_is_filled_again(data):
    plan, gone = str(data / "plan.xml"), _plan(data / "gone.xml", drop_bi1=True)
    late = _plan(data / "late.xml", "02:10:00")
    first = engine.generate([plan], str(data / "chart.xlsx"), str(data), "first").chart
    one = engine.add_round(first, [plan], [gone], GREEN, str(data), "one").chart
    was = _vacated(one)
    assert was and {fill for fill, _n in was.values()} == {GREEN} and was["Brighton", "Plat 1", "C"][1].endswith(
        "4 387 02+02 (BI1, in on 5H73BV)")
    assert engine.unused_colour(one) != GREEN               # the round's colour is in use, though on empty cells
    # two rounds with no change: every cell, its colour and its Notes line kept
    path = one
    for n, colour in ((2, BLUE), (3, ORANGE)):
        path = engine.add_round(path, [gone], [gone], colour, str(data), f"round{n}").chart
        assert _vacated(path) == was and _grid_cells(path) == _grid_cells(one)
        notes = _notes_sheet(path)
        head = notes.index("Cells a unit left in an earlier round, still filled in that round's colour with a note:")
        assert len(notes[head + 1:]) == len(was) and all("Vacated: was " in n for n in notes[head + 1:])
        assert "Cells a unit has left, filled in the round's colour with a note:" not in notes
    # the same unit back, or another in its place: the berth is filled, so the cells it fills are vacated no more
    for name, back in (("same", plan), ("other", late)):
        r = engine.add_round(path, [gone], [back], BLUE, str(data), name).chart
        assert ("Brighton", "Plat 1", "C") not in _vacated(r)
        ws = openpyxl.load_workbook(r)["Brighton"]
        assert ws.cell(row_of(ws, "Plat 1"), 3).fill.fgColor.rgb == "FF" + BLUE
        # and left once more: the latest round's note and colour only
        again = engine.add_round(r, [back], [gone], ORANGE, str(data), name + "-left").chart
        fill, note = _vacated(again)["Brighton", "Plat 1", "C"]
        assert fill == ORANGE and note.count("Vacated: ") == 1


def test_ber6_a_comparison_shows_a_cell_already_marked_as_left_once(data):
    plan, gone = str(data / "plan.xml"), _plan(data / "gone.xml", drop_bi1=True)
    first = engine.generate([plan], str(data / "chart.xlsx"), str(data), "first").chart
    one = engine.add_round(first, [plan], [gone], GREEN, str(data), "one").chart
    r = engine.compare_charts(first, one, ORANGE, str(data), "compared").chart
    assert {k: (ORANGE, n) for k, (_f, n) in _vacated(one).items()} == _vacated(r)
    same = engine.compare_charts(one, one.replace("one", "first"), ORANGE, str(data), "back").chart
    assert not _vacated(same)


@pytest.mark.parametrize("text, extra", [("4 387 02+02", " (BI1, in on 5H73BV)"), ("(4 377)", ""), ("L (4 377)", ""),
                                         ("(4 377) 23+35", " (BI2 + BI3)"), ("4 377 Berth", ""), ("23+00", "")])
def test_ber6_the_unit_a_vacated_note_names(text, extra):
    assert layout.vacated_text(f"Vacated: was {text}{extra}") == text


def test_ber2_a_vacated_cell_leaves_the_boxs_long_notes_their_rows():
    from rstools.berthing import writer
    from rstools.berthing.compare import put_vacated
    blk = layout.Block("Plat 1", units={0: [None, None, layout.Cell("4 377 0100")] + [None] * 13},
                       notes={1: ("A note long enough to go across the day columns of the box", "")})
    put_vacated(blk, 2, 3, "Vacated: was A", GREEN, room=3)
    assert writer.rows_needed(blk) == 3 and blk.units[0][3].vacated == "Vacated: was A"
