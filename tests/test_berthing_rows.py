"""(5.0.21) A berthing chart's three layouts: each berth's box as built, to its capacity (a row for each 4 cars),
or to the units shown, with any note that no longer fits put in a hover note on the berth's name."""
import openpyxl
import pytest

from rstools.berthing import writer
from rstools.berthing.layout import NOTE_MARK, Block, Cell, GridSheet, Layout, read_chart


def _row(*texts):
    return [Cell(t) if t else None for t in texts] + [None] * (16 - len(texts))


def _layout():
    full = Block("Plat 1", "12", units={0: _row("4 377 2340", "4 377 0608"), 1: _row("(4 377)")})
    long_cap = Block("Plat 2", "14", units={0: _row("4 387 0041")}, notes={1: ("CET", "")})
    empty = Block("Plat 3", "8", notes={1: ("No", "Permissive")})
    say = "Overnight berthing preference: Plat 4, then 1, then 2, and nothing over 8 cars after 22:00."
    boxed = Block("Plat 4", "4", units={0: _row("4 171 2311")}, notes={1: (say, "")})
    return Layout("", "Cover", [], [GridSheet("Sheet", blocks=[full, long_cap, empty, boxed],
                                              sections=["Platforms"])]), say


@pytest.mark.parametrize("cap, rows", [("12", 3), ("13", 4), ("16", 4), ("8/4", 2), ("12 GX", 3), ("", 1)])
def test_a_box_is_a_row_for_each_4_cars_its_berth_holds(cap, rows):
    assert writer.box_rows(Block("Plat", cap), "capacity", 9) == rows


def test_a_box_holds_every_unit_on_it_whatever_its_capacity():
    blk = Block("Plat", "4", units={2: _row("X")})
    assert writer.box_rows(blk, "capacity", 9) == 3 and writer.box_rows(blk, "shown", 9) == 3
    assert writer.box_rows(Block("Plat", "12"), "shown", 9) == 1
    assert writer.box_rows(blk, "full", 9) == 9


def _boxes(path):
    ws = openpyxl.load_workbook(path)["Sheet"]
    starts = {}
    for r in range(1, ws.max_row + 1):
        a = ws.cell(r, 1).value
        if isinstance(a, str) and a.startswith("Plat "):
            starts[a] = r
    return ws, starts


def test_each_layout_sizes_the_boxes_and_moves_notes_with_no_room(tmp_path):
    layout, say = _layout()
    heights = {}
    for mode in writer.ROW_MODES:
        path = str(tmp_path / f"{mode}.xlsx")
        writer.write(layout, path, rows=mode)
        ws, starts = _boxes(path)
        names = sorted(starts, key=starts.get)
        heights[mode] = [starts[b] - starts[a] for a, b in zip(names, names[1:])]
        if mode == "full":
            assert names == ["Plat 1", "Plat 2", "Plat 3", "Plat 4"]
            assert not any(ws.cell(r, 1).comment for r in starts.values())
        elif mode == "capacity":
            assert "Plat 3" in starts and "Plat 4" + NOTE_MARK in starts        # 8 cars: room for its note
        if mode == "shown":
            # the notes under Plat 3's name have no room when it shows nothing: kept whole in its hover note
            r = starts["Plat 3" + NOTE_MARK]
            assert ws.cell(r, 1).comment.text == "No Permissive"
            values = [ws.cell(x, c).value for x in range(1, ws.max_row + 1) for c in (1, 2)]
            assert "No" not in values and "Permissive" not in values
            r = starts["Plat 4" + NOTE_MARK]
            assert ws.cell(r, 1).comment.text == say
            assert say not in [c.value for row in ws.iter_rows() for c in row]
            assert ws.cell(starts["Plat 2" + NOTE_MARK], 1).comment.text == "CET"
    assert heights["full"][0] == heights["full"][1] == heights["full"][2]       # as built: every box alike
    assert heights["capacity"] == [3, 4, 2]                                    # 12, 14 and 8 cars
    assert heights["shown"] == [2, 1, 1]                                       # Plat 2's CET note: hover note


