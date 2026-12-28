"""Combining CWNs by timetable period (cwn_compare/periods.py), on made-up CWNs written by the XML builder's
writer: a base period and a later one that retimes a train on Fridays, drops one, adds one and lists a train's
note lines in another order (no change)."""
import os

import pytest
from openpyxl import load_workbook

from cwn_compare import fromxml as X
from cwn_compare import periods as P
from cwn_compare.model import parse_workbook
import vpt_fixture

BASE = frozenset(range(5))


def _block(hc, time, dest, days=BASE, diag="11", lines=(), frm="", dep=""):
    c = X.Content(hc, "S", time, "2", dest, (X.Unit("377", diag, "BTN"),), dep=dep, frm=frm, lines=tuple(lines))
    return X.Block(c, set(days))


def write_period(path, name, dates, blocks):
    tab = X.Tab("BTN", "Brighton (BTN)", frozenset({"BRGHTN"}), list(blocks))
    X.write([tab], BASE, ["Operator", "Carriage Working Notice", name, dates], str(path))
    return str(path)


@pytest.fixture
def pair(tmp_path):
    may = write_period(tmp_path / "may.xlsx", "SX May 27", "17/05/27 To 10/12/27", [
        _block("1A01", "06.00", "Victoria", lines=("(via Redhill)", "(Reverses at Three Bridges)")),
        _block("1A03", "07.00", "Victoria"),
        _block("1A05", "08.00", "Victoria"),
    ])
    sep = write_period(tmp_path / "sep.xlsx", "SX September 27", "20/09/27 To 10/12/27", [
        _block("1A01", "06.00", "Victoria", lines=("(Reverses at Three Bridges)", "(via Redhill)")),
        _block("1A03", "07.00", "Victoria", days={0, 1, 2, 3}),
        _block("1A03", "07.05", "Victoria", days={4}),
        _block("1A07", "07.30", "Gatwick Airport"),
    ])
    return may, sep, tmp_path


def test_the_period_is_read_from_the_cover(pair):
    may, _sep, _ = pair
    p = P.read_period(may)
    assert (p.name, p.dates) == ("SX May 27", "17/05/27 To 10/12/27")
    assert p.cover == set(BASE)


def test_changes_are_found_day_by_day(pair):
    may, sep, _ = pair
    a, b = P.read_period(may), P.read_period(sep)
    diffs = P.compare_tab(a.model.sheets["BTN"], b.model.sheets["BTN"], a.cover, b.cover, 0)
    got = sorted((d.kind, (d.base or d.other).base_id.upper(), tuple(sorted(d.days))) for d in diffs)
    assert got == [("added", "1A07", (0, 1, 2, 3, 4)), ("changed", "1A03", (4,)),
                   ("gone", "1A05", (0, 1, 2, 3, 4))]          # 1A01's lines in another order: no change
    changed = next(d for d in diffs if d.kind == "changed")
    assert changed.short == "Retimed" and "07.05 (was 07.00)" in changed.words


def test_a_headcode_twice_on_a_tab_is_paired_with_its_closest(tmp_path):
    a = write_period(tmp_path / "a.xlsx", "A", "01/01/27 To 02/02/27",
                     [_block("5A01", "06.00", "Lovers Walk"), _block("5A01", "22.00", "Lovers Walk")])
    b = write_period(tmp_path / "b.xlsx", "B", "01/01/27 To 02/02/27",
                     [_block("5A01", "06.00", "Lovers Walk"), _block("5A01", "22.10", "Lovers Walk")])
    pa, pb = P.read_period(a), P.read_period(b)
    diffs = P.compare_tab(pa.model.sheets["BTN"], pb.model.sheets["BTN"], pa.cover, pb.cover, 0)
    assert [(d.kind, d.short) for d in diffs] == [("changed", "Retimed")]


def test_diagram_numbers_can_be_left_out(tmp_path):
    a = write_period(tmp_path / "a.xlsx", "A", "01/01/27 To 02/02/27", [_block("1A01", "06.00", "Victoria")])
    b = write_period(tmp_path / "b.xlsx", "B", "01/01/27 To 02/02/27",
                     [_block("1A01", "06.00", "Victoria", diag="12")])
    pa, pb = P.read_period(a), P.read_period(b)
    sa, sb = pa.model.sheets["BTN"], pb.model.sheets["BTN"]
    assert len(P.compare_tab(sa, sb, pa.cover, pb.cover, 0, count_diagrams=True)) == 1
    assert P.compare_tab(sa, sb, pa.cover, pb.cover, 0, count_diagrams=False) == []


def _rows(path, sheet):
    ws = load_workbook(path)[sheet]
    return [[c.value for c in r] for r in ws.iter_rows(min_row=3)], ws


def test_merged_layout(pair):
    may, sep, out = pair
    r = P.combine(may, [sep], out_dir=str(out), name="merged")
    assert "1 train change, 1 added train, 1 train not running" in r["summary"]
    rows, ws = _rows(r["path"], "BTN")
    ids = [(row[0], row[1], row[2]) for row in rows if row[0]]
    assert ids == [("1A01", None, "06.00"), ("1A03", None, "07.00"), ("1A03", "FO", "07.05"),
                   ("1A07", None, "07.30"), ("1A05", None, "08.00")]       # blank: every day of the CWN
    notes = {row[0]: row[15] for row in rows if row[0] and len(row) > 15}
    assert notes["1A03"].startswith("SX September 27 (FO): Time 07.05 (was 07.00)")
    assert notes["1A05"] == "SX September 27 (every day): Does not run"
    assert notes["1A07"] == "SX September 27 (every day): Added"
    assert notes["1A01"] is None
    colour = "00B0F0"
    time_cells = [ws.cell(r, 3) for r in range(3, ws.max_row + 1) if ws.cell(r, 1).value == "1A03"]
    assert all(c.fill.fgColor.rgb.endswith(colour) for c in time_cells)      # the changed cell, in both versions
    assert not ws.cell(next(r for r in range(3, ws.max_row + 1) if ws.cell(r, 1).value == "1A03"),
                       1).fill.fgColor.rgb.endswith(colour)
    assert len(parse_workbook(load_workbook(r["path"])).sheets["BTN"].blocks) == 5
    wb = load_workbook(r["path"])
    assert wb.sheetnames[0] == "Cover" and wb["Cover"]["A3"].value == "SX May 27"


def test_separate_layout_changes_only_whole_rows_short_notes(pair):
    may, sep, out = pair
    r = P.combine(may, [sep], layout="separate", only_changes=True, whole_row=True, detailed=False,
                  names=["", "Sep"], out_dir=str(out), name="separate")
    wb = load_workbook(r["path"])
    assert wb.sheetnames == ["Cover", "BTN", "BTN Sep"]
    rows, ws = _rows(r["path"], "BTN Sep")
    assert ws["A1"].value == "Brighton (BTN) – Sep (changes only)"
    assert [(row[0], row[15]) for row in rows if row[0]] == [("1A03", "FO: Retimed"), ("1A07", "Every day: Added")]
    assert all(c.fill.fgColor.rgb.endswith("00B0F0") for c in ws[3][:15])
    base_rows, _ = _rows(r["path"], "BTN")
    assert {row[0]: row[15] for row in base_rows if row[0]}["1A03"] == "Sep (FO): Retimed"


