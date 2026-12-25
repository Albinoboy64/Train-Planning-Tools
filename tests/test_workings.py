"""Platform workings (Victoria, London Bridge, Brighton books): reading, comparing, rounds, Side by side and the
automatic berthing arrangements. Every file here is synthetic."""
import os
import sys

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import workings_fixture as wf
from cwn_compare import engine, model, workings_berthing as wb
from cwn_compare.options import Options


def read(path):
    return model.parse_workbook(openpyxl.load_workbook(path))


def section(path, tab="MO"):
    """{label: text} of a tab's Berthing Arrangements section."""
    ws = openpyxl.load_workbook(path)[tab + " "]
    out = {}
    for row in ws.iter_rows(values_only=True):
        cells = [str(v) for v in row if v not in (None, "")]
        if len(cells) == 2 and not cells[0].lower().endswith("arrangements:-") and cells[0] != "Berth":
            out[cells[0]] = cells[1]
    return out


@pytest.mark.parametrize("station,cols", [
    ("victoria", {"line", "in_line", "cars", "dep", "fp"}),
    ("london bridge", {"line", "in_line", "cars", "op", "dep", "fp"}),
    ("brighton", {"cars", "op", "dep", "fp"}),
])
def test_each_station_layout_is_read_by_its_headings(tmp_path, station, cols):
    m = read(wf.make(str(tmp_path / "w.xlsx"), station))
    assert set(m.sheets) == {"SO", "SUO", "MO", "TO", "WO", "THO", "FO"} and not m.warnings
    sm = m.sheets["MO"]
    assert cols <= set(sm.cols) and {"id", "time", "plat", "dest", "unit", "inwards", "in_id"} <= set(sm.cols)
    train = next(b for b in sm.blocks if b.base_id == "1l04")
    assert train.main["plat"] == "15" and [u.cars for u in train.units] == ["4", "4", "4"]
    assert any(b.is_berth for b in sm.blocks)                         # the berth lines are their own blocks


def test_a_cwn_heading_is_not_taken_for_workings():
    assert model.find_header([("ID", "DAYS", "TIME", "PL", "DESTINATION", "UNIT")])[1].keys() >= {"id", "time"}
    assert "cars" not in model.find_header([("ID", "DAYS", "TIME", "PL", "DESTINATION", "UNIT")])[1]


def test_the_berthing_section_is_read_apart_from_the_trains(tmp_path):
    foot = {"MO": [("Platform 14", "8 387 for 05 05 TO"), ("Platform 15", "EMPTY")]}
    m = read(wf.make(str(tmp_path / "w.xlsx"), "victoria", footer=foot))
    sm = m.sheets["MO"]
    assert [(e["label"], e["text"]) for e in sm.footer][1:] == foot["MO"]
    assert not any(b.base_id.startswith("platform") for b in sm.blocks)
    again = model.model_from_dict(model.model_to_dict(m))               # kept in a comparison CWN's stored data
    assert again.sheets["MO"].footer == sm.footer


def compare(tmp_path, station, edit, footer=None, **kw):
    old = wf.make(str(tmp_path / "old.xlsx"), station, footer=footer)
    new = wf.make(str(tmp_path / "new.xlsx"), station, edit=edit, footer=footer if not kw.get("new_footer")
                  else kw["new_footer"])
    opts = Options(original=old, updated=new, output_dir=str(tmp_path), output_name=kw.get("name", "cmp"),
                   colour=kw.get("colour", "FFFF00"), mode=kw.get("mode", "compare"),
                   count_diagrams=kw.get("count_diagrams", False))
    return engine.run(opts, log=lambda _m: None), opts


def changes(res):
    rows = list(openpyxl.load_workbook(res["report"])["All Changes"].iter_rows(values_only=True))[1:]
    return {(r[1], r[3]): (r[4], r[5]) for r in rows}


