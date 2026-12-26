"""A CWN made from the Attune XML (cwn_compare.fromxml; synthetic XML and VPT only)."""
import datetime
import os
import sys

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from cwn_compare import fromxml as FX
from rstools.berthing.xmlread import read_xml
from test_berthing import WEEKDAYS, diagram, train, xml
import vpt_fixture

MON_TO_THU = "NNYYYYNNN"
FRI = "NNNNNNYNN"
MONDAY = datetime.date(2026, 12, 14)
TABS = [("BTN", "Brighton (BTN)", frozenset({"BRGHTN"})), ("HOV", "Hove (HOV)", frozenset({"HOVE"}))]


def plan_xml(tmp_path):
    """5A01BS brings BI1 (front) and BI2 from Lovers Walk to Brighton P2; they leave as 1A02BS at 05:20 for
    Worthing, BI2 (on Fridays BI3 in its place) coming off at Hove, where its diagram ends."""
    trains = [train("5A01BS", "1", [("LOVRSWS", "05:00:00", "BRGHTN", "05:10:00", "", "2")], WEEKDAYS),
              train("1A02BS", "2", [("BRGHTN", "05:20:00", "HOVE", "05:25:00", "2", "1"),
                                    ("HOVE", "05:26:00", "WRTHING", "05:40:00", "1", "3")], WEEKDAYS)]
    diagrams = [diagram(1, "387/3", [("LOVRSWS", "05:00:00", "BRGHTN", "05:10:00", "5A01BS", "1", [1, 2]),
                                     ("BRGHTN", "05:20:00", "WRTHING", "05:40:00", "1A02BS", "2", [1, 2])],
                        "Stabld", WEEKDAYS)]
    for num, days in ((2, MON_TO_THU), (3, FRI)):
        diagrams.append(diagram(num, "387/3",
                                [("LOVRSWS", "05:00:00", "BRGHTN", "05:10:00", "5A01BS", "1", [1, num]),
                                 ("BRGHTN", "05:20:00", "HOVE", "05:25:00", "1A02BS", "2", [1, num])],
                                f"BI{num} 05+00 (R)", days))
    path = tmp_path / "plan.xml"
    path.write_text(xml(trains, diagrams, start="2026-12-13", end="2027-05-15"))
    return str(path)


def _vleg(path_id, order, frm, to, start, end, acts=""):
    return vpt_fixture.row(vpt_fixture.LEG, {0: "04", 1: path_id, 2: str(order), 3: frm, 4: to, 9: str(end),
                                             11: str(start), 20: acts, 26: "S"})


def write_vpt(path, acts_at_hove=""):
    head = vpt_fixture.row(vpt_fixture.TRAIN, {0: "01", 1: "1A02BS  ", 2: "20261214", 3: "L", 6: "7", 12: "20270514",
                                               13: "62"})
    legs = [_vleg("7", 1, "BRGHTN", "HOVE", 19200, 19500), _vleg("7", 2, "HOVE", "WRTHING", 19560, 20400, acts_at_hove)]
    return vpt_fixture.write(path, "20261213", "20270515", [head, *legs])


def built(tmp_path, acts=None):
    return {t.code: t for t in FX.build(read_xml(plan_xml(tmp_path)), acts, FX.Learned(), MONDAY, FX.WEEKDAYS,
                                         crs={}, tabs=TABS)}


def test_a_starting_train_shows_its_units_inward_and_day_versions(tmp_path):
    tab = built(tmp_path)["BTN"]
    trains = [b for b in tab.blocks if not b.content.berth]
    assert [b.code(FX.WEEKDAYS) for b in trains] == ["FSX", "FO"]
    c = trains[0].content
    assert (c.id, c.loc, c.time, c.plat, c.dest) == ("1A02BS", "S", "05.20", "2", "WRTHING")
    assert [(u.fleet, u.diag) for u in c.units] == [("387/3", "1"), ("387/3", "2")]
    assert (c.dep, c.frm, c.inwards, c.in_id) == ("05+00", "LOVRSWS", "05+10", "5A01BS")
    assert [u.diag for u in trains[1].content.units] == ["1", "3"]


def test_a_dividing_train_shows_each_portions_end_in_brackets(tmp_path):
    tab = built(tmp_path)["BTN"]
    rows = FX.rows_of(tab.blocks[0], FX.WEEKDAYS)
    assert rows[0][4] == "WRTHING" and rows[1][4] == "[Hove]" or rows[1][4] == "[HOVE]"
    assert rows[0][5] == "(387/3" and rows[1][8] == "2)"


def test_units_coming_off_make_the_train_start_there(tmp_path):
    tab = built(tmp_path)["HOV"]
    c = next(b.content for b in tab.blocks if not b.content.berth)
    assert (c.loc, c.time, c.in_id) == ("S", "05.26", "1A02BS")
    assert [u.diag for u in c.units] == ["1"]


def test_a_diagram_ending_at_a_place_berths_there_with_its_next_working(tmp_path):
    tab = built(tmp_path)["HOV"]
    berths = sorted((b.content.dest, b.code(FX.WEEKDAYS)) for b in tab.blocks if b.content.berth)
    assert berths == [("Berth BI2 05+00 (2)", "FSX"), ("Berth BI3 05+00 (2)", "FO")]
    c = next(b.content for b in tab.blocks if b.content.berth)
    assert (c.frm, c.dep, c.inwards, c.in_id, c.plat) == ("Brighton", "05.20", "05.25", "1A02BS", "1")


@pytest.mark.parametrize("acts, loc", [("", "S"), ("RM", "S")])
def test_the_vpt_activities_are_read(tmp_path, acts, loc):
    from rstools.timetable import vpt
    got = vpt.activities(write_vpt(tmp_path / "plan.vpt", acts))
    days, at = got["1A02BS"][0]
    assert days == frozenset(range(5))
    assert at.get("HOVE", frozenset()) == (frozenset({"RM"}) if acts else frozenset())