def test_no_highlight_and_the_same_inputs_give_the_same_file(pair):
    may, sep, out = pair
    one = P.combine(may, [sep], highlight=False, out_dir=str(out), name="one")["path"]
    two = P.combine(may, [sep], highlight=False, out_dir=str(out), name="two")["path"]
    ws = load_workbook(one)["BTN"]
    assert not any(c.fill.fill_type == "solid" and c.fill.fgColor.rgb.endswith("00B0F0")
                   for row in ws.iter_rows() for c in row)
    a, b = (load_workbook(p) for p in (one, two))
    assert [[c.value for c in r] for r in a["BTN"].iter_rows()] == [[c.value for c in r] for r in b["BTN"].iter_rows()]


def test_reorder_first_runs_on_copies(pair):
    may, sep, out = pair
    before = sorted(os.listdir(out))
    r = P.combine(may, [sep], reorder=True, out_dir=str(out), name="ordered")
    assert sorted(os.listdir(out)) == sorted(before + [os.path.basename(r["path"])])


def test_bad_choices(pair):
    may, sep, out = pair
    with pytest.raises(P.PeriodsError, match="at least one"):
        P.combine(may, [], out_dir=str(out))
    with pytest.raises(P.PeriodsError, match="merged or separate"):
        P.combine(may, [sep], layout="side", out_dir=str(out))
    with pytest.raises(P.PeriodsError, match="could not be found"):
        P.combine(may, [str(out / "none.xlsx")], out_dir=str(out))


def make_smoke(folder):
    """The two period CWNs the exe's smoke run combines."""
    import pathlib
    out = pathlib.Path(folder)
    out.mkdir(exist_ok=True)
    write_period(out / "periods-may.xlsx", "SX May 27", "17/05/27 To 10/12/27",
                 [_block("1A01", "06.00", "Victoria"), _block("1A03", "07.00", "Victoria")])
    write_period(out / "periods-sep.xlsx", "SX September 27", "20/09/27 To 10/12/27",
                 [_block("1A01", "06.00", "Victoria"), _block("1A03", "07.05", "Victoria", days={4}),
                  _block("1A03", "07.00", "Victoria", days={0, 1, 2, 3})])


def test_the_smoke_files(tmp_path):
    make_smoke(tmp_path)
    r = P.combine(str(tmp_path / "periods-may.xlsx"), [str(tmp_path / "periods-sep.xlsx")], out_dir=str(tmp_path),
                  name="periods")
    assert "1 train change" in r["summary"]


# --------------------------------------------------------------------------- #
# Every part of a train, from each period's VPT
# --------------------------------------------------------------------------- #
def _vpt(path, line="FL", dep=21600):
    """1A01 Brighton 06:00 – Victoria, its line out of Brighton `line` (which a CWN does not show)."""
    head = vpt_fixture.row(vpt_fixture.TRAIN, {0: "01", 1: "1A01    ", 2: "20270517", 3: "L", 6: "7", 12: "20271210",
                                               13: "62"})
    leg = vpt_fixture.row(vpt_fixture.LEG, {0: "04", 1: "7", 2: "1", 3: "BRGHTN", 4: "VICTRIC", 9: str(dep + 3600),
                                            11: str(dep), 21: line, 26: "S"})
    return vpt_fixture.write(path, "20270517", "20271210", [head, leg])


def test_a_change_the_cwn_does_not_show_is_marked_on_the_headcode(pair):
    may, sep, out = pair
    vpts = [_vpt(out / "may.vpt", "FL"), _vpt(out / "sep.vpt", "SL")]
    r = P.combine(may, [sep], vpts=vpts, all_changes=True, out_dir=str(out), name="all")
    assert "1 train changed only where the CWN does not show" in r["summary"]
    rows, ws = _rows(r["path"], "BTN")
    row = next(n for n, values in enumerate(rows, start=3) if values[0] == "1A01")
    assert ws.cell(row, 1).fill.fgColor.rgb.endswith("00B0F0")
    assert not ws.cell(row, 3).fill.fgColor.rgb.endswith("00B0F0")
    assert ws.cell(row, 16).value == "SX September 27 (every day): Changed where the CWN does not show: Other details"
    with pytest.raises(P.PeriodsError, match="a VPT for each period"):
        P.combine(may, [sep], vpts=vpts[:1], all_changes=True, out_dir=str(out))


def test_full_changes_says_what_changed():
    from rstools.trainchange import Run, Stop
    a = Run("1A01", (Stop("BRGHTN", None, 100), Stop("VICTRIC", 200, None)))
    b = Run("1A01", (Stop("BRGHTN", None, 160), Stop("VICTRIC", 260, None)))
    got = P.full_changes({0: [(a, ())], 1: [(a, ())]}, {0: [(b, ())], 1: [(a, ("x",))]}, {0, 1})
    assert sorted((sorted(d), s) for d, _f, s in got["1A01"]) == [([0], "Retimed"), ([1], "Other details")]


# --------------------------------------------------------------------------- #
# The XML's date-split parts laid onto the CWN of the first week
# --------------------------------------------------------------------------- #
def _dated_plan(path):
    """1A02 Brighton – Worthing (diagram 1) at 05:20 until 27 February, then at 05:30 (diagram 2)."""
    from test_berthing import diagram, train, xml
    days = "NNYYYYYNN"
    early = train("1A02BS", "2", [("BRGHTN", "05:20:00", "WRTHING", "05:40:00", "2", "3")], days)
    late = train("1A02BS", "3", [("BRGHTN", "05:30:00", "WRTHING", "05:50:00", "2", "3")], days)
    early = early.replace('<train ', '<train validFrom="2026-12-13" validUntil="2027-02-27" ')
    late = late.replace('<train ', '<train validFrom="2027-02-28" validUntil="2027-05-15" ')
    d1 = diagram(1, "387/3", [("BRGHTN", "05:20:00", "WRTHING", "05:40:00", "1A02BS", "2", [])], "Stabld", days)
    d2 = diagram(2, "387/3", [("BRGHTN", "05:30:00", "WRTHING", "05:50:00", "1A02BS", "3", [])], "Stabld", days)
    d1 = d1.replace('<unitDiagram ', '<unitDiagram startdate="2026-12-13" enddate="2027-02-27" ')
    d2 = d2.replace('<unitDiagram ', '<unitDiagram startdate="2027-02-28" enddate="2027-05-15" ')
    path.write_text(xml([early, late], [d1, d2]))
    return str(path)


def test_the_xml_parts_are_laid_onto_the_first_weeks_cwn(tmp_path):
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    plan = _dated_plan(tmp_path / "plan.xml")
    cwn = X.create_cwn(plan, "", "", "SX", "2026-12-14", str(tmp_path), name="first", title="SX Test")["path"]
    r = P.combine(cwn, [], xml_path=plan, all_changes=True, out_dir=str(tmp_path), name="parts")
    assert "28/02/27 to 15/05/27: 1 train change" in r["summary"]
    assert "does not show" not in r["summary"]          # the retiming shows on the sheet
    rows, ws = _rows(r["path"], "BTN")
    got = [(row[0], row[1], row[2]) for row in rows if row[0]]
    assert got == [("1A02BS", None, "05.20"), ("1A02BS", None, "05.30")]
    assert rows[0][15] == "28/02/27 to 15/05/27 (every day): Time 05.30 (was 05.20); Diagram 2 (was 1)"
    with pytest.raises(P.PeriodsError, match="not both"):
        P.combine(cwn, [cwn], xml_path=plan, out_dir=str(tmp_path))