def test_workings_are_compared_with_lines_cars_operators_and_colours(tmp_path):
    def edit(tab, rows):
        if tab != "MO":
            return None
        for r in rows:
            if r.get("id") == "1W92":
                r["plat"], r["line"] = "13", "DBS"
            if r.get("id") == "1L04":
                r["time"] = "05.52"
            if r.get("id") == "9O25":
                r["op"] = "GTR"
        rows[3]["cars"] = "(5"                                         # a coupled unit of 1L04
    res, _ = compare(tmp_path, "london bridge", edit)
    got = changes(res)
    assert got[("1W92", "Platform")] == ("14", "13") and got[("1W92", "Line")] == ("DBF", "DBS")
    assert got[("1L04", "Time")] == ("05.50", "05.52")
    assert got[("9O25", "Operator")] == ("TLK", "GTR") and got[("1L04", "Number of cars")] == ("(4", "(5")
    out = openpyxl.load_workbook(res["cwn"], rich_text=True)
    ws = out["MO "]
    hits = [c for row in ws.iter_rows() for c in row if "13" in str(c.value) and c.fill.fgColor.rgb == "FFFFFF00"]
    assert hits, "the changed platform is not highlighted in yellow"
    assert "yellow" in out["Cover "]["A5"].value.lower()


def test_a11_counting_diagram_changes_alters_nothing_in_platform_workings(tmp_path):
    """They have no diagram column, so there is nothing to count (5.0.54)."""
    def edit(tab, rows):
        rows[3]["cars"] = "(5"
    got = [changes(compare(tmp_path, "london bridge", edit, name=f"d{on}", count_diagrams=on)[0])
           for on in (False, True)]
    assert got[0] == got[1] and ("1L04", "Number of cars") in got[0]


def test_berthing_section_changes_are_highlighted_and_reported(tmp_path):
    old = {"MO": [("Platform 14", "8 387 for 05 05 TO"), ("Platform 15", "EMPTY")]}
    new = {"MO": [("Platform 14", "8 387 for 05 06 TO"), ("Platform 15", "EMPTY")]}
    res, _ = compare(tmp_path, "victoria", lambda *_a: None, footer=old, new_footer=new)
    assert changes(res)[("Monday berthing: Platform 14", "Berthing arrangements")] == (
        "8 387 for 05 05 TO", "8 387 for 05 06 TO")
    ws = openpyxl.load_workbook(res["cwn"], rich_text=True)["MO "]
    cell = next(c for row in ws.iter_rows() for c in row if "05 06" in str(c.value))
    assert cell.fill.fgColor.rgb == "FFFFFF00" and "05 05" in str(cell.value)    # old text struck through above
    assert next(c for row in ws.iter_rows() for c in row if c.value == "EMPTY").fill.fill_type is None


def test_a_new_round_keeps_earlier_colours_and_berthing_lines(tmp_path):
    foot = lambda t: {"MO": [("Platform 14", t), ("Platform 15", "EMPTY")]}
    base = wf.make(str(tmp_path / "p1.xlsx"), "brighton", footer=foot("8 387 for 05 05 TO"))
    p2 = wf.make(str(tmp_path / "p2.xlsx"), "brighton", footer=foot("8 387 for 05 06 TO"))
    r1 = engine.run(Options(original=base, updated=p2, output_dir=str(tmp_path), output_name="r1"),
                    log=lambda _m: None)

    def edit(tab, rows):
        for r in rows if tab == "TO" else []:
            if r.get("id") == "1L04":
                r["time"] = "05.55"
    p3 = wf.make(str(tmp_path / "p3.xlsx"), "brighton", edit=edit, footer=foot("8 387 for 05 06 TO"))
    r2 = engine.run(Options(original=r1["cwn"], updated=p3, mode="cumulative", colour="92D050",
                            output_dir=str(tmp_path), output_name="r2"), log=lambda _m: None)
    assert r2["changes"] == 1 and r2["carried"] == 1
    wsm = openpyxl.load_workbook(r2["cwn"], rich_text=True)
    assert next(c for row in wsm["MO "].iter_rows() for c in row if "05 06" in str(c.value)).fill.fgColor.rgb \
        == "FFFFFF00"
    assert next(c for row in wsm["TO "].iter_rows() for c in row if "05.55" in str(c.value)).fill.fgColor.rgb \
        == "FF92D050"
    assert "yellow" in wsm["Cover "]["A5"].value.lower() and "green" in wsm["Cover "]["A5"].value.lower()