def test_a_compressed_chart_reads_back_with_the_same_berths_and_units(tmp_path):
    layout, _say = _layout()
    for mode in writer.ROW_MODES:
        path = str(tmp_path / f"{mode}.xlsx")
        writer.write(layout, path, rows=mode)
        back = read_chart(path)
        blocks = back.sheets[0].blocks
        assert [b.label for b in blocks] == ["Plat 1", "Plat 2", "Plat 3", "Plat 4"], mode
        assert [sorted(c.text for row in b.units.values() for c in row if c) for b in blocks] == \
            [sorted(["4 377 2340", "4 377 0608", "(4 377)"]), ["4 387 0041"], [], ["4 171 2311"]], mode


def _label_notes():
    both = Block("Plat 1", "8", notes={0: ("", "NO ATTACH"), 1: ("", "/DETACH"), 2: ("", "Allowed")})
    plain = Block("Plat 2", "", notes={0: ("", "CET"), 1: ("", "Max 12")})
    return Layout("", "Cover", [], [GridSheet("Sheet", blocks=[both, plain], sections=["Platforms"])])


def test_ber1_a_berth_with_a_capacity_keeps_the_note_beside_its_name(tmp_path):
    """(5.0.30, BER-1) a berth's capacity and the note beside its name both want column B: the capacity has it,
    and the note is the first row under the name, where it was dropped ('/DETACH Allowed' for 'NO ATTACH
    /DETACH Allowed'). A berth with no capacity keeps the note beside its name."""
    path = str(tmp_path / "full.xlsx")
    writer.write(_label_notes(), path)
    ws, starts = _boxes(path)
    r = starts["Plat 1"]
    assert [ws.cell(r + i, 2).value for i in range(4)] == [8, "NO ATTACH", "/DETACH", "Allowed"]
    assert [ws.cell(r + i, 1).value for i in range(1, 4)] == [None, None, None]
    r = starts["Plat 2"]
    assert [ws.cell(r + i, 2).value for i in range(3)] == ["CET", "Max 12", None]


def test_ber1_such_a_chart_reads_back_with_the_same_capacity_and_note(tmp_path):
    both = _label_notes().sheets[0].blocks[0]
    layout = Layout("", "Cover", [], [GridSheet("Sheet", blocks=[both, Block("Plat 2", "12")], sections=["Platforms"])])
    path, again = str(tmp_path / "chart.xlsx"), str(tmp_path / "again.xlsx")
    writer.write(layout, path)
    back = read_chart(path)
    blk = back.sheets[0].blocks[0]
    assert blk.capacity == "8" and [b for _a, b in blk.notes.values()] == ["NO ATTACH", "/DETACH", "Allowed"]
    writer.write(back, again)                       # ... and is written the same again
    cells = [[[c.value for c in row] for row in openpyxl.load_workbook(p)["Sheet"].iter_rows()] for p in (path, again)]
    assert cells[0] == cells[1]


def test_ber1_a_smaller_box_puts_that_note_in_the_hover_note_with_the_rest(tmp_path):
    path = str(tmp_path / "shown.xlsx")
    writer.write(_label_notes(), path, rows="shown")
    ws, starts = _boxes(path)
    r = starts["Plat 1" + NOTE_MARK]
    assert ws.cell(r, 2).value == 8 and ws.cell(r, 1).comment.text == "NO ATTACH /DETACH Allowed"
    r = starts["Plat 2" + NOTE_MARK]
    assert ws.cell(r, 2).value == "CET" and ws.cell(r, 1).comment.text == "Max 12"