def test_cwn1_a_change_at_a_second_visit_is_laid_on_that_visits_row(tmp_path):
    """(5.0.30, CWN-1) A train that calls twice at a place has two rows there: a change to the second visit goes on
    the second row only, and neither is said to change where the CWN does not show."""
    from test_berthing import diagram, train, xml
    days = "NNYYYYYNN"

    def version(key, plat, frm, to):
        t = train("5C01BS", key, [("BRGHTN", "09:10:00", "LOVRSWS", "09:15:00", "4", "1"),
                                  ("LOVRSWS", "09:20:00", "BRGHTN", "09:25:00", "1", plat),
                                  ("BRGHTN", "09:30:00", "HOVE", "09:35:00", plat, "2")], days)
        d = diagram(int(key), "387/3", [("BRGHTN", "09:10:00", "HOVE", "09:35:00", "5C01BS", key, [])], "Stabld",
                    days)
        return (t.replace('<train ', f'<train validFrom="{frm}" validUntil="{to}" '),
                d.replace('<unitDiagram ', f'<unitDiagram startdate="{frm}" enddate="{to}" '))
    (t1, d1), (t2, d2) = version("1", "5", "2026-12-13", "2027-02-27"), version("2", "6", "2027-02-28", "2027-05-15")
    plan = tmp_path / "plan.xml"
    plan.write_text(xml([t1, t2], [d1, d2]))
    cwn = X.create_cwn(str(plan), "", "", "SX", "2026-12-14", str(tmp_path), name="first", title="SX Test")["path"]
    r = P.combine(cwn, [], xml_path=str(plan), all_changes=True, count_diagrams=False, layout="merged",
                  out_dir=str(tmp_path), name="parts")
    rows, _ws = _rows(r["path"], "BTN")
    got = [(row[2], row[3], row[15]) for row in rows if row[0]]
    assert got == [("09+10", "4", None), ("09+30", "5", "28/02/27 to 15/05/27 (every day): Platform 6 (was 5)"),
                   ("09+30", "6", "28/02/27 to 15/05/27 (every day): Platform 6 (was 5)")]
    assert "does not show" not in r["summary"]


def test_platform_workings_are_combined_day_tab_by_day_tab(tmp_path):
    import sys
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import workings_fixture as W

    def edit(tab, rows):
        if tab != "MO":
            return None
        for row in rows:
            if row.get("id") == "1L04":
                row["time"] = "05.52"
    a, b = str(tmp_path / "a.xlsx"), str(tmp_path / "b.xlsx")
    W.make(a, "london bridge")
    W.make(b, "london bridge", edit)
    r = P.combine(a, [b], names=["Before", "After"], out_dir=str(tmp_path), name="workings")
    assert "After: 1 train change" in r["summary"]
    wb = load_workbook(r["path"])
    ws = wb["MO "] if "MO " in wb.sheetnames else wb["MO"]
    notes = [row[-1].value for row in ws.iter_rows() if row[-1].value and "was 05.50" in str(row[-1].value)]
    assert notes == ["After (MO): Time 05.52 (was 05.50)"] * 2       # on Before's row and on After's under it



FORMULA = '=HYPERLINK("http://example.invalid","x")'


def _text_input(path):
    """A CWN whose note line holds FORMULA stored as text, as TRENT's can (its own writer's fix kept apart)."""
    wb = load_workbook(path)
    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for c in row:
                if c.value == FORMULA:
                    c.data_type = "s"
    wb.save(path)
    return path


def test_audit5_text_starting_with_equals_stays_text(tmp_path):
    """RW-1: a CWN line starting with '=' is copied into the combined CWN as text, never as a formula."""
    import zipfile
    may = _text_input(write_period(tmp_path / "may.xlsx", "SX May 27", "17/05/27 To 10/12/27",
                                   [_block("1A01", "06.00", "Victoria", lines=(FORMULA,))]))
    sep = _text_input(write_period(tmp_path / "sep.xlsx", "SX Sep 27", "20/09/27 To 10/12/27",
                                   [_block("1A01", "06.05", "Victoria", lines=(FORMULA,))]))
    path = P.combine(may, [sep], out_dir=str(tmp_path), name="merged")["path"]
    with zipfile.ZipFile(path) as z:
        assert not any(b"<f>" in z.read(n) for n in z.namelist() if n.startswith("xl/worksheets/"))
    rows, _ = _rows(path, "BTN")
    assert any(FORMULA in r for r in rows)


def test_audit5_the_combined_cwn_never_writes_over_a_file(pair, monkeypatch):
    """RW-3: a file that took the output's name meanwhile is kept, and no half-written file is left."""
    import rstools.fsutil as F
    may, sep, out = pair
    (out / "taken.xlsx").write_bytes(b"someone else's file")
    monkeypatch.setattr(F, "unique_stem", lambda folder, stem, tails=(".xlsx",), taken=(): "taken")
    before = sorted(os.listdir(out))
    with pytest.raises(P.PeriodsError):
        P.combine(may, [sep], out_dir=str(out), name="taken")
    assert (out / "taken.xlsx").read_bytes() == b"someone else's file"
    assert sorted(os.listdir(out)) == before


# --------------------------------------------------------------------------- #
# Phase 3 of the plan after 5.0.29 (CWN-2 to CWN-6)
# --------------------------------------------------------------------------- #
def _versions(path, versions):
    """1A02BS Brighton – Worthing in a version for each of `versions`: (from, until, its time out of Brighton)."""
    from test_berthing import diagram, train, xml
    days = "NNYYYYYNN"
    trains, diagrams = [], []
    for n, (frm, to, dep) in enumerate(versions, start=1):
        leg = [("BRGHTN", f"{dep}:00", "WRTHING", "06:50:00", "2", "3")]
        trains.append(train("1A02BS", str(n), leg, days).replace(
            '<train ', f'<train validFrom="{frm}" validUntil="{to}" '))
        diagrams.append(diagram(n, "387/3", [("BRGHTN", f"{dep}:00", "WRTHING", "06:50:00", "1A02BS", str(n), [])],
                                "Stabld", days).replace(
            '<unitDiagram ', f'<unitDiagram startdate="{frm}" enddate="{to}" '))
    path.write_text(xml(trains, diagrams))
    return str(path)


THREE = [("2026-12-13", "2027-02-06", "05:20"), ("2027-02-07", "2027-03-27", "05:30"),
         ("2027-03-28", "2027-05-15", "05:40")]


def _laid(path, sheet="BTN"):
    rows, _ws = _rows(path, sheet)
    return [(r[2], r[15]) for r in rows if r[0]]


@pytest.mark.parametrize("name, dates, time, diag", [
    ("the week the app made it for", None, "", ""),                      # (its cover has the whole timetable's dates)
    ("four-figure years", "08/02/2027 To 26/03/2027", "05.30", "2"),
    ("TO in capitals", "08/02/27 TO 26/03/27", "05.30", "2"),
    ("no dates, its trains tell", "no dates here", "05.30", "2"),
    ("the whole timetable's dates, its trains tell", "13/12/26 To 15/05/27", "05.30", "2")])
@pytest.mark.parametrize("layout", P.LAYOUTS)
def test_cwn2_the_part_the_first_cwn_is_for_is_worked_out(tmp_path, name, dates, time, diag, layout):
    """It was taken as the first part, so its 05.30 row was noted 'Time 05.30 (was 05.20)'."""
    plan = _versions(tmp_path / "plan.xml", THREE)
    if dates is None:
        cwn = X.create_cwn(plan, "", "", "SX", "2027-02-08", str(tmp_path), name="own", title="SX Test")["path"]
    else:
        cwn = write_period(tmp_path / "SX second.xlsx", "SX Feb 27", dates,
                           [_block("1A02BS", time, "Worthing", diag=diag)])
    r = P.combine(cwn, [], xml_path=plan, layout=layout, out_dir=str(tmp_path), name="parts")
    note = "28/03/27 to 15/05/27 (every day): Time 05.40 (was 05.30); Diagram 3 (was 2)"
    assert r["summary"].endswith("28/03/27 to 15/05/27: 1 train change.") and "07/02/27" not in r["summary"]
    assert _laid(r["path"]) == [("05.30", note)] + ([("05.40", note)] if layout == "merged" else [])