def test_a_reversal_in_the_vpt_makes_a_through_train_start(tmp_path):
    """Without its units changing, 1A02BS calls at Hove (C); reversing there (VPT 'RM'), it starts (S)."""
    from rstools.timetable import vpt
    trains = [train("1A02BS", "2", [("BRGHTN", "05:20:00", "HOVE", "05:25:00", "2", "1"),
                                    ("HOVE", "05:26:00", "WRTHING", "05:40:00", "1", "3")], WEEKDAYS)]
    diagrams = [diagram(1, "387/3", [("BRGHTN", "05:20:00", "WRTHING", "05:40:00", "1A02BS", "2", [])],
                        "Stabld", WEEKDAYS)]
    (tmp_path / "p.xml").write_text(xml(trains, diagrams))
    x = read_xml(str(tmp_path / "p.xml"))
    for acts, loc in (("", "C"), ("RM", "S")):
        found = vpt.activities(write_vpt(tmp_path / f"{acts or 'none'}.vpt", acts))
        tab = {t.code: t for t in FX.build(x, found, FX.Learned(), MONDAY, FX.WEEKDAYS, crs={}, tabs=TABS)}["HOV"]
        c = tab.blocks[0].content
        assert c.loc == loc
        if loc == "C":
            assert (c.frm, c.dep, c.in_id) == ("Brighton", "05.20", "1A02BS")


def test_a_place_left_twice_has_each_visits_own_activities(tmp_path):
    """5.0.57: a train that calls at Hove, turns at Worthing and reverses at Hove on the way back calls (C) the first
    time and starts (S) the second: the reversal was given to both. A VPT with another number of visits than the XML
    does not say which it is at, so both have it, as before."""
    from rstools.timetable import vpt
    route = ["BRGHTN", "HOVE", "WRTHING", "HOVE", "LOVRSWS"]
    legs = [(a, f"05:{20 + 5 * n}:00", b, f"05:{25 + 5 * n}:00", "1", "1")
            for n, (a, b) in enumerate(zip(route, route[1:]))]
    trains = [train("1A02BS", "2", legs, WEEKDAYS)]
    diagrams = [diagram(1, "387/3", [("BRGHTN", "05:20:00", "LOVRSWS", "05:40:00", "1A02BS", "2", [])], "Stabld",
                        WEEKDAYS)]
    head = vpt_fixture.row(vpt_fixture.TRAIN, {0: "01", 1: "1A02BS  ", 2: "20261214", 3: "L", 6: "7", 12: "20270514",
                                               13: "62"})
    rows = [_vleg("7", n, a, b, 19200 + 300 * n, 19500 + 300 * n, "RM" if n == 3 else "")
            for n, (a, b) in enumerate(zip(route, route[1:]))]
    rows.append(_vleg("7", 4, "LOVRSWS", "LOVRSWS", 20400, 0))
    whole = vpt.activities(vpt_fixture.write(tmp_path / "a.vpt", "20261213", "20270515", [head, *reversed(rows)]))
    at = whole["1A02BS"][0][1]
    assert at["HOVE"] == at["HOVE", 1] == {"RM"} and at["HOVE", 0] == frozenset() and ("BRGHTN", 0) not in at
    once = vpt.activities(vpt_fixture.write(tmp_path / "b.vpt", "20261213", "20270515", [head, rows[0], *rows[2:]]))
    for acts, first in ((whole, "C"), (once, "S")):
        blocks = _tabs(tmp_path, trains, diagrams, TABS, acts=acts)["HOV"]
        assert [(b.content.time, b.content.loc) for b in blocks] == [("05.25", first), ("05.35", "S")]


def test_learned_route_lines_are_used_for_the_same_route(tmp_path):
    learned = FX.Learned(dest_lines={("BRGHTN", "HOVE", "WRTHING"): ("(via Hove)",)})
    tab = {t.code: t for t in FX.build(read_xml(plan_xml(tmp_path)), None, learned, MONDAY, FX.WEEKDAYS, crs={},
                                       tabs=TABS)}["BTN"]
    assert tab.blocks[0].content.lines == ("(via Hove)",)
    assert FX.rows_of(tab.blocks[0], FX.WEEKDAYS)[-1][4] == "(via Hove)"


def test_times_are_written_as_trent_writes_them():
    assert FX.hm(5 * 3600 + 20 * 60, ".") == "05.20"
    assert FX.hm(86400 + 30 * 60, ".") == "00.30+1"
    assert FX.hm(None, "+") == ""
    assert FX.diag_number("BI19") == "19" and FX.diag_number("SU303") == "303"