def test_acwn_keeps_the_berthing_section_of_a_changed_tab(tmp_path):
    foot = lambda t: {"MO": [("Platform 14", t)], "TO": [("Platform 14", "EMPTY")]}
    old = wf.make(str(tmp_path / "a.xlsx"), "victoria", footer=foot("8 387 for 05 05 TO"))
    new = wf.make(str(tmp_path / "b.xlsx"), "victoria", footer=foot("8 387 for 05 06 TO"))
    res = engine.run(Options(original=old, updated=new, output_type="acwn", output_dir=str(tmp_path),
                             output_name="acwn"), log=lambda _m: None)
    wbk = openpyxl.load_workbook(res["cwn"])
    assert "MO " in wbk.sheetnames and "TO " not in wbk.sheetnames
    assert "05 06 TO" in section(res["cwn"])["Platform 14"]


def test_day_filter_and_batch_names_follow_the_day_tabs(tmp_path):
    from cwn_compare import batch, days
    m = read(wf.make(str(tmp_path / "w.xlsx"), "victoria"))
    cover, guessed = days.coverage(m)
    assert cover == set(range(7)) and not guessed
    only = days.filter_model(m, {0}, cover)
    assert list(only.sheets) == ["MO"] and only.sheets["MO"].footer == m.sheets["MO"].footer
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    for folder, n in ((a, 1), (b, 2)):
        for st in ("Victoria", "Brighton"):
            wf.make(str(folder / f"{st}_May_26_Final_Supp_{n}.xlsx"), st.lower())
    pairs, left_a, left_b = batch.pair_files(str(a), str(b))
    assert len(pairs) == 2 and not left_a and not left_b
    assert all(os.path.basename(o).split("_")[0] == os.path.basename(u).split("_")[0] for o, u in pairs)


def test_live_view_lists_trains_and_the_berthing_lines(tmp_path):
    from rstools.sidebyside import adapters
    foot = lambda t: {"MO": [("Platform 14", t)]}
    old = wf.make(str(tmp_path / "a.xlsx"), "victoria", footer=foot("8 387 for 05 05 TO"))

    def edit(tab, rows):
        for r in rows if tab == "MO" else []:
            if r.get("id") == "1W92":
                r["plat"] = "13"
    new = wf.make(str(tmp_path / "b.xlsx"), "victoria", edit=edit, footer=foot("8 387 for 05 06 TO"))
    res = adapters.cwn(old, new, None, lambda _m: None)
    from rstools.sidebyside.model import CHANGED
    train = next(i for i in res.items if i.label.startswith("1W92") and i.group.strip() == "MO")
    assert train.state == CHANGED and "Platform" in train.status
    foot_item = next(i for i in res.items if "Berthing Arrangements" in i.label and i.group.strip() == "MO")
    assert foot_item.state == CHANGED
    assert foot_item.rows[0].cells[0] == "Platform 14" and "05 06" in foot_item.rows[0].cells[2]


# --------------------------------------------------------------------------- berthing arrangements
def generate(tmp_path, station, tabs=None, xml=(), footer=None):
    src = wf.make(str(tmp_path / "w.xlsx"), station, footer=footer)
    notes = []
    res = wb.add_berthing(src, xml, str(tmp_path), "", notes.append)
    return src, res, notes


def test_platforms_are_added_up_and_checked_against_the_next_day(tmp_path):
    src, res, notes = generate(tmp_path, "victoria")
    got = section(res.chart, "MO")
    assert got["Platform 14"] == "8 387 for 05 05 TO"                  # two units of 4
    assert got["Platform 15"] == "12 377 for 05 50 TO"                 # 15 and 15F, three units
    assert got["Platform 16"] == "4 377 for RP 06 20 TO"               # leaves as the rear portion
    assert got["Platform 9"] == "EMPTY" and got["Platform 19"] == "EMPTY"
    assert section(res.chart, "SO")["Platform 14"] == "8 387 for 05 05 SUN"      # Victoria writes Sunday as SUN
    assert not [n for n in notes if "platform" in n.lower() and n.startswith("CHECK")]