def test_cwn2_a_part_that_cannot_be_told_is_said_and_nothing_is_noted(tmp_path, capsys):
    from cwn_compare import stock_jobs
    from cwn_compare.options import Options
    from rstools.berthing.engine import needs_eye
    from rstools.cancel import StopQueue
    from rstools.commands.cwn import cwn_periods_cli
    plan = _versions(tmp_path / "plan.xml", THREE)
    cwn = write_period(tmp_path / "x.xlsx", "SX Test", "no dates here", [_block("1A02BS", "09.00", "Worthing")])
    before = sorted(os.listdir(tmp_path))
    r = P.combine(cwn, [], xml_path=plan, out_dir=str(tmp_path))
    assert (r["path"], r["summary"]) == ("", "Nothing was combined.") and sorted(os.listdir(tmp_path)) == before
    assert r["look"] == ["It cannot be told which part of the Attune XML the first period's CWN is for (13/12/26 to "
                         "06/02/27 or 07/02/27 to 27/03/27 or 28/03/27 to 15/05/27) from its cover or its trains, so "
                         "nothing was combined. Put the dates of its part on its cover, on the row under its name, "
                         "and combine them again."]
    cwn_periods_cli([cwn, "--xml", plan, "--out", str(tmp_path)])           # (amber, not an error: no exit code)
    assert "Warning: It cannot be told which part" in capsys.readouterr().out
    q = StopQueue()
    o = Options(mode="cwn_periods", output_dir=str(tmp_path))
    stock_jobs.berthing("cwn_periods", [cwn, "", plan, ""], o, q)
    kind, res = _last(q)
    assert kind == "berth_done" and not res.chart and needs_eye(res)


def test_cwn2_dates_over_several_parts_start_in_its_part_unless_its_trains_say_otherwise(tmp_path):
    plan = _versions(tmp_path / "plan.xml", THREE)
    said = []

    def run(dates, *times):
        cwn = write_period(tmp_path / f"SX {times[-1]}.xlsx", "SX Test", dates, [
            _block("1A02BS", time, "Worthing", days={day}) for day, time in enumerate(times)])
        return P.combine(cwn, [], xml_path=plan, out_dir=str(tmp_path), log=said.append)
    r = run("14/12/26 To 14/05/27", *["09.00"] * 5)                    # (retimed since: no part has it)
    assert len(r["counts"]) == 2 and any("06/02/27 of the XML, going by the first date" in s for s in said)
    r = run("14/12/26 To 14/05/27", "05.30", "05.30", "05.30", "05.40", "05.40")
    assert not r["path"] and "It cannot be told" in r["look"][0]


def test_cwn2_a_train_the_cwn_does_not_have_tells_its_part_too(tmp_path):
    """The second part adds a train and changes no other: a CWN without it is the first part's."""
    from test_berthing import diagram, train, xml
    days = "NNYYYYYNN"
    leg = [("BRGHTN", "05:20:00", "WRTHING", "05:40:00", "2", "3")]
    new = [("BRGHTN", "07:20:00", "WRTHING", "07:40:00", "2", "3")]
    plan = tmp_path / "plan.xml"
    plan.write_text(xml([train("1A02BS", "1", leg, days), train("1A04BS", "2", new, days).replace(
        '<train ', '<train validFrom="2027-02-28" validUntil="2027-05-15" ')], [
        diagram(1, "387/3", [(*leg[0][:4], "1A02BS", "1", [])], "Stabld", days),
        diagram(2, "387/3", [(*new[0][:4], "1A04BS", "2", [])], "Stabld", days).replace(
            '<unitDiagram ', '<unitDiagram startdate="2027-02-28" enddate="2027-05-15" ')]))
    own = X.create_cwn(str(plan), "", "", "SX", "2026-12-14", str(tmp_path), name="SX own", title="SX")["path"]
    wb = load_workbook(own)
    wb["Cover"].delete_rows(4, 2)                                       # (its dates and week)
    wb.save(own)
    r = P.combine(own, [], xml_path=str(plan), out_dir=str(tmp_path), name="out")
    assert r["summary"].endswith("27/02/27 to 15/05/27: 1 added train.")


def _last(q):
    import queue
    found = None
    while True:
        try:
            m = q.get_nowait()
        except queue.Empty:
            return found
        if m[0] not in ("log", "progress"):
            found = m


def test_cwn2_a_cwn_of_the_last_part_is_not_said_to_have_no_date_splits(tmp_path):
    plan = _versions(tmp_path / "plan.xml", THREE)
    cwn = write_period(tmp_path / "x.xlsx", "SX Apr", "29/03/27 To 14/05/27", [_block("1A02BS", "05.40", "Worthing")])
    with pytest.raises(P.PeriodsError, match="for the last part of the Attune XML \\(28/03/27 to 15/05/27\\)"):
        P.combine(cwn, [], xml_path=plan, out_dir=str(tmp_path))


@pytest.mark.parametrize("layout", P.LAYOUTS)
def test_cwn3_periods_with_the_same_name_are_told_apart(tmp_path, layout):
    base = write_period(tmp_path / "a.xlsx", "SX May 27", "17/05/27 To 10/12/27",
                        [_block("1A01", "06.00", "Victoria"), _block("1A03", "07.00", "Victoria")])
    one = write_period(tmp_path / "b.xlsx", "SX Dec 27", "20/09/27 To 10/12/27",
                       [_block("1A01", "06.05", "Victoria"), _block("1A03", "07.00", "Victoria")])
    two = write_period(tmp_path / "c.xlsx", "SX Dec 27", "18/10/27 To 10/12/27", [_block("1A01", "06.00", "Victoria")])
    three = write_period(tmp_path / "d.xlsx", "SX Dec 27 (2)", "15/11/27 To 10/12/27",
                         [_block("1A01", "06.00", "Victoria"), _block("1A03", "07.00", "Victoria"),
                          _block("1A05", "08.00", "Victoria")])
    r = P.combine(base, [one, two, three], layout=layout, out_dir=str(tmp_path), name="out")
    assert r["summary"].endswith("SX Dec 27: 1 train change; SX Dec 27 (3): 1 train not running; "
                                 "SX Dec 27 (2): 1 added train.")
    assert {n: sum(c.values()) for n, c in r["counts"].items()} == {"SX Dec 27": 1, "SX Dec 27 (3)": 1,
                                                                    "SX Dec 27 (2)": 1}
    notes = [n for _t, n in _laid(r["path"]) if n]
    assert "SX Dec 27 (every day): Time 06.05 (was 06.00)" in notes
    assert "SX Dec 27 (3) (every day): Does not run" in notes


def _named(tmp_path, stem, name, blocks, base=BASE):
    path = str(tmp_path / f"{stem}.xlsx")
    X.write([X.Tab("BTN", "Brighton (BTN)", frozenset({"BRGHTN"}), list(blocks))], base,
            ["Operator", "Carriage Working Notice", name, "17/05/27 To 10/12/27"], path)
    return path


