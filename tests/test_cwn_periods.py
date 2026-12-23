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