def test_sidings_come_from_the_trains_that_take_the_units_out(tmp_path):
    src, res, notes = generate(tmp_path, "victoria")
    got = section(res.chart, "MO")
    assert got["NO 1 CARRIAGE SIDING"] == "8 377 for 05+28 TO" and got["NO 2 CARRIAGE SIDING"] == "EMPTY"
    assert got["BATTERSEA PIER NO 1 SIDING"] == "EMPTY"
    assert any("check the road" in n for n in notes)                    # no XML: the road is a guess
    assert section(res.chart, "SO")["NO 1 CARRIAGE SIDING"] == "8 377 for 05+28 SUN"


SIDING_SCRIPT = """
from cwn_compare.model import build_sheet
from cwn_compare.workings_berthing import LAYOUTS, _siding_units
cols = {"id": 1, "time": 2, "plat": 3, "dest": 4, "cars": 5, "unit": 6, "op": 7, "dep": 8, "from": 9}
def tab(title, rows):
    specs = [{"r": i + 2, "v": list(r), "b": False, "i": False, "fill": None} for i, r in enumerate(rows)]
    return build_sheet(title, 1, cols, 9, specs)
mo = tab("MO", [("5A01", "21.40", "4", "Brighton Wall Siding", "4", "377", "SN", "", ""),
                ("", "", "", "", "4", "387", "SN", "", "")])
to = tab("TO", [("1A01", "05.50", "4", "Victoria", "4", "377", "SN", "05.45", "Brighton Wall Siding"),
                ("", "", "", "", "4", "387", "SN", "", "")])
print(_siding_units({0: mo, 1: to}, LAYOUTS["brighton"], None, lambda m: None)[0])
"""


def test_siding_roads_are_the_same_every_run():
    """Two classes leaving a siding on one departure (no XML roads) were put on the roads in set order, which
    changes with Python's hash seed: the same files gave different berthing arrangements."""
    import subprocess
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    seen = set()
    for seed in ("1", "2", "3", "4", "5"):
        res = subprocess.run([sys.executable, "-c", SIDING_SCRIPT], cwd=root, capture_output=True, text=True,
                             timeout=60, env=dict(os.environ, PYTHONHASHSEED=seed), check=False)
        assert res.returncode == 0, res.stderr
        seen.add(res.stdout)
    assert len(seen) == 1


def test_the_road_comes_from_an_attune_xml(tmp_path):
    from test_berthing import diagram, train, xml
    trains = [train("5V74", "1", [("VICT", "23:30:00", "VICTCS", "23:50:00", "10", "S2")]),
              train("1C04", "2", [("VICTCS", "05:28:00", "VICT", "05:32:00", "S2", "19")])]
    diagrams = [diagram(1, "377/4", [("VICT", "23:30:00", "VICTCS", "23:50:00", "5V74", "1", [])], "BI60 05+28"),
                diagram(60, "377/4", [("VICTCS", "05:28:00", "VICT", "05:32:00", "1C04", "2", [])], "Stabld")]
    (tmp_path / "plan.xml").write_text(xml(trains, diagrams))
    src, res, notes = generate(tmp_path, "victoria", xml=[str(tmp_path / "plan.xml")])
    got = section(res.chart, "MO")
    assert got["NO 2 CARRIAGE SIDING"] == "8 377 for 05+28 TO" and got["NO 1 CARRIAGE SIDING"] == "EMPTY"


def test_each_stations_own_wording(tmp_path):
    _src, lb, _n = generate(tmp_path, "london bridge")
    assert section(lb.chart, "SO")["Platform 10"] == "8 700 TLK for 09 10 SuO"      # TLK shown, Sunday as SuO
    sub = tmp_path / "b"
    sub.mkdir()
    _src, br, _n = generate(sub, "brighton")
    assert section(br.chart, "MO")["Platform 10"] == "8 700 for 09 10 TO"             # Brighton does not say TLK
    assert {"Wall Sdg Rec", "Wall Sdg 2"} <= set(section(br.chart, "MO"))