@pytest.mark.parametrize("layout", P.LAYOUTS)
def test_cwn4_a_cwn_for_other_days_is_not_said_to_have_no_changes(tmp_path, layout, capsys):
    sx = _named(tmp_path, "sx", "SX May 27", [_block("1A01", "06.00", "Victoria")])
    sep = _named(tmp_path, "sep", "SX Sep 27", [_block("1A01", "06.05", "Victoria")])
    so = _named(tmp_path, "so", "SO May 27", [_block("1A01", "09.00", "Victoria", days={5})], frozenset({5}))
    r = P.combine(sx, [sep, so], layout=layout, out_dir=str(tmp_path), name="out")
    assert r["look"] == ["SO May 27 is for Sat and SX May 27 for Mon-Fri, so nothing was compared with it."]
    assert r["summary"].endswith("SX Sep 27: 1 train change; SO May 27: nothing compared.")
    from rstools.commands.cwn import cwn_periods_cli
    cwn_periods_cli([sx, so, "--layout", layout, "--out", str(tmp_path)])
    assert "Warning: SO May 27 is for Sat and" in capsys.readouterr().out


def test_cwn4_days_only_one_of_two_cwns_covers_are_said(tmp_path):
    sx = _named(tmp_path, "sx", "SX May 27", [_block("1A01", "06.00", "Victoria")])
    six = _named(tmp_path, "six", "Mondays to Saturdays Sep 27", [_block("1A01", "06.00", "Victoria", days=range(6))],
                 frozenset(range(6)))
    r = P.combine(sx, [six], out_dir=str(tmp_path), name="out")
    assert r["look"] == [] and r["warnings"] == [
        "SX May 27 does not cover Sat, so Mondays to Saturdays Sep 27 was compared on Mon-Fri only."]
    r = P.combine(six, [sx], out_dir=str(tmp_path), name="out")
    assert r["warnings"] == ["SX May 27 does not cover Sat, so SX May 27 was compared on Mon-Fri only."]


def _berth(hc, arrives, days=BASE):
    c = X.Content("", "S", "", "2", "Berth", (X.Unit("377", "20"),), frm="Victoria", inwards=arrives, in_id=hc,
                  berth=True)
    return X.Block(c, set(days))


def test_cwn5_trains_added_around_midnight_go_in_time_order(tmp_path):
    """'00.40+1' was read as 00.40: put at the top, and 23.30 after the trains past midnight."""
    def period(stem, *blocks):
        return write_period(tmp_path / f"{stem}.xlsx", stem, "17/05/27 To 10/12/27", blocks)

    def t(hc, time):
        return _block(hc, time, "Victoria")
    a = period("a", t("1A00", "00.10"), t("1A01", "06.00"), t("1A03", "22.00"), _berth("5V03", "00.05+1"),
               t("1A09", "00.20+1"))
    b = period("b", t("1A00", "00.10"), t("1A02", "00.15"), t("1A01", "06.00"), t("1A03", "22.00"),
               t("1A07", "23.30"), _berth("5V03", "00.05+1"), t("1A09", "00.20+1"))
    c = period("c", t("1A00", "00.10"), t("1A01", "06.00"), t("1A03", "22.00"), _berth("5V03", "00.05+1"),
               _berth("5V05", "00.12+1"), t("1A09", "00.20+1"), t("1A11", "00.40+1"))
    rows, _ws = _rows(P.combine(a, [b, c], out_dir=str(tmp_path), name="out")["path"], "BTN")
    assert [r[0] or r[13] for r in rows] == ["1A00", "1A02", "1A01", "1A03", "1A07", "5V03", "5V05", "1A09", "1A11"]


def test_cwn5_a_tab_with_its_berths_last_or_no_plus_ones_keeps_its_order(tmp_path):
    """A CWN made from the XML lists its berths after its trains, and a CWN may end with 00.20 with no '+1'."""
    def t(hc, time):
        return _block(hc, time, "Victoria")
    a = write_period(tmp_path / "a.xlsx", "a", "17/05/27 To 10/12/27", [
        t("1A01", "06.00"), t("1A03", "22.00"), t("1A09", "00.20"), _berth("5V01", "05.00"), _berth("5V03", "21.00")])
    b = write_period(tmp_path / "b.xlsx", "b", "17/05/27 To 10/12/27", [
        t("1A01", "06.00"), t("1A03", "22.00"), t("1A07", "23.30"), t("1A09", "00.20"), t("1A11", "00.40"),
        _berth("5V01", "05.00"), _berth("5V02", "10.00"), _berth("5V03", "21.00")])
    rows, _ws = _rows(P.combine(a, [b], out_dir=str(tmp_path), name="out")["path"], "BTN")
    assert [r[0] or r[13] for r in rows] == ["1A01", "1A03", "1A07", "1A09", "1A11", "5V01", "5V02", "5V03"]


def _moved(path, order, heads=()):
    """The CWN with its location tab's columns in `order` (the numbers they had), `heads` given new headings."""
    wb = load_workbook(path)
    ws = wb["BTN"]
    rows = [[c.value for c in r] for r in ws.iter_rows(min_row=2)]
    ws.delete_rows(2, ws.max_row)
    for n, row in enumerate(rows):
        for c, was in enumerate(order, start=1):
            v = row[was - 1] if was else None
            ws.cell(n + 2, c, dict(heads).get(v, v) if n == 0 else v)
    wb.save(path)
    return path


@pytest.mark.parametrize("layout", P.LAYOUTS)
def test_cwn6_columns_are_compared_by_their_headings(tmp_path, layout):
    """PL before TIME: every train read 'Time 2 (was 06.00); Platform 06.00 (was 2)'."""
    def period(stem, *blocks):
        return write_period(tmp_path / f"{stem}.xlsx", stem, "17/05/27 To 10/12/27", blocks)
    a = period("a", _block("1A01", "06.00", "Victoria"), _block("1A03", "07.00", "Victoria"))
    b = _moved(period("b", _block("1A01", "06.00", "Victoria"), _block("1A03", "07.05", "Victoria"),
                      _block("1A05", "08.00", "Victoria")), [1, 2, 4, 3, *range(5, 16)], {"TIME": "DEP"}.items())
    c = period("c", _block("1A01", "06.00", "Victoria"), _block("1A03", "07.00", "Victoria"))
    r = P.combine(a, [b, c], layout=layout, out_dir=str(tmp_path), name="out")
    assert r["warnings"] == [] and r["summary"].endswith("b: 1 train change, 1 added train; c: no changes.")
    rows, ws = _rows(r["path"], "BTN" if layout == "merged" else "BTN b")
    assert [ws.cell(2, c).value for c in (3, 4)] == ["TIME", "PL"]
    assert ("1A03", "07.05", "2") in [(row[0], row[2], row[3]) for row in rows]
    assert ("1A05", "08.00", "2") in [(row[0], row[2], row[3]) for row in rows]


def test_cwn6_a_column_only_one_cwn_has_is_said_not_a_change(tmp_path):
    a = write_period(tmp_path / "a.xlsx", "a", "17/05/27 To 10/12/27", [_block("1A01", "06.00", "Victoria")])
    b = write_period(tmp_path / "b.xlsx", "b", "17/05/27 To 10/12/27", [_block("1A01", "06.00", "Victoria")])
    _moved(b, [1, 2, 3, 4, 5, 6, 7, *range(9, 16)])                 # (no PM column)
    r = P.combine(a, [b], out_dir=str(tmp_path), name="out")
    assert r["summary"].endswith("b: no changes.")
    assert r["warnings"] == ["b and a do not both have 1 column, so it was left out of the comparison: PM berth."]