def test_ber1_every_built_in_berth_with_a_capacity_shows_the_note_beside_its_name(tmp_path):
    from rstools.berthing.layout import load_default
    layout = load_default()
    both = [(sh.name, b.label, b.notes[0][1]) for sh in layout.sheets if isinstance(sh, GridSheet)
            for b in sh.blocks if b.capacity and b.notes.get(0, ("", ""))[1]]
    assert both                                     # (the Tilgate sidings and Brighton's platform 4, as shipped)
    path = str(tmp_path / "built-in.xlsx")
    writer.write(layout, path)
    wb = openpyxl.load_workbook(path)
    titles = {" ".join(ws.title.split()).casefold(): ws for ws in wb}
    for sheet, label, note in both:
        ws = titles[" ".join(sheet.split()).casefold()]
        r = next(r for r in range(1, ws.max_row + 1) if ws.cell(r, 1).value == label)
        assert ws.cell(r + 1, 2).value == note, (sheet, label)


def test_the_command_line_takes_rows_only_for_a_new_chart(capsys):
    import TrainPlanningTools as tpt
    with pytest.raises(SystemExit):
        tpt.main(["berthing", "--compare", "a.xlsx", "b.xlsx", "--rows", "shown"])
    assert "--rows cannot be used with --compare" in capsys.readouterr().err
    with pytest.raises(SystemExit):
        tpt.main(["berthing", "--xml", "a.xml", "--rows", "tiny"])
    assert "invalid choice" in capsys.readouterr().err


def test_names_attune_runs_together_are_parted_and_others_left():
    from rstools.berthing.xmlread import RUN_TOGETHER
    assert RUN_TOGETHER.sub(" ", "Three BridgesTilgate Sdgs") == "Three Bridges Tilgate Sdgs"
    for name in ("MacDonald Road", "Lovers Walk T&R.S.M.D", "3Bdgs Down Thameslink Sdgs", "P'Boro Eastfield Jn",
                 "Stewarts Lane T&RSMD", "London Victoria (C)"):
        assert RUN_TOGETHER.sub(" ", name) == name


@pytest.mark.parametrize("name, words", [
    ("Brighton", "platform 2"), ("London Victoria (C)", "platform 2"), ("Sidcup", "platform 2"),
    ("Brighton Down Siding", "road 2"), ("Lovers Walk T&R.S.M.D", "road 2"), ("Gatwick Airport C.H.S.", "road 2"),
    ("Hornsey E.M.U.D.", "road 2"), ("Bedford C S", "road 2"), ("Selhurst Depot Field Sidin", "road 2"),
    ("Epsom - Down Sidings", "road 2"), ("", "platform 2")])
def test_a_numbered_road_is_a_platform_only_at_a_station(name, words):
    from rstools.berthing.nextday import road_words
    assert road_words("2", name) == words
    assert road_words("S2", name) == "road S2" and road_words("", name) == "an unnamed road"


def test_the_depot_option_lists_no_cet_or_wash_problem_at_the_major_depots():
    """(5.0.21, the owner's option, off unless chosen) units at the major depots are taken as washed and CET'd:
    no CET or wash problem there; one elsewhere, or of another kind, stays."""
    from rstools.berthing import activities as A
    found = [A.Missing(A.CET, "BI1", "Monday", "LOVRSWS", "", "5A01", "", "why"),
             A.Missing(A.WASH, "BI2", "Monday", "SLHRSTD", "", "5A02", "", "why"),
             A.Missing(A.WASH_SHORT, "BI3", "Monday", "STWTTMD", "", "5A03", "", "why"),
             A.Missing(A.STABLED, "BI4", "Monday", "LOVRSWS", "", "5A04", "", "why"),
             A.Missing(A.CET, "BI5", "Monday", "BRGHTN", "1", "5A05", "", "why")]
    assert [m.key for m in A.depots_done(found)] == ["BI4", "BI5"]