def test_a_hand_made_section_is_replaced_and_the_differences_logged(tmp_path):
    foot = {"MO": [("Platform 14", "8 387 for 05 07 TO"), ("Platform 15", "12 377 for 05 50 TO"),
                   ("Platform 16", "4 377 for RP 06 20 TO")]}
    src, res, notes = generate(tmp_path, "victoria", footer=foot)
    assert any(n.startswith("DIFFERENT") and "Platform 14" in n and "05 07" in n for n in notes)
    assert not any("Platform 15" in n and n.startswith("DIFFERENT") for n in notes)
    assert "05 05" in section(res.chart, "MO")["Platform 14"]
    assert "05 07" in section(src, "MO")["Platform 14"]                  # the original is untouched


def test_a_unit_berthed_for_longer_is_added_from_the_next_tab(tmp_path):
    def edit(tab, rows):                          # Friday's tab forgets the berth lines of platform 16
        return [r for r in rows if not (tab == "FO" and str(r.get("dest", "")).startswith("Berth BI160"))]
    src = wf.make(str(tmp_path / "w.xlsx"), "victoria", edit=edit)
    notes = []
    res = wb.add_berthing(src, (), str(tmp_path), "", notes.append)
    assert section(res.chart, "FO")["Platform 16"] == "4 377 for RP 06 20 SO"
    assert any(n.startswith("Note:") and "added from" in n for n in notes)


def test_output_names_never_overwrite_and_bad_input_is_explained(tmp_path):
    src = wf.make(str(tmp_path / "w.xlsx"), "victoria")
    one = wb.add_berthing(src, (), str(tmp_path))
    two = wb.add_berthing(src, (), str(tmp_path))
    assert one.chart != two.chart and os.path.isfile(one.chart) and os.path.isfile(two.chart)
    with pytest.raises(wb.WorkingsError, match="could not be found"):
        wb.add_berthing(str(tmp_path / "missing.xlsx"))
    other = tmp_path / "other.xlsx"
    openpyxl.Workbook().save(str(other))
    with pytest.raises(wb.WorkingsError, match="No platform workings day tabs"):
        wb.add_berthing(str(other), (), str(tmp_path))
    # K6: a CWN whose station tab is named like a day code (Southease, SUO) is not taken for workings
    import test_compare as tc
    cwn = str(tmp_path / "cwn.xlsx")
    tc.make(cwn, tc.BTN_ORIG, tc.VIC_ORIG, order=("Cover", "BTN", "SUO"))
    with pytest.raises(wb.WorkingsError, match="No platform workings day tabs"):
        wb.add_berthing(cwn, (), str(tmp_path))


def test_command_line(tmp_path, capsys):
    import TrainPlanningTools as cli
    src = wf.make(str(tmp_path / "w.xlsx"), "brighton")
    cli.main(["workings-berthing", "--workings", src, "--out", str(tmp_path), "--name", "done"])
    out = capsys.readouterr().out
    assert "Saved:" in out and os.path.isfile(tmp_path / "done.xlsx")
    with pytest.raises(SystemExit) as bad:
        cli.main(["workings-berthing", "--workings", str(tmp_path / "nope.xlsx")])
    assert bad.value.code == 2 and "could not be found" in capsys.readouterr().err
    other = tmp_path / "other.xlsx"
    openpyxl.Workbook().save(str(other))
    with pytest.raises(SystemExit) as bad:
        cli.main(["workings-berthing", "--workings", str(other), "--out", str(tmp_path)])
    assert bad.value.code == 1 and "Error:" in capsys.readouterr().out


def test_a_longer_section_never_overwrites_what_follows_it(tmp_path):
    src = wf.make(str(tmp_path / "w.xlsx"), "victoria")                 # no section yet: one is added
    book = openpyxl.load_workbook(src)
    ws = book["MO "]
    last = max(r for r in range(1, ws.max_row + 1) if ws.cell(row=r, column=1).value)
    ws.cell(row=last + 8, column=1, value="Signed: the planner")      # a note where the new section goes
    book.save(src)
    res = wb.add_berthing(src, (), str(tmp_path))
    out = openpyxl.load_workbook(res.chart)["MO "]
    assert any(out.cell(row=r, column=1).value == "Signed: the planner" for r in range(1, out.max_row + 1))
    assert "05 05" in section(res.chart, "MO")["Platform 14"]


