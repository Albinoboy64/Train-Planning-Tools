"""Combining CWNs by timetable period (cwn_compare/periods.py), on made-up CWNs written by the XML builder's
writer: a base period and a later one that retimes a train on Fridays, drops one, adds one and lists a train's
note lines in another order (no change)."""
import os

import pytest
from openpyxl import load_workbook

from cwn_compare import fromxml as X
from cwn_compare import periods as P
from cwn_compare.model import parse_workbook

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