def test_ber5_notes_in_a_smaller_boxs_hover_note_are_read_back(tmp_path):
    """Notes under the name (one line of the hover note) and the box's long ones, however often the chart is used."""
    from rstools.berthing import layout, writer
    long = "ENSURE ANY ALTERATIONS TO ECS MOVES PUT STOCK IN CORRECT FORMATION"
    lay = layout.Layout("", "Cover", [], [layout.GridSheet("Hove Yard", blocks=[
        layout.Block("Siding 3", "12", notes={1: ("NO ATTACH", ""), 2: ("/DETACH", ""), 3: ("Allowed", "")},
                     data_notes={(1, 0): "Driver splits Sunday AM", (2, 0): long}),
        layout.Block("Siding 4", "12")])])
    said = ["NO ATTACH /DETACH Allowed", "Driver splits Sunday AM", long]
    for n in range(3):
        path = str(tmp_path / f"small{n}.xlsx")
        writer.write(lay, path, rows="shown")
        lay = layout.read_chart(path)
        assert lay.sheets[0].blocks[0].label == "Siding 3" and lay.sheets[0].box_rows in (0, 1)
        blk = lay.sheets[0].blocks[0]
        assert blk.notes == {1: (said[0], "")} and [t for _k, t in sorted(blk.data_notes.items())] == said[1:]
    writer.write(layout.one_sheet_each(lay), str(tmp_path / "full.xlsx"))      # (as a new chart's layout)
    ws = openpyxl.load_workbook(tmp_path / "full.xlsx")["Hove Yard"]
    shown = [c.value for row in ws.iter_rows(min_row=2) for c in row if c.value]
    assert set(said) <= set(shown) and "Siding 3" in shown and not any(c.comment for row in ws.iter_rows() for c in row)


@pytest.mark.parametrize("rows", ["full", "capacity", "shown"])
def test_phase4_a_round_keeps_each_berths_box(tmp_path, rows):
    """A round once wrote every box as built, whatever the chart was made with (the owner: it keeps them)."""
    layout, _say = _layout()
    path = str(tmp_path / "small.xlsx")
    writer.write(layout, path, rows=rows)
    first = _boxes(path)[1]
    for n in range(2):
        layout = read_chart(path)
        path = str(tmp_path / f"round{n}.xlsx")
        writer.write(layout, path)
        ws, starts = _boxes(path)
        assert starts == first
    if rows == "shown":                                         # a berth given more units than its box holds grows
        layout.sheets[0].blocks[1].units[2] = _row("(4 387)")
        assert writer.box_rows(layout.sheets[0].blocks[1], "full", 6) == 3


def test_phase4_a_short_day_note_makes_room_for_a_unit(tmp_path):
    """The note in a day column was lost when a unit landed in its cell."""
    def values(ws):
        return [str(c.value) for row in ws.iter_rows() for c in row if c.value]
    blk = Block("Plat 1", "12", units={0: _row("4 377 2340")}, data_notes={(0, 1): "Not Sundays", (0, 0): "Early"})
    path = str(tmp_path / "note.xlsx")
    writer.write(Layout("", "Cover", [], [GridSheet("Sheet", blocks=[blk])]), path)
    ws = openpyxl.load_workbook(path)["Sheet"]
    assert "Early" in values(ws) and "4 377 2340" in values(ws) and ws.cell(2, 4).value == "Not Sundays"
    assert ws.cell(3, 3).value == "Early"                       # the row below, in its own column
    # with no room in the box: in the hover note on the berth's name, and back in its column when there is
    path = str(tmp_path / "tight.xlsx")
    writer.write(Layout("", "Cover", [], [GridSheet("Sheet", blocks=[
        Block("Plat 1", "4", units={0: _row("4 377 2340")}, data_notes={(0, 0): "Early"})])]), path, rows="shown")
    ws = openpyxl.load_workbook(path)["Sheet"]
    assert ws.cell(2, 1).comment.text == "FRI FINISH: Early"
    assert list(read_chart(path).sheets[0].blocks[0].data_notes.values()) == ["Early"]