def test_a_class_with_a_sub_class_still_finds_its_road(tmp_path):
    roads = {(0, 1, "377", (5 * 60 + 28) % 1440, 0): 1}
    lay = wb.LAYOUTS["victoria"]
    sid = lay.sidings[0]
    unit = wb.Unit(8, "377/4", "", "05+28", 1, 5 * 60 + 28, False, "train")
    got = dict(wb._assign_roads(0, sid, [unit], roads, lay, lambda _m: None))
    assert got[sid.roads[1][0]].startswith("8 377")


def test_live_view_shows_berthing_lines_only_in_the_original(tmp_path):
    from rstools.sidebyside import adapters
    a = wf.make(str(tmp_path / "a.xlsx"), "victoria", footer={"MO": [("Platform 14", "8 387 for 05 05 TO"),
                                                                     ("Platform 9", "EMPTY")]})
    b = wf.make(str(tmp_path / "b.xlsx"), "victoria", footer={"MO": [("Platform 14", "8 387 for 05 05 TO")]})
    res = adapters.compute("cwn", {"a": [a], "b": [b]})
    foot = next(i for i in res.items if i.key.endswith("|footer|n") and "MO" in i.key)
    gone = [r for r in foot.rows if r.cells[0] == "Platform 9"]
    assert gone and gone[0].state == adapters.REMOVED and foot.state == adapters.CHANGED


def test_the_change_report_lists_day_tabs_monday_first_without_trailing_spaces(tmp_path):
    wf.make_smoke(str(tmp_path))
    opts = Options(original=str(tmp_path / "wk_a.xlsx"), updated=str(tmp_path / "wk_b.xlsx"),
                   output_dir=str(tmp_path), output_name="cmp")
    res = engine.run(opts, log=lambda _m: None)
    rep = openpyxl.load_workbook(res["report"])
    order = ["MO", "TO", "WO", "ThO", "FO", "SO", "SuO"]
    assert [r[0] for r in rep["All Changes"].iter_rows(min_row=2, values_only=True) if r[0]] == order
    assert rep["Changes by Train"]["C2"].value == ", ".join(order)
    summary = [r[0] for r in rep["Summary"].iter_rows(values_only=True)]
    start = summary.index("Tab") + 1
    assert summary[start:start + 7] == order


def test_the_command_line_says_saved_once(tmp_path, capsys):
    import TrainPlanningTools as cli
    src = wf.make(str(tmp_path / "w.xlsx"), "brighton")
    cli.main(["workings-berthing", "--workings", src, "--out", str(tmp_path), "--name", "done"])
    assert capsys.readouterr().out.count("Saved:") == 1


_DATES = {"SuO": 13, "MO": 14, "TO": 15, "WO": 16, "ThO": 17, "FO": 18, "SO": 19}


def dated(path, week=0):
    """The workings with each day tab named with its date ('MO 14-12-26'), as TRENT exports them."""
    book = openpyxl.load_workbook(path)
    for ws in book.worksheets:
        code = ws.title.strip()
        if code in _DATES:
            ws.title = f"{code} {_DATES[code] + 7 * week}-12-26"
    book.save(path)
    return path


def test_day_tabs_named_with_their_dates_get_berthing_arrangements(tmp_path):
    src = dated(wf.make(str(tmp_path / "w.xlsx"), "victoria"))
    res = wb.add_berthing(src, (), str(tmp_path))
    out = openpyxl.load_workbook(res.chart)
    got = {}
    for row in out["MO 14-12-26"].iter_rows(values_only=True):
        cells = [str(v) for v in row if v not in (None, "")]
        if len(cells) == 2:
            got[cells[0]] = cells[1]
    assert got["Platform 14"] == "8 387 for 05 05 TO"
    assert "7 day tab" in res.summary