def test_cwn6_the_xmls_parts_are_laid_out_in_the_cwns_columns(tmp_path):
    plan = _versions(tmp_path / "plan.xml", THREE)
    cwn = X.create_cwn(plan, "", "", "SX", "2026-12-14", str(tmp_path), name="own", title="SX Test")["path"]
    _moved(cwn, [1, 2, 4, 3, *range(5, 16)])
    r = P.combine(cwn, [], xml_path=plan, out_dir=str(tmp_path), name="parts")
    rows, ws = _rows(r["path"], "BTN")
    assert [(row[2], row[3]) for row in rows if row[0]] == [("2", t) for t in ("05.20", "05.30", "05.40")]
    assert ws.cell(4, 4).fill.fgColor.rgb.endswith("00B0F0") and not ws.cell(4, 3).fill.fgColor.rgb.endswith("00B0F0")


def test_cwn4_an_xml_with_no_trains_on_the_cwns_days_is_not_said_to_have_no_changes(tmp_path):
    plan = _versions(tmp_path / "plan.xml", THREE)                  # (Mondays to Fridays)
    so = str(tmp_path / "so.xlsx")
    X.write([X.Tab("BTN", "Brighton (BTN)", frozenset({"BRGHTN"}), [_block("1A02BS", "05.20", "Worthing", days={5})])],
            frozenset({5}), ["Operator", "Carriage Working Notice", "SO Dec 26", "19/12/26 To 30/01/27"], so)
    r = P.combine(so, [], xml_path=plan, out_dir=str(tmp_path), name="out")
    assert r["look"] == ["The Attune XML has no trains at the locations of SO Dec 26 on its days (Sat), so nothing "
                         "was compared."]
    assert r["summary"].endswith("07/02/27 to 27/03/27: nothing compared; 28/03/27 to 15/05/27: nothing compared.")


def _dividing(path, dest, unit_to):
    """1A02BS Brighton – Hove – Worthing, whose one unit comes off at Hove; after 6 February it runs to `dest`, its
    unit to `unit_to` ('': no unit diagram)."""
    from test_berthing import diagram, train, xml
    days = "NNYYYYYNN"
    parts = [("2026-12-13", "2027-02-06", "WRTHING", "HOVE"), ("2027-02-07", "2027-05-15", dest, unit_to)]
    trains, diagrams = [], []
    for n, (frm, to, end, off) in enumerate(parts, start=1):
        legs = [("BRGHTN", "05:20:00", "HOVE", "05:25:00", "2", "1"), ("HOVE", "05:26:00", end, "05:40:00", "1", "3")]
        trains.append(train("1A02BS", str(n), legs, days).replace(
            '<train ', f'<train validFrom="{frm}" validUntil="{to}" '))
        if off:
            arr = "05:25:00" if off == "HOVE" else "05:40:00"
            diagrams.append(diagram(n, "387/3", [("BRGHTN", "05:20:00", off, arr, "1A02BS", str(n), [])], "Stabld",
                                    days).replace('<unitDiagram ', f'<unitDiagram startdate="{frm}" enddate="{to}" '))
    path.write_text(xml(trains, diagrams))
    return str(path)


@pytest.mark.parametrize("layout", P.LAYOUTS)
@pytest.mark.parametrize("dest, unit_to, words", [
    ("WRTHING", "", None),                                         # (no unit diagram: its portion's end is not known)
    ("LTLHMPT", "", "Destination LTLHMPT (was WRTHING [HOVE])"),   # (the train itself goes somewhere else)
    ("WRTHING", "WRTHING", "Destination WRTHING (was WRTHING [HOVE])")])      # (its unit goes further than it did)
def test_a_part_with_no_unit_diagram_does_not_change_the_destination(tmp_path, layout, dest, unit_to, words):
    """5.0.58 noted 'Destination Horsham (was Horsham [Victoria])' for each train a later part of the XML has no unit
    diagram for."""
    plan = _dividing(tmp_path / "plan.xml", dest, unit_to)
    cwn = X.create_cwn(plan, "", "", "SX", "2026-12-14", str(tmp_path), name="own", title="SX Test")["path"]
    rows, ws = _rows(P.combine(cwn, [], xml_path=plan, layout=layout, out_dir=str(tmp_path), name="out")["path"], "BTN")
    row = next(n for n, r in enumerate(rows) if r[0])
    train, note = rows[row], rows[row][15]
    assert train[4].upper() == "WRTHING [HOVE]"
    assert ("Unit / stock blank" in note) == (not unit_to), note
    got = [w for w in note.split(": ", 1)[1].split("; ") if w.startswith("Destination")]
    assert [w.upper() for w in got] == ([words.upper()] if words else [])
    assert (ws.cell(row + 3, 5).fill.fill_type == "solid" and ws.cell(row + 3, 5).fill.fgColor.rgb.endswith("00B0F0")
            ) == bool(words)


def _joined(path, start, unit_from):
    """1A02BS Hove – Brighton – Worthing, whose one unit was brought into it at Hove by 2B01BS from Lovers Walk; after
    6 February it starts at `start`, its unit from `unit_from` ('': no unit diagram)."""
    from test_berthing import diagram, train, xml
    from test_cwn_build import _stop, _with_stop
    days = "NNYYYYYNN"
    parts = [("2026-12-13", "2027-02-06", "HOVE", "LOVRSWS"), ("2027-02-07", "2027-05-15", start, unit_from)]
    trains = [train("2B02BS", "80", [("BRGHTN", "07:00:00", "HOVE", "07:10:00", "2", "1")], days)]     # (a BTN tab)
    diagrams = []
    for n, (frm, to, first, brought) in enumerate(parts, start=1):
        dated = f'<train validFrom="{frm}" validUntil="{to}" '
        trains.append(train("1A02BS", str(n), [(first, "06:00:00", "BRGHTN", "06:10:00", "1", "2"),
                                               ("BRGHTN", "06:15:00", "WRTHING", "06:30:00", "2", "1")],
                            days).replace('<train ', dated))
        trains.append(train("2B01BS", f"9{n}", [("LOVRSWS", "05:30:00", "HOVE", "05:50:00", "1", "1")],
                            days).replace('<train ', dated))
        if brought:
            moves = [("HOVE", "06:00:00", "WRTHING", "06:30:00", "1A02BS", str(n), [])]
            if brought == "LOVRSWS":
                moves.insert(0, ("LOVRSWS", "05:30:00", "HOVE", "05:50:00", "2B01BS", f"9{n}", []))
            dg = diagram(n, "387/3", moves, "Stabld", days).replace(
                '<unitDiagram ', f'<unitDiagram startdate="{frm}" enddate="{to}" ')
            diagrams.append(_with_stop(dg, _stop("HOVE", "ATTTT"), 2) if brought == "LOVRSWS" else dg)
    path.write_text(xml(trains, diagrams))
    return str(path)


@pytest.mark.parametrize("layout", P.LAYOUTS)
@pytest.mark.parametrize("start, unit_from, words", [
    ("HOVE", "", None),                                       # (no unit diagram: its portion's start is not known)
    ("SHRHMBS", "", "From SHRHMBS (was HOVE [LOVRSWS])"),     # (the train itself starts somewhere else)
    ("HOVE", "HOVE", "From HOVE (was HOVE [LOVRSWS])")])      # (its unit now starts with the train)