def test_the_whole_run_writes_a_cwn(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    res = FX.create_cwn(plan_xml(tmp_path), write_vpt(tmp_path / "plan.vpt"), "", "SX", "2026-12-14", str(out),
                        title="SX Test")
    wb = openpyxl.load_workbook(res["path"])
    assert wb.sheetnames[0] == "Cover"
    cover = [r[0] for r in wb["Cover"].iter_rows(max_col=1, values_only=True)]
    assert "Carriage Working Notice" in cover and "SX Test" in cover and "14/12/26 To 14/05/27" in cover
    ws = wb["BTN"]                                    # (its CRS code: the shipped station codes)
    assert [c.value for c in ws[2]][:5] == ["ID", "DAYS", "TIME", "PL", "DESTINATION"]
    assert ws["A3"].value == "1A02BS" and ws["A3"].font.name == "Courier New"
    from cwn_compare.loader import load_any
    from cwn_compare.model import parse_workbook
    m = parse_workbook(load_any(res["path"]))        # the CWN tools read it as they read TRENT's
    assert {b.base_id.upper() for b in m.sheets["BTN"].blocks if not b.is_berth} == {"1A02BS"}


def _earlier_cwn(tmp_path, name, changes, days="SX", week="2026-12-14"):
    """The plan's own CWN as TRENT might have sent it earlier: `changes` puts text in a column of the rows it names,
    {(tab, train or 'Berth', diagram's cell): {column: text}}."""
    out = tmp_path / "earlier"
    out.mkdir(exist_ok=True)
    made = FX.create_cwn(plan_xml(tmp_path), "", "", days, week, str(out), name)["path"]
    wb = openpyxl.load_workbook(made)
    done = set()
    for tab, headcode, diag in changes:
        shown = ""
        for row in wb[tab].iter_rows(min_row=3):
            shown = row[0].value or ("Berth" if str(row[4].value or "").startswith("Berth") else shown)
            if (shown, row[8].value) == (headcode, diag):
                for col, text in changes[tab, headcode, diag].items():
                    row[col].value = text
                done.add((tab, headcode, diag))
    assert done == set(changes)
    wb.save(made)
    return made


def _units_in(path):
    """{(tab, train or 'Berth', DAYS): [(AM, diagram)]} of a CWN's rows."""
    out = {}
    for ws in openpyxl.load_workbook(path).worksheets[1:]:
        key = None
        for r in ws.iter_rows(min_row=3, values_only=True):
            if r[0] or str(r[4] or "").startswith("Berth"):
                key = (ws.title, r[0] or "Berth", r[1])
            if r[8]:
                out.setdefault(key, []).append((r[6], r[8]))
    return out


AM, DIAG = 6, 8


def test_the_am_column_and_the_diagram_letters_come_from_an_earlier_cwn(tmp_path):
    """(26 Dec 2026, the owner) Neither is in the XML. Friday's 1A02BS has BI3 where the other days have BI2: each
    takes its own; a train the earlier CWN lettered nothing for stays plain, and the counts are said."""
    earlier = _earlier_cwn(tmp_path, "Earlier SX", {
        ("BTN", "1A02BS", "1)"): {AM: "LVW", DIAG: "1A)"}, ("BTN", "1A02BS", "2)"): {AM: "HOV", DIAG: "2A)"},
        ("WRTHING", "Berth", "1"): {DIAG: "1B"}})
    out = tmp_path / "out"
    out.mkdir()
    logged = []
    res = FX.create_cwn(plan_xml(tmp_path), "", earlier, "SX", "2026-12-14", str(out), log=logged.append)
    got = _units_in(res["path"])
    assert got[("BTN", "1A02BS", "FSX")] == [("LVW", "1A)"), ("HOV", "2A)")]
    assert got[("BTN", "1A02BS", "FO")] == [("LVW", "1A)"), (None, "3)")]
    assert [v for k, v in got.items() if k[:2] == ("WRTHING", "Berth")] == [[(None, "1B")]]
    assert res["summary"].endswith("From the earlier CWN: AM for 1 train (1 have none there, 0 are not in it) and "
                                   "letters for 2 diagrams (0 are not in it).")
    assert not any("by the train alone" in x for x in logged)
    plain = FX.create_cwn(plan_xml(tmp_path), "", "", "SX", "2026-12-14", str(out))
    assert {a for rows in _units_in(plain["path"]).values() for a, _d in rows} == {None}
    assert "earlier CWN" not in plain["summary"]


def test_a_train_on_another_diagram_takes_am_by_the_train_alone_and_no_letter(tmp_path):
    from cwn_compare import amletters as AL
    earlier = AL.Earlier({("5A01BS", "9", 0, False): ("LVW", "A"), ("1A02BS", "7", 0, False): ("BTN", "A")},
                         {("5A01BS", 0): "LVW"}, {("9", 0), ("7", 0)}, frozenset({0}))
    tab = built(tmp_path)["HOV"]
    tab.blocks = [FX.Block(FX.Content("5A01BS", "S", "05+00", "1", "Hove", (FX.Unit("387/3", "19"),)), {0, 1}, (0, 0)),
                  FX.Block(FX.Content("1A02BS", "S", "05.20", "1", "Hove", (FX.Unit("387/3", "7"),)), {4}, (1, 4))]
    counts = AL.fill([tab], earlier)
    assert [(b.content.units[0].am, b.content.units[0].diag, b.days) for b in tab.blocks] == [
        ("LVW", "19", {0, 1}), ("", "7", {4})]         # (a day it does not cover teaches nothing)
    assert counts.notes() == ["1 train took AM by the train alone, as the diagram number is not the earlier CWN's."]
    assert (len(counts.with_am), len(counts.not_in_it), counts.lettered) == (1, 1, set())


def test_an_earlier_cwn_of_other_days_gives_no_am_or_letters(tmp_path):
    trains = [train("5A01BS", "1", [("BRGHTN", "05:00:00", "HOVE", "05:10:00", "1", "1")], "NNNNNNNYN")]
    unit = diagram(1, "387/3", [("BRGHTN", "05:00:00", "HOVE", "05:10:00", "5A01BS", "1", [1])], "Stabld", "NNNNNNNYN")
    sat = tmp_path / "sat.xml"
    sat.write_text(xml(trains, [unit], start="2026-12-13", end="2027-05-15"))
    out = tmp_path / "out"
    out.mkdir()
    earlier = FX.create_cwn(str(sat), "", "", "SO", "2026-12-14", str(out), "Earlier SO")["path"]
    res = FX.create_cwn(plan_xml(tmp_path), "", earlier, "SX", "2026-12-14", str(out))
    assert any(w.startswith("The earlier CWN is not for SX days") for w in res["warnings"])
    assert "From the earlier CWN" not in res["summary"]


def test_bad_choices_are_refused(tmp_path):
    with pytest.raises(FX.BuildError):
        FX.create_cwn(plan_xml(tmp_path), days="XX")
    with pytest.raises(FX.BuildError, match="Monday"):
        FX.create_cwn(plan_xml(tmp_path), week="2026-12-15", out_dir=str(tmp_path))


def make_smoke(folder):
    """The exe smoke test's files: cwnbuild.xml and cwnbuild.vpt, for a CWN made from the XML, and cwncheck.xlsx, a
    CWN to check against them, with a time and a platform that differ."""
    import pathlib
    os.makedirs(folder, exist_ok=True)
    src = plan_xml(pathlib.Path(folder))
    os.replace(src, os.path.join(folder, "cwnbuild.xml"))
    write_vpt(os.path.join(folder, "cwnbuild.vpt"))
    a_cwn_to_check(folder)


def a_cwn_to_check(folder, changes=(("BTN", "05.20", "05.21"), ("WRTHING", "3", "4"))):
    """The CWN of cwnbuild.xml in `folder` as cwncheck.xlsx, with each (tab, a cell's text, its text instead)."""
    folder = os.path.abspath(folder)
    made = FX.create_cwn(os.path.join(folder, "cwnbuild.xml"), os.path.join(folder, "cwnbuild.vpt"), "", "SX",
                         "2026-12-14", folder, "cwncheck")["path"]
    wb = openpyxl.load_workbook(made)
    for tab, old, new in changes:
        cell = next(c for row in wb[tab].iter_rows() for c in row if c.value == old)
        cell.value = new
    wb.save(made)
    return made



def test_audit5_text_starting_with_equals_stays_text(tmp_path):
    """RW-2: a line learned from an earlier CWN that starts with '=' is written as text, never as a formula."""
    import zipfile
    line = '=HYPERLINK("http://example.invalid","x")'
    learned = FX.Learned(dest_lines={("BRGHTN", "HOVE", "WRTHING"): (line,)})
    tabs = FX.build(read_xml(plan_xml(tmp_path)), None, learned, MONDAY, FX.WEEKDAYS, crs={}, tabs=TABS)
    path = str(tmp_path / "out.xlsx")
    FX.write(tabs, FX.WEEKDAYS, ["=cover"], path)
    with zipfile.ZipFile(path) as z:
        assert not any(b"<f>" in z.read(n) for n in z.namelist() if n.startswith("xl/worksheets/"))
    wb = openpyxl.load_workbook(path)
    assert wb["Cover"]["A1"].value == "=cover"
    assert line in [c.value for row in wb["BTN"].iter_rows() for c in row]


def test_audit5_the_built_cwn_never_writes_over_a_file(tmp_path, monkeypatch):
    """RW-3: a file that took the output's name meanwhile is kept, and no half-written file is left."""
    import rstools.fsutil as F
    out = tmp_path / "out"
    out.mkdir()
    (out / "taken.xlsx").write_bytes(b"someone else's file")
    monkeypatch.setattr(F, "unique_stem", lambda folder, stem, tails=(".xlsx",), taken=(): "taken")
    with pytest.raises(FX.BuildError):
        FX.create_cwn(plan_xml(tmp_path), "", "", "SX", "2026-12-14", str(out), name="taken")
    assert (out / "taken.xlsx").read_bytes() == b"someone else's file"
    assert os.listdir(out) == ["taken.xlsx"]


def test_stage14_rows_are_bold_as_trent_prints_them_but_a_start_off_a_berth(tmp_path):
    """The owner, 17 Dec 2026 (bold rows): as TRENT's CWNs, every row is bold (through rows bold italic) but a start
    whose units come off a berth, with no inward working."""
    tabs = FX.build(read_xml(plan_xml(tmp_path)), None, FX.Learned(), MONDAY, FX.WEEKDAYS, crs={},
                    tabs=TABS + [("LVW", "Lovers Walk (LVW)", frozenset({"LOVRSWS"}))])
    path = str(tmp_path / "out.xlsx")
    FX.write(tabs, FX.WEEKDAYS, ["Test"], path)
    wb = openpyxl.load_workbook(path)
    rows = {ws.title: [(r[0].value, r[13].value, r[14].value, r[0].font.b, r[0].font.i)
                       for r in ws.iter_rows(min_row=3, max_col=15) if r[0].value] for ws in wb.worksheets[1:]}
    assert set(rows["LVW"]) == {("5A01BS", None, "S", False, False)}         # (off the berth: no inward)
    assert ("1A02BS", "5A01BS", "S", True, False) in rows["BTN"]             # (came in on 5A01BS)
    assert all(b for _id, _inw, loc, b, i in rows["HOV"] if loc in ("C", "P"))


def test_a_berth_with_a_note_per_day_code_shows_the_days_own_next_working(tmp_path):
    """'BI2 05+00SO' and 'BI2 06+00MSX': Monday to Thursday's berths show the MSX working, Friday's the SO one (the
    first note was used on every day)."""
    trains = [train("5A01BS", "1", [("BRGHTN", "05:00:00", "HOVE", "05:10:00", "1", "1")], WEEKDAYS)]
    two = "BI2 05+00SO (R)</text><text>BI2 06+00MSX (R)"
    diagrams = [diagram(1, "387/3", [("BRGHTN", "05:00:00", "HOVE", "05:10:00", "5A01BS", "1", [1])], two,
                        WEEKDAYS)]
    path = tmp_path / "notes.xml"
    path.write_text(xml(trains, diagrams, start="2026-12-13", end="2027-05-15"))
    tabs = {t.code: t for t in FX.build(read_xml(str(path)), None, FX.Learned(), MONDAY, FX.WEEKDAYS, crs={},
                                        tabs=TABS)}
    berths = sorted((b.content.dest, b.code(FX.WEEKDAYS)) for b in tabs["HOV"].blocks if b.content.berth)
    assert berths == [("Berth BI2 05+00SO (2)", "FO"), ("Berth BI2 06+00MSX (2)", "FSX")]


def _out_and_back(tmp_path, moves):
    """5C01BS runs Hove, Brighton P4, Lovers Walk and back through Brighton P5 to Hove; 2B50BS leaves Brighton
    between its two calls there. `moves`: unit diagrams, each a list of (origin, leaves, destination, arrives)."""
    trains = [train("2B50BS", "3", [("BRGHTN", "09:20:00", "WRTHING", "09:40:00", "1", "1")], WEEKDAYS),
              train("5C01BS", "4", [("HOVE", "09:00:00", "BRGHTN", "09:05:00", "1", "4"),
                                    ("BRGHTN", "09:10:00", "LOVRSWS", "09:15:00", "4", "1"),
                                    ("LOVRSWS", "09:20:00", "BRGHTN", "09:25:00", "1", "5"),
                                    ("BRGHTN", "09:30:00", "HOVE", "09:35:00", "5", "2")], WEEKDAYS)]
    diagrams = [diagram(n, "387/3", [(a, dep, b, arr, "5C01BS", "4", [n]) for a, dep, b, arr in legs], "Stabld",
                        WEEKDAYS) for n, legs in enumerate(moves, start=1)]
    path = tmp_path / "back.xml"
    path.write_text(xml(trains, diagrams, start="2026-12-13", end="2027-05-15"))
    tabs = FX.build(read_xml(str(path)), None, FX.Learned(), MONDAY, FX.WEEKDAYS, crs={}, tabs=TABS)
    return {t.code: [b.content for b in t.blocks if not b.content.berth] for t in tabs}


LEGS = [("HOVE", "09:00:00", "BRGHTN", "09:05:00"), ("BRGHTN", "09:10:00", "LOVRSWS", "09:15:00"),
        ("LOVRSWS", "09:20:00", "BRGHTN", "09:25:00"), ("BRGHTN", "09:30:00", "HOVE", "09:35:00")]


def test_cwn1_a_train_calling_twice_at_a_place_is_listed_for_both_visits(tmp_path):
    """(5.0.30, CWN-1) TRENT's CWN lists both visits; the second was left out. Each sits at its own time."""
    at = _out_and_back(tmp_path, [[("HOVE", "09:00:00", "HOVE", "09:35:00")]])["BTN"]
    assert [(c.id, c.time, c.plat, c.inwards) for c in at] == [
        ("5C01BS", "09+10", "4", "09+05"), ("2B50BS", "09.20", "1", ""), ("5C01BS", "09+30", "5", "09+25")]
    assert [[u.diag for u in c.units] for c in at if c.id == "5C01BS"] == [["1"], ["1"]]


def test_cwn1_a_unit_shown_leg_by_leg_is_on_each_visit_once(tmp_path):
    """Attune may give a train in a move for each leg: the unit is one unit at each visit, where the first
    visit showed it three times over as coupled units."""
    at = _out_and_back(tmp_path, [LEGS])["BTN"]
    assert [[u.diag for u in c.units] for c in at if c.id == "5C01BS"] == [["1"], ["1"]]


def test_cwn1_a_unit_joining_at_the_second_visit_is_not_shown_at_the_first(tmp_path):
    at = _out_and_back(tmp_path, [[("HOVE", "09:00:00", "HOVE", "09:35:00")], LEGS[3:], LEGS[:1]])["BTN"]
    first, second = [c for c in at if c.id == "5C01BS"]
    assert [u.diag for u in first.units] == ["1"] and first.loc == "S"          # (BI3 came off there)
    assert sorted(u.diag for u in second.units) == ["1", "2"] and second.loc == "S"


def test_cwn1_calls_one_after_another_at_one_tabs_places_are_one_visit(tmp_path):
    trains = [train("2D01BS", "1", [("BRGHTN", "06:00:00", "HOVE", "06:05:00", "1", "1"),
                                    ("HOVE", "06:06:00", "HOVEYD", "06:08:00", "1", "1"),
                                    ("HOVEYD", "06:09:00", "WRTHING", "06:20:00", "1", "1")], WEEKDAYS)]
    path = tmp_path / "pair.xml"
    unit = diagram(1, "387/3", [("BRGHTN", "06:00:00", "WRTHING", "06:20:00", "2D01BS", "1", [1])], "Stabld", WEEKDAYS)
    path.write_text(xml(trains, [unit], start="2026-12-13", end="2027-05-15"))
    tabs = [("HOV", "Hove (HOV)", frozenset({"HOVE", "HOVEYD"}))]
    (tab,) = FX.build(read_xml(str(path)), None, FX.Learned(), MONDAY, FX.WEEKDAYS, crs={}, tabs=tabs)
    assert [b.content.time for b in tab.blocks] == ["06.06"]


def _twice_over(tmp_path):
    """The out-and-back plan, and an earlier CWN of it that gives each of 5C01BS's visits to Brighton lines of its
    own (written with the first a few minutes off the XML's time)."""
    from cwn_compare.loader import load_any
    from cwn_compare.model import parse_workbook
    _out_and_back(tmp_path, [LEGS])

    def row(time, loc, frm, *lines):
        return FX.Block(FX.Content("5C01BS", loc, time, "4", "Hove", (FX.Unit("387/3", "1"),), frm=frm, lines=lines),
                        set(range(5)))
    earlier = str(tmp_path / "earlier.xlsx")
    FX.write([FX.Tab("BTN", "Brighton (BTN)", frozenset({"BRGHTN"}), [
        row("09/13", "P", "Hove (via Portslade)", "(via Lovers Walk)"),
        row("09/30", "P", "Hove (via Lovers Walk)", "(via Hove Yard)")])], FX.WEEKDAYS, ["SX Test"], earlier)
    xml_ = read_xml(str(tmp_path / "back.xml"))
    return xml_, parse_workbook(load_any(earlier)), earlier


def test_cwn1_each_visit_learns_its_own_route_lines(tmp_path):
    """(5.0.32) An earlier CWN's '(via ...)' lines were learned for a train's first visit to a place only, and its
    second visit's lines counted as the first's."""
    xml_, model, _path = _twice_over(tmp_path)
    crs = {"BTN": ["BRGHTN"]}
    learned = FX.learn(model, xml_, {"BTN": "Brighton (BTN)"}, crs)
    assert learned.dest_lines == {("BRGHTN", "LOVRSWS", "BRGHTN", "HOVE"): ("(via Lovers Walk)",),
                                  ("BRGHTN", "HOVE"): ("(via Hove Yard)",)}
    assert learned.from_via == {("HOVE", "BRGHTN"): "(via Portslade)",
                                ("HOVE", "BRGHTN", "LOVRSWS", "BRGHTN"): "(via Lovers Walk)"}
    (tab,) = FX.build(xml_, None, learned, MONDAY, FX.WEEKDAYS, crs=crs)
    at = [b.content for b in tab.blocks if b.content.id == "5C01BS"]
    assert [(c.time, c.lines) for c in at] == [("09+10", ("(via Lovers Walk)",)), ("09+30", ("(via Hove Yard)",))]


def test_cwn11_nothing_to_show_saves_nothing_and_says_why(tmp_path):
    """A CWN with only a cover was saved, and a week years outside the XML's dates made one with trains in it."""
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(FX.BuildError, match="has no SO trains in the week of 14/12/2026, so no CWN was made"):
        FX.create_cwn(plan_xml(tmp_path), days="SO", week="2026-12-14", out_dir=str(out))
    with pytest.raises(FX.BuildError, match="runs from 13/12/2026 to 15/05/2027"):
        FX.create_cwn(plan_xml(tmp_path), week="2030-01-07", out_dir=str(out))
    assert os.listdir(out) == []


@pytest.mark.parametrize("week", ["", "2026-12-14"])
def test_cwn12_an_xml_without_dates_is_told_plainly(tmp_path, monkeypatch, week):
    from rstools.berthing import xmlread
    real = xmlread.read_xml

    def undated(path, *a, **k):
        import dataclasses
        return dataclasses.replace(real(path, *a, **k), start="", end="")
    monkeypatch.setattr(xmlread, "read_xml", undated)
    with pytest.raises(FX.BuildError, match="does not give the dates it runs from and to"):
        FX.create_cwn(plan_xml(tmp_path), week=week, out_dir=str(tmp_path))


def test_a_location_code_excel_will_not_take_as_a_tab_name_is_made_safe(tmp_path):
    block = FX.Block(FX.Content("1A01", "S", "06.00", "2", "Victoria", (FX.Unit("377", "11", "BTN"),)), {0})
    path = tmp_path / "x.xlsx"
    FX.write([FX.Tab(code, code, frozenset({code}), [block]) for code in ("AB/C", "BTN", "Btn")], FX.WEEKDAYS, ["x"],
             str(path))
    names = openpyxl.load_workbook(path).sheetnames
    assert names[0] == "Cover" and names[2] == "BTN" and len({n.lower() for n in names}) == 4 and "/" not in names[1]


def test_phase7_two_trains_of_one_headcode_are_each_at_their_own_time(tmp_path):
    """(5.0.36) 5C01BS runs at 09:10 on Mondays to Thursdays and, another train, at 21:10 on Fridays: the evening one
    stood under the morning one, above the 10:00. TRENT lists every row by its time."""
    trains = [train("5C01BS", "1", [("BRGHTN", "09:10:00", "HOVE", "09:20:00", "1", "1")], MON_TO_THU),
              train("5C01BS", "2", [("BRGHTN", "21:10:00", "HOVE", "21:20:00", "1", "1")], FRI),
              train("2B50BS", "3", [("BRGHTN", "10:00:00", "HOVE", "10:10:00", "1", "1")], WEEKDAYS)]
    path = tmp_path / "two.xml"
    diagrams = [diagram(1, "387/3", [("BRGHTN", "10:00:00", "HOVE", "10:10:00", "2B50BS", "3", [])], "Stabld",
                        WEEKDAYS)]
    path.write_text(xml(trains, diagrams, start="2026-12-13", end="2027-05-15"))
    tab = FX.build(read_xml(str(path)), None, FX.Learned(), MONDAY, FX.WEEKDAYS, crs={}, tabs=TABS)[0]
    assert [(b.content.id, b.content.time, b.code(FX.WEEKDAYS)) for b in tab.blocks] == [
        ("5C01BS", "09+10", "FSX"), ("2B50BS", "10.00", ""), ("5C01BS", "21+10", "FO")]


AWKWARD = ("=SUM(A1)", " (via  Hove) ", "two\nlines", "a & b < \"c\"", "#N/A", "1V23", "0012", "bell\x07", "x" * 33000)


def _awkward_tabs(tmp_path):
    """Built tabs with text a file could change, and two tabs whose names Excel would not take as they are."""
    learned = FX.Learned(dest_lines={("BRGHTN", "HOVE", "WRTHING"): AWKWARD})
    return FX.build(read_xml(plan_xml(tmp_path)), None, learned, MONDAY, FX.WEEKDAYS, crs={}, tabs=[
        ("BTN", "Brighton = (BTN)", frozenset({"BRGHTN"})), ("HO/V", "Hove (HOV)", frozenset({"HOVE"})),
        ("ho/v", "Lovers Walk", frozenset({"LOVRSWS"}))])


def test_phase8_a_week_read_from_memory_is_the_week_its_file_holds(tmp_path):
    """CWNs by period reads each week it builds from memory; the file `write` makes of the same tabs must read alike."""
    from cwn_compare.loader import load_any
    from cwn_compare.model import parse_workbook
    tabs = _awkward_tabs(tmp_path)
    path = str(tmp_path / "week.xlsx")
    FX.write(tabs, FX.WEEKDAYS, [""], path)
    wb = load_any(path, read_only=True)
    try:
        filed = parse_workbook(wb)
    finally:
        wb.close()
    kept = FX.read_built(tabs, FX.WEEKDAYS)
    assert kept == filed and repr(kept) == repr(filed)
    assert len(kept.sheets) == 3 and all(sm.blocks for sm in kept.sheets.values()) and not kept.warnings
    values = [v for r in kept.sheets["BTN"].blocks[0].rows for v in r["v"]]
    assert {"=SUM(A1)", "two lines", "bell"} <= set(values)


def test_phase8_formats_worked_out_once_are_the_formats_worked_out_for_every_cell(tmp_path, monkeypatch):
    import zipfile

    from rstools import xlsave
    tabs = _awkward_tabs(tmp_path)

    def parts(name):
        path = str(tmp_path / name)
        FX.write(tabs, FX.WEEKDAYS, ["Cover"], path)
        with zipfile.ZipFile(path) as z:
            return {n: z.read(n) for n in z.namelist() if n != "docProps/core.xml"}
    once = parts("once.xlsx")
    put = xlsave.Looks.put

    def every(self, *args, **kw):
        self.known = {}
        put(self, *args, **kw)
    monkeypatch.setattr(xlsave.Looks, "put", every)
    monkeypatch.setenv("TPT_OLD_ROWS", "1")             # (openpyxl's own writing, where every cell is given its look)
    assert parts("every.xlsx") == once


# --------------------------------------------------------------------------- #
# 5.0.54 (A12): positions on a berth's road, joined portions in FROM, activity notes
# --------------------------------------------------------------------------- #
def _stop(loc, act="", text=""):
    """What a unit does at a place between two of its moves (or before the first), as Attune gives it."""
    return (f'<diagStatic legno="50" loc="{loc}" time="00:00:00"><activity id="{act}"><text>{text}</text></activity>'
            '</diagStatic>')


def _with_stop(diagram_xml, stop, before_move):
    """`stop` put in before a diagram's move number `before_move` (1 the first)."""
    mark = f'<diagMovement legno="{before_move}">'
    assert mark in diagram_xml
    return diagram_xml.replace(mark, stop + mark)


def _tabs(tmp_path, trains, diagrams, tabs, learned=None, acts=None):
    path = tmp_path / "a12.xml"
    path.write_text(xml(trains, diagrams, start="2026-12-13", end="2027-05-15"))
    made = FX.build(read_xml(str(path)), acts, learned or FX.Learned(), MONDAY, FX.WEEKDAYS, crs={}, tabs=tabs)
    return {t.code: t.blocks for t in made}


def _berths_at_hove(tmp_path, notes):
    """5A01BS brings a unit for each of `notes` into Hove, front first, to berth with that next working."""
    order = list(range(1, len(notes) + 1))
    leg = ("BRGHTN", "05:00:00", "HOVE", "05:10:00", "5A01BS", "1", order)
    at = _tabs(tmp_path, [train("5A01BS", "1", [("BRGHTN", "05:00:00", "HOVE", "05:10:00", "1", "1")], WEEKDAYS)],
               [diagram(n, "387/3", [leg], note, WEEKDAYS) for n, note in enumerate(notes, 1)], TABS)
    (block,) = [b for b in at["HOV"] if b.content.berth]
    return [row[4] for row in FX.rows_of(block, FX.WEEKDAYS)]


@pytest.mark.parametrize("notes, shown", [
    (["BI7 06.00 (F)", "BI8 06.00 (R)"], ["Berth BI7 06.00 (1)", "Berth BI8 06.00 (2)"]),
    (["BI7 06+00 (F)", "BI9 06+00 (M)", "BI8 06+00 (R)"],
     ["Berth BI7 06+00 (1)", "Berth BI9 06+00 (2)", "Berth BI8 06+00 (3)"]),
    (["BI7 06:00", "Stabld"], ["Berth BI7 06.00", ""]),            # (on its own; TRENT's point, not Attune's colon)
])
def test_a12_a_berth_says_the_units_place_on_the_road(tmp_path, notes, shown):
    assert _berths_at_hove(tmp_path, notes) == shown


def _joining(tmp_path, **kw):
    """1A02BS runs Hove, Brighton, Worthing, Victoria with BI1; BI2 comes to Brighton on 2B01BS from Lovers Walk and is
    attached to it there."""
    trains = [train("1A02BS", "1", [("HOVE", "06:00:00", "BRGHTN", "06:10:00", "1", "2"),
                                    ("BRGHTN", "06:15:00", "WRTHING", "06:30:00", "2", "1"),
                                    ("WRTHING", "06:31:00", "VIC", "07:30:00", "1", "9")], WEEKDAYS),
              train("2B01BS", "2", [("LOVRSWS", "05:50:00", "BRGHTN", "06:00:00", "1", "2")], WEEKDAYS),
              train("1A03BS", "3", [("VIC", "08:00:00", "BRGHTN", "09:00:00", "9", "1")], WEEKDAYS)]
    back = ("VIC", "08:00:00", "BRGHTN", "09:00:00", "1A03BS", "3", [1, 2])
    one = diagram(1, "387/3", [("HOVE", "06:00:00", "VIC", "07:30:00", "1A02BS", "1", [1, 2]), back], "Stabld",
                  WEEKDAYS)
    two = diagram(2, "377/4", [("LOVRSWS", "05:50:00", "BRGHTN", "06:00:00", "2B01BS", "2", [2]),
                               ("BRGHTN", "06:15:00", "VIC", "07:30:00", "1A02BS", "1", [1, 2]), back], "Stabld",
                  WEEKDAYS)
    two = _with_stop(two, _stop("BRGHTN", "ATTTT"), 2)
    tabs = [*TABS, ("WRH", "Worthing (WRH)", frozenset({"WRTHING"})), ("VIC", "London Victoria", frozenset({"VIC"}))]
    return _tabs(tmp_path, trains, [one, two], tabs, **kw)


def _from(block):
    return [(row[9], row[10], row[12], row[13]) for row in FX.rows_of(block, FX.WEEKDAYS)]


def test_a12_a_joined_portion_shows_where_it_started(tmp_path):
    at = _joining(tmp_path)
    assert _from(at["WRH"][0]) == [("06.00", "HOVE", "06.30", "1A02BS"), ("", "[LOVRSWS]", "", "")]
    assert _from(at["VIC"][0]) == [("06.00", "HOVE", "07.30", "1A02BS"), ("", "[LOVRSWS]", "", "")]


def test_a12_a_further_unit_that_came_another_way_has_its_own_inward_working(tmp_path):
    (block,) = [b for b in _joining(tmp_path)["BTN"] if b.content.id == "1A02BS"]
    assert _from(block) == [("06.00", "HOVE", "06.10", "1A02BS"), ("05.50", "LOVRSWS", "06.00", "2B01BS")]


def test_a12_a_starting_trains_route_in_is_learned(tmp_path):
    """'(via ...)' in FROM for a train that starts: only an earlier CWN's, its nested brackets kept."""
    learned = FX.Learned(from_via={("HOVE", "BRGHTN", "WRTHING", "VIC"): "(via WCR/BAL(R))"})
    assert _from(_joining(tmp_path, learned=learned)["VIC"][0])[0][1] == "HOVE (via WCR/BAL(R))"
    assert FX.VIA.findall("Hove (via WCR/BAL(R)) [Reigate]") == ["(via WCR/BAL(R))"]


def test_a12_what_a_unit_needs_is_noted_at_its_start_and_berth(tmp_path):
    """CET, wash and fuel wherever Attune's plan has them; attaching at a berth or a depot, not under a train at a
    station; a typed note in capitals; 'Stabld' and the next working are not notes."""
    trains = [train("5A01BS", "1", [("BRGHTN", "05:00:00", "HOVE", "05:10:00", "1", "1")], WEEKDAYS),
              train("1A02BS", "2", [("HOVE", "06:00:00", "BRGHTN", "06:10:00", "1", "2")], WEEKDAYS),
              train("5A03BS", "3", [("BRGHTN", "07:00:00", "LOVRSWS", "07:10:00", "2", "1")], WEEKDAYS),
              train("5A04BS", "4", [("LOVRSWS", "08:00:00", "BRGHTN", "08:10:00", "1", "1")], WEEKDAYS)]
    unit = diagram(1, "387/3", [("BRGHTN", "05:00:00", "HOVE", "05:10:00", "5A01BS", "1", []),
                                ("HOVE", "06:00:00", "BRGHTN", "06:10:00", "1A02BS", "2", []),
                                ("BRGHTN", "07:00:00", "LOVRSWS", "07:10:00", "5A03BS", "3", []),
                                ("LOVRSWS", "08:00:00", "BRGHTN", "08:10:00", "5A04BS", "4", [])],
                   "BI7 06+00", WEEKDAYS, act="WASH")
    unit = _with_stop(unit, _stop("HOVE", "CET") + _stop("HOVE", "ATTACH", "Keep doors shut"), 2)
    unit = _with_stop(unit, _stop("LOVRSWS", "ATTACH") + _stop("LOVRSWS", "FUEL"), 4)
    at = _tabs(tmp_path, trains, [unit], [*TABS, ("LVW", "Lovers Walk (LVW)", frozenset({"LOVRSWS"}))])
    assert at["HOV"][0].content.lines == ("KEEP DOORS SHUT", "CET REQUIRED")
    assert at["LVW"][0].content.lines == ("ATTACH REQUIRED", "FUEL REQUIRED")
    assert [b.content.lines for b in at["BTN"] if b.content.berth] == [("WASH REQUIRED",)]


def test_a12_the_time_from_never_has_plus_one(tmp_path):
    """TRENT gives '+1' to a time past midnight in TIME and INWARDS, not to the inward working's time from."""
    trains = [train("1A01BS", "1", [("VIC", "24:10:00", "BRGHTN", "25:10:00", "1", "1")], WEEKDAYS)]
    unit = diagram(1, "387/3", [("VIC", "24:10:00", "BRGHTN", "25:10:00", "1A01BS", "1", [])], "BI7 06.00", WEEKDAYS)
    c = _tabs(tmp_path, trains, [unit], TABS)["BTN"][0].content
    assert (c.dep, c.inwards) == ("00.10", "01.10+1")


def test_a12_a_place_with_a_tab_of_its_own_keeps_its_own_code(tmp_path):
    """Bognor's sidings beside its platforms: units berth on the sidings' own tab, and PM gives that one's code."""
    from cwn_compare.model import CWNModel, SheetModel
    x = read_xml(plan_xml(tmp_path))
    x.locations.setdefault("HOVEY36", "Hove Yard Sidings 3-6")
    model = CWNModel({key: SheetModel(key, key, 1, {}, 15, []) for key in ("HOV", "HOVEY36")}, [])
    learned = FX.learn(model, x, {}, {"HOV": ["HOVE", "HOVEY36"]})
    assert learned.codes == {"HOVE": "HOV", "HOVEY36": "HOVEY36"}
    assert learned.tabs == [("HOV", "HOV", frozenset({"HOVE"})), ("HOVEY36", "HOVEY36", frozenset({"HOVEY36"}))]