def test_dated_day_tabs_of_different_weeks_are_compared_day_by_day(tmp_path):
    def edit(tab, rows):
        if tab == "MO":
            for r in rows:
                if r.get("id") == "1L04":
                    r["time"] = "05.52"
    old = dated(wf.make(str(tmp_path / "old.xlsx"), "london bridge"), 0)
    new = dated(wf.make(str(tmp_path / "new.xlsx"), "london bridge", edit=edit), 1)
    opts = Options(original=old, updated=new, output_dir=str(tmp_path), output_name="cmp", colour="FFFF00",
                   mode="compare")
    got = changes(engine.run(opts, log=lambda _m: None))
    assert got[("1L04", "Time")] == ("05.50", "05.52")
    assert len(got) == 1                                               # no tab reported as removed or new


def test_a_new_round_keeps_earlier_changes_when_the_dated_tabs_are_renamed(tmp_path):
    """HIGH-06 / TEST-16: the next issue names its day tabs with the next week's dates; the earlier round's
    changes are still carried forward (re-keyed to the renamed tabs), not dropped."""
    def edit_mo(tab, rows):
        for r in rows if tab == "MO" else []:
            if r.get("id") == "1L04":
                r["time"] = "05.52"

    def edit_to(tab, rows):
        edit_mo(tab, rows)
        for r in rows if tab == "TO" else []:
            if r.get("id") == "1L04":
                r["time"] = "05.55"
    p1 = dated(wf.make(str(tmp_path / "p1.xlsx"), "brighton"), 0)
    p2 = dated(wf.make(str(tmp_path / "p2.xlsx"), "brighton", edit=edit_mo), 0)
    r1 = engine.run(Options(original=p1, updated=p2, output_dir=str(tmp_path), output_name="r1"),
                    log=lambda _m: None)
    assert r1["changes"] == 1
    p3 = dated(wf.make(str(tmp_path / "p3.xlsx"), "brighton", edit=edit_to), 1)
    r2 = engine.run(Options(original=r1["cwn"], updated=p3, mode="cumulative", colour="92D050",
                            output_dir=str(tmp_path), output_name="r2"), log=lambda _m: None)
    assert r2["changes"] == 1 and r2["carried"] == 1
    wsm = openpyxl.load_workbook(r2["cwn"], rich_text=True)
    assert next(c for row in wsm["MO 21-12-26"].iter_rows() for c in row
                if "05.52" in str(c.value)).fill.fgColor.rgb == "FFFFFF00"
    rows = list(openpyxl.load_workbook(r2["report"])["All Changes"].iter_rows(values_only=True))[1:]
    tabs = {r[1] for r in rows}                                       # Round, Tab, Train, ...
    assert tabs == {"MO 21-12-26", "TO 22-12-26"}


@pytest.mark.parametrize("plat", ["", "Sdg"])
def test_a_berth_departure_with_no_platform_number_is_left_out_and_logged(tmp_path, plat):
    """MED-04 / TEST-17: a train leaving a berth with a blank or 'Sdg' platform no longer crashes the run."""
    def edit(tab, rows):
        for r in rows if tab == "TO" else []:
            if r.get("id") == "1W92":
                r["plat"] = plat
    src = wf.make(str(tmp_path / "w.xlsx"), "victoria", edit=edit)
    notes = []
    res = wb.add_berthing(src, (), str(tmp_path), "", notes.append)
    assert os.path.isfile(res.chart)
    assert any(n.startswith("CHECK") and "1W92" in n and "no platform" in n for n in notes)
    assert wb.station_layout("Somewhere", seen=["3", "Sdg", "", "10"]).platforms == ["3", "10", "Sdg"]


def test_an_earlier_change_whose_tab_is_gone_is_named_in_the_log(tmp_path):
    """HIGH-06: an earlier change on a tab the updated CWN no longer has is reported, not dropped silently."""
    def edit_mo(tab, rows):
        for r in rows if tab == "MO" else []:
            if r.get("id") == "1L04":
                r["time"] = "05.52"
    p1 = wf.make(str(tmp_path / "p1.xlsx"), "brighton")
    p2 = wf.make(str(tmp_path / "p2.xlsx"), "brighton", edit=edit_mo)
    r1 = engine.run(Options(original=p1, updated=p2, output_dir=str(tmp_path), output_name="r1"),
                    log=lambda _m: None)
    p3 = wf.make(str(tmp_path / "p3.xlsx"), "brighton", edit=edit_mo)
    book = openpyxl.load_workbook(p3)
    book.remove(book["MO "])
    book.save(p3)
    log = []
    r2 = engine.run(Options(original=r1["cwn"], updated=p3, mode="cumulative", colour="92D050",
                            output_dir=str(tmp_path), output_name="r2"), log=log.append)
    assert r2["carried"] == 0
    assert any(m.startswith("Warning: 1 earlier change not carried forward") for m in log), log