def test_a_part_with_no_unit_diagram_does_not_change_where_a_train_is_from(tmp_path, layout, start, unit_from, words):
    """The same in FROM (5.0.59 noted 'From Horsham (was Horsham [Victoria])')."""
    plan = _joined(tmp_path / "plan.xml", start, unit_from)
    cwn = X.create_cwn(plan, "", "", "SX", "2026-12-14", str(tmp_path), name="own", title="SX Test")["path"]
    rows, ws = _rows(P.combine(cwn, [], xml_path=plan, layout=layout, out_dir=str(tmp_path), name="out")["path"], "BTN")
    row = next(n for n, r in enumerate(rows) if r[0] == "1A02BS")
    train, note = rows[row], rows[row][15]
    assert train[10].upper() == "HOVE [LOVRSWS]"
    assert ("Unit / stock blank" in note) == (not unit_from), note
    got = [w for w in note.split(": ", 1)[1].split("; ") if w.startswith("From")]
    assert [w.upper() for w in got] == ([words.upper()] if words else [])
    fill = ws.cell(row + 3, 11).fill
    assert (fill.fill_type == "solid" and fill.fgColor.rgb.endswith("00B0F0")) == bool(words)


@pytest.mark.parametrize("a, b, change", [("19A", "19", False), ("19", "19A", False), ("(19A", "(19", False),
                                          ("19A", "19B", True), ("19A", "20", True), ("19", "191", True)])
def test_a_diagram_that_differs_only_by_trents_letter_is_no_change(tmp_path, a, b, change):
    """The owner, 23 Dec 2026: TRENT writes some diagrams with a letter (19A) where the XML has 19. Not a change, so
    no note; another number, or another letter, still is."""
    one = write_period(tmp_path / "a.xlsx", "SX May 27", "17/05/27 To 10/12/27",
                       [_block("1A01", "06.00", "Hove", diag=a)])
    two = write_period(tmp_path / "b.xlsx", "SX Sep 27", "20/09/27 To 10/12/27",
                       [_block("1A01", "06.00", "Hove", diag=b)])
    base, other = P.read_period(one), P.read_period(two)
    diffs = P.compare_tab(base.model.sheets["BTN"], other.model.sheets["BTN"], base.cover, other.cover, 1)
    assert bool(diffs) == change


def test_a_units_row_is_paired_past_trents_letter():
    """Two units in another order, one lettered in one CWN only: still the same formation."""
    va = [["1A01", ""], ["", "19A"], ["", "20"]]
    vb = [["1A01", ""], ["", "20"], ["", "19"]]
    assert sorted(P._row_pairs(va, vb, {2}, 2)) == [(0, 0), (1, 2), (2, 1)]


def test_a_next_day_time_is_placed_after_midnight(tmp_path):
    """'04.10+1' is the next day's, in the CWN comparison, a reorder and other operators' rows alike: it was put with
    the morning's trains."""
    from rstools.clock import cwn_run_minutes
    assert [cwn_run_minutes(t) for t in ("04.10+1", "04+10 +1", "04.10", "4.10+1", "", "04+10")] == [
        1690, 1690, 250, 1690, None, 250]
    from openpyxl import load_workbook

    from cwn_compare import other_trains as O
    path = write_period(tmp_path / "a.xlsx", "SX May 27", "17/05/27 To 10/12/27",
                        [_block("1A01", "04.00", "Hove"), _block("1A02", "23.50", "Hove"),
                         _block("1A03", "04.10+1", "Hove")])
    sm = parse_workbook(load_workbook(path)).sheets["BTN"]
    assert [b.sort_time for b in sm.blocks] == [240, 1430, 1690]
    assert O._target_row(sm, O.NewRow(1500, False, {}, ("", ""))) == sm.blocks[2].start_row    # (before: the end)


def test_cwn7_an_xml_whose_only_other_part_is_a_short_week_says_so(tmp_path):
    """The run said the XML had no date splits, when the one it has had been left out as a short week."""
    plan = _versions(tmp_path / "plan.xml", [("2026-12-13", "2027-05-08", "05:20"),
                                             ("2027-05-09", "2027-05-15", "05:30")])
    cwn = write_period(tmp_path / "x.xlsx", "SX Dec", "14/12/26 To 07/05/27", [_block("1A02BS", "05.20", "Worthing")])
    with pytest.raises(P.PeriodsError, match="Short weeks left out: 09/05/27 to 15/05/27"):
        P.combine(cwn, [], xml_path=plan, out_dir=str(tmp_path))


def test_cwn7_a_short_week_beside_other_parts_is_in_the_warnings(tmp_path):
    plan = _versions(tmp_path / "plan.xml", [("2026-12-13", "2027-02-06", "05:20"),
                                             ("2027-02-07", "2027-05-08", "05:30"),
                                             ("2027-05-09", "2027-05-15", "05:40")])
    cwn = write_period(tmp_path / "x.xlsx", "SX Dec", "14/12/26 To 05/02/27", [_block("1A02BS", "05.20", "Worthing")])
    got = P.combine(cwn, [], xml_path=plan, out_dir=str(tmp_path))
    assert "Short weeks left out: 09/05/27 to 15/05/27." in got["warnings"]


def test_cwn10_a_period_whose_tab_is_named_in_another_case_keeps_the_headings(pair):
    may, sep, tmp_path = pair
    wb = load_workbook(sep)
    ws = wb["BTN"]
    ws.title = "other"                      # (straight to Btn, openpyxl takes BTN as in use and makes it Btn1)
    ws.title = "Btn"
    wb.save(sep)
    got = P.combine(may, [sep], layout="separate", out_dir=str(tmp_path))
    wb = load_workbook(got["path"])
    later = wb[wb.sheetnames[wb.sheetnames.index("BTN") + 1]]
    assert [c.value for c in later[2]][:5] == [c.value for c in wb["BTN"][2]][:5] == ["ID", "DAYS", "TIME", "PL",
                                                                                     "DESTINATION"]
    assert later.column_dimensions["E"].width == wb["BTN"].column_dimensions["E"].width


def test_cwn14_times_kept_as_excel_times_are_compared_and_written_as_times(pair):
    """They were read as fractions of a day: 'Time 0.2534... (was 0.25)', and a change against the same time as text."""
    import datetime
    may, sep, tmp_path = pair
    for path in (may, sep):
        wb = load_workbook(path)
        for row in wb["BTN"].iter_rows(min_row=3):
            if row[2].value and (path == sep or row[0].value == "1A01"):
                h, m = str(row[2].value).split(".")
                row[2].value = datetime.time(int(h), int(m))
        wb.save(path)
    got = P.combine(may, [sep], out_dir=str(tmp_path))
    rows, _ws = _rows(got["path"], "BTN")
    times = {r[0]: r[2] for r in rows if r[0]}
    assert times["1A01"] == "06.00" and times["1A07"] == "07.30"
    notes = " ".join(str(r[-1]) for r in rows if r[-1])
    assert "0.2" not in notes and "Time 07.05 (was 07.00)" in notes
    assert not any(r[0] == "1A01" and r[-1] for r in rows)


def _beside(path, heading, at, remarks):
    """Adds the planner's own column to the CWN: `heading` in column `at`, and {headcode: what it says}."""
    wb = load_workbook(path)
    ws = wb["BTN"]
    ws.cell(2, at, heading)
    for r in range(3, ws.max_row + 1):
        if ws.cell(r, 1).value in remarks:
            ws.cell(r, at, remarks[ws.cell(r, 1).value])
    wb.save(path)
    return path