def test_each_platform_line_can_have_a_hover_note(tmp_path):
    """Notes on each cell (4.37.31): each train berthed at the platform, its units and the train they leave on."""
    src = wf.make(str(tmp_path / "w.xlsx"), "victoria")
    res = wb.add_berthing(src, (), str(tmp_path), "notes", cell_notes=["units", "trains"])
    ws = openpyxl.load_workbook(res.chart)["MO "]
    notes = {str(row[0].value): c.comment.text for row in ws.iter_rows() for c in row
             if c.comment is not None and row[0].value}
    assert set(notes) >= {"Platform 14", "Platform 15", "Platform 16"} and "Platform 9" not in notes
    assert all(line.startswith("In on ") for line in notes["Platform 15"].split("\n"))
    assert " – out on " in notes["Platform 14"] and notes["Platform 14"].endswith(" TO")
    assert " BI56 " in notes["Platform 14"].split("\n")[0]
    trains = openpyxl.load_workbook(wb.add_berthing(src, (), str(tmp_path), "trains", cell_notes=["trains"]).chart)
    assert any(c.comment and c.comment.text.startswith("In on 1F71 at 23.50 \u2013 out on 1R06")
               for row in trains["MO "].iter_rows() for c in row)
    plain = openpyxl.load_workbook(wb.add_berthing(src, (), str(tmp_path), "plain").chart)["MO "]
    assert all(c.comment.text.startswith("Check the road") for row in plain.iter_rows() for c in row if c.comment)


@pytest.mark.parametrize("text, minutes", [("05.34+1", 334 + 1440), ("5.34+1", 334 + 1440), ("5.34 +1", 334 + 1440),
                                           ("05+34", 334), ("5+34", 334), ("5+34+1", 334 + 1440), ("23.10", 1390)])
def test_the_next_day_mark_is_read_after_a_one_digit_hour(text, minutes):
    """Berthing in platform workings took '+1' only after a two-digit hour, so '5.34+1' lost its next day."""
    from cwn_compare import workings_berthing as WB
    assert WB._minutes(text) == minutes


def edited(tmp_path, edit):
    src = wf.make(str(tmp_path / "e.xlsx"), "victoria", edit=edit)
    notes = []
    return section(wb.add_berthing(src, (), str(tmp_path), "", notes.append).chart, "MO"), notes


def test_audit5_a_siding_move_after_midnight_comes_after_the_evenings(tmp_path):
    """STK-10: a unit in at 22+00 and out at 00+30 was counted out before it came in, so the siding never emptied."""
    def edit(day, rows):
        return rows if day != "MO" else rows + [
            wf.r(id="5Z01", time="22+00", plat="12", dest="Victoria C.H.S.", cars="4", unit="455", dep="21.00",
                 frm="Epsom", due="21.40", in_id="2Z00"),
            wf.r(id="5Z02", time="00+40", plat="12", dest="Selhurst Depot", cars="4", unit="455", dep="00+30",
                 frm="Victoria C.H.S.", due="00+34", in_id="5Z03")]
    got, notes = edited(tmp_path, edit)
    assert not any("455" in text for text in got.values())


def test_audit5_a_berth_note_and_its_empty_train_are_one_unit(tmp_path):
    """STK-11: a note of 05.05 and a train of 05+05 were taken for two units (16 cars for 8)."""
    def edit(day, rows):
        for r in rows:
            if r.get("id") == "1W92":
                r["time"], r["id"] = "05+05", "5W92"
        return rows
    got, notes = edited(tmp_path, edit)
    assert got["Platform 14"] == "8 387 for 05 05 TO"
    assert not [n for n in notes if "Monday platform 14" in n]