def _trains(path, sheet="BTN"):
    """The heading row, and each train's row by (headcode, days)."""
    ws = load_workbook(path)[sheet]
    rows = [[c.value for c in r] for r in ws.iter_rows(min_row=2)]
    return rows[0], {(r[0], r[1]): r for r in rows[1:] if r[0]}


def test_phase7_the_planners_own_columns_are_kept(pair):
    """(5.0.36) A Remarks column right of the table was dropped. The base's stays where it is, the later CWN's goes
    under the same heading, and what is only in the later one goes after it, before the notes."""
    import datetime
    may, sep, out = pair
    _beside(may, "Remarks", 16, {"1A01": "Crew change", "1A05": datetime.time(8, 15)})
    _beside(sep, "Checked", 16, {"1A07": "AB"})
    _beside(sep, "REMARKS", 18, {"1A07": "Agreed with NR", "1A01": "Nobody sees this"})
    r = P.combine(may, [sep], out_dir=str(out), name="own")
    heads, trains = _trains(r["path"])
    assert heads[15:] == ["Remarks", "Checked", "NOTES"]
    assert trains[("1A01", None)][15:] == ["Crew change", None, None]
    assert trains[("1A05", None)][15] == datetime.time(8, 15)                           # (still a time)
    assert trains[("1A07", None)][15:] == ["Agreed with NR", "AB", "SX September 27 (every day): Added"]
    assert "1 train change, 1 added train, 1 train not running" in r["summary"]         # never compared
    assert r["warnings"] == ["SX September 27's own columns Checked, REMARKS are not compared, and are shown only on "
                             "the trains it changes or adds."]
    ws = load_workbook(r["path"])["BTN"]
    assert not any(c.has_style for row in ws.iter_rows(min_row=3, min_col=16) for c in row if c.value is None)


def test_phase7_own_columns_on_each_periods_tab_and_a_remark_under_a_train(pair):
    may, sep, out = pair
    wb = load_workbook(may)
    ws = wb["BTN"]
    ws.cell(ws.max_row + 1, 17, "Last train of the day")             # (nothing in the table on its row, no heading)
    wb.save(may)
    _beside(sep, "Remarks", 16, {"1A01": "Kept"})
    r = P.combine(may, [sep], layout="separate", out_dir=str(out), name="own")
    ws = load_workbook(r["path"])["BTN"]
    assert ws.cell(ws.max_row, 17).value == "Last train of the day" and ws.cell(2, 18).value == "NOTES"
    heads, trains = _trains(r["path"], "BTN SX September 27")
    assert heads[17:] == ["Remarks", "NOTES"] and trains[("1A01", None)][17] == "Kept"
    assert r["warnings"] == ["SX September 27's own column Remarks is not compared, and is shown only on the tabs it "
                             "has here."]


def test_phase7_a_comparisons_change_notes_are_not_the_planners(pair):
    may, sep, out = pair
    _beside(may, "Change notes", 16, {"1A01": "Retimed"})
    r = P.combine(may, [sep], out_dir=str(out), name="own")
    assert _trains(r["path"])[0][15:] == ["NOTES"] and r["warnings"] == []


def _two_tabs(path, name, tabs):
    X.write([X.Tab(code, code, frozenset({code}), [_block(hc, "06.00", "Victoria") for hc in hcs])
             for code, hcs in tabs], BASE, ["Operator", "Carriage Working Notice", name, "17/05/27 To 10/12/27"],
            str(path))
    return str(path)


def test_phase7_a_tab_the_later_cwn_does_not_have_is_not_compared(tmp_path):
    """(5.0.36) Every train of the tab read 'Does not run'."""
    a = _two_tabs(tmp_path / "a.xlsx", "a", [("BTN", ["1A01"]), ("HOV", ["2B01", "2B03"]), ("LEW", ["2C01"])])
    b = _two_tabs(tmp_path / "b.xlsx", "b", [("BTN", ["1A01"])])
    c = _two_tabs(tmp_path / "c.xlsx", "c", [("BTN", ["1A01"]), ("LEW", ["2C01"]), ("HOV", ["2B01"])])
    r = P.combine(a, [b, c], out_dir=str(tmp_path), name="out")
    assert r["summary"].endswith("b: no changes; c: 1 train not running.")
    assert r["warnings"] == ["b has no tabs for HOV, LEW, so the trains there were not compared."]
    assert [row[15] for row in _rows(r["path"], "HOV")[0] if row[0]] == [None, "c (every day): Does not run"]
    from rstools.run_texts import to_heed
    assert to_heed(r["warnings"]) == r["warnings"]                                      # (amber)
    one = P.combine(a, [_two_tabs(tmp_path / "d.xlsx", "d", [("BTN", ["1A01"]), ("LEW", ["2C01"])])],
                    layout="separate", out_dir=str(tmp_path), name="one")
    assert one["warnings"] == ["d has no tab for HOV, so the trains there were not compared."]


def test_phase7_every_part_is_not_checked_on_a_tab_the_later_cwn_does_not_have(tmp_path):
    a = _two_tabs(tmp_path / "a.xlsx", "a", [("BTN", ["1A01"]), ("HOV", ["1A01"])])
    b = _two_tabs(tmp_path / "b.xlsx", "b", [("BTN", ["1A01"])])
    r = P.combine(a, [b], out_dir=str(tmp_path), name="out", all_changes=True,
                  vpts=[_vpt(tmp_path / "a.vpt"), _vpt(tmp_path / "b.vpt", line="SL")])
    assert "elsewhere" not in str(r["warnings"]) and r["counts"]["b"]["elsewhere"] == 1
    assert [row[15] for row in _rows(r["path"], "HOV")[0] if row[0]] == [None]


@pytest.mark.parametrize("layout", P.LAYOUTS)
def test_phase7_the_filter_buttons_and_the_covers_merged_cells_are_kept(pair, layout):
    from openpyxl.styles import Alignment
    may, sep, out = pair
    wb = load_workbook(may)
    wb["BTN"].auto_filter.ref = f"A1:O{wb['BTN'].max_row}"
    wb["Cover"].merge_cells("A1:O1")
    wb["Cover"]["A1"].alignment = Alignment(horizontal="center")
    wb.save(may)
    r = P.combine(may, [sep], layout=layout, out_dir=str(out), name="look")
    wb = load_workbook(r["path"])
    assert [str(m) for m in wb["Cover"].merged_cells.ranges] == ["A1:O1"]
    assert wb["Cover"]["A1"].alignment.horizontal == "center"
    for ws in wb.worksheets[1:]:
        assert ws.auto_filter.ref == f"A1:P{ws.max_row}" and ws.cell(2, 16).value == "NOTES"


def test_leaving_out_what_every_part_says_changes_no_count():
    import random
    from cwn_compare import periods as P
    rnd = random.Random(5)

    def made():
        return [{("tab", n): frozenset({(rnd.randrange(3),)}) for n in range(60) if rnd.random() < 0.8}
                for _ in range(3)]
    mine, parts = made(), [made() for _ in range(4)]
    for kind in range(3):                                        # (most of a timetable is the same in every part)
        for n in range(30):
            for p in parts:
                p[kind][("tab", n)] = frozenset({(1,)})
    fewer = P._telling(parts)
    assert all(len(b[0]) < len(a[0]) for a, b in zip(parts, fewer))
    for listed in (True, False):
        for i in range(4):
            for j in range(4):
                if i != j:
                    assert P._agrees(mine, fewer[i], fewer[j], listed) == P._agrees(mine, parts[i], parts[j], listed)
