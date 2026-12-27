"""Rows written by the app itself (rstools/xlrows.py) against openpyxl's: every workbook here is saved both ways and
compared part for part, byte for byte, so neither way can drift from the other. All on made-up workbooks."""
import datetime
import os
import types
import zipfile

import openpyxl
import pytest
from openpyxl import Workbook, load_workbook
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.comments import Comment
from openpyxl.formatting.rule import CellIsRule, ColorScaleRule, FormulaRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Protection, Side
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.worksheet.formula import ArrayFormula

from cwn_compare import engine
from cwn_compare import fromxml as X
from cwn_compare import periods as P
from cwn_compare.loader import load_any
from cwn_compare.options import Options
from rstools import errorlog, fsutil, xlrows
from rstools.xlsave import save_workbook

AWKWARD = [" kept spaces ", "two\nlines", "a & b < c > d \"e\"", "=1+1", "#N/A", "", "   ", "-", "É – ’", "0123",
           "a\rb", "tab\there", "\n"]


def parts(path):
    """A workbook's parts in order, less the time it was made."""
    with zipfile.ZipFile(path) as z:
        return [(n, z.read(n)) for n in z.namelist() if n != "docProps/core.xml"]


@pytest.fixture
def ways(monkeypatch):
    """ways(make): make(way) saves workbooks and returns their paths; run for 'new' and 'old' and compared. Gives the
    new way's paths. `quick`: whether the new way must have written the rows itself."""
    wrote = []
    whole = xlrows.RowWriter.whole
    monkeypatch.setattr(xlrows.RowWriter, "whole", lambda self: wrote.append(self.ws.title) or whole(self))
    clock = type("Clock", (datetime.datetime,), {"now": classmethod(lambda cls, tz=None: cls(2026, 12, 25, 12, 0))})
    monkeypatch.setattr(engine, "_dt", types.SimpleNamespace(datetime=clock))
    monkeypatch.setattr("cwn_compare.report.datetime", types.SimpleNamespace(datetime=clock), raising=False)

    def run(make, quick=True):
        monkeypatch.delenv(xlrows.OLD_WAY, raising=False)
        new = make("new")
        assert bool(wrote) == quick, wrote
        wrote.clear()
        monkeypatch.setenv(xlrows.OLD_WAY, "1")
        old = make("old")
        assert not wrote and len(new) == len(old) > 0
        monkeypatch.delenv(xlrows.OLD_WAY)
        for a, b in zip(new, old):
            a, b = parts(a), parts(b)
            assert [n for n, _d in a] == [n for n, _d in b]
            for (name, got), (_n, want) in zip(a, b):
                assert got == want, name
        return new
    return run


def everything():
    """A workbook with every feature a planner's file could carry."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Everything & <more>"
    ws.append([*AWKWARD, None, 1, 2.5, -0.1, 1e21, 12345678901234567890, float("nan"), True, False])
    for col, v in enumerate([datetime.datetime(2026, 12, 24, 9, 30), datetime.date(2026, 12, 24), datetime.time(5, 7),
                             datetime.timedelta(hours=26), "#N/A", "1V23"], 1):
        ws.cell(2, col, v)
    ws["A3"] = CellRichText("plain ", TextBlock(InlineFont(b=True, color="FFFF0000"), "red \n"), " end")
    ws["B3"], ws["B3"].comment = "hover", Comment("a note\non two lines", "TPT")
    ws["A4"].comment = Comment("on an empty cell", "TPT")
    ws["C3"], ws["C3"].hyperlink = "link", "#'Second'!A1"
    ws["D3"], ws["D3"].hyperlink = "web", "https://example.com/?a=1&b=2"
    ws["E3"] = CellRichText()
    ws["A5"] = "merged"
    ws["A5"].border = Border(left=Side("thin"), right=Side("thin"), top=Side("thin"), bottom=Side("double"))
    ws.merge_cells("A5:C6")
    ws["D5"].fill = PatternFill("solid", fgColor="FFFFFF00")
    ws["E5"].font = Font(name="Courier New", strike=True, u="single", sz=9)
    ws["F5"].alignment = Alignment(wrap_text=True, textRotation=90)
    ws["G5"].protection = Protection(locked=False)
    ws["H5"], ws["H5"].number_format = 0.25, "[hh]:mm"
    ws["KA9"] = "far to the right"
    ws.conditional_formatting.add("H1:H9", CellIsRule(operator="greaterThan", formula=["1"],
                                                      fill=PatternFill(bgColor="FFFF0000")))
    ws.conditional_formatting.add("I1:I9", ColorScaleRule(start_type="min", start_color="FFFFFF", end_type="max",
                                                          end_color="FF0000"))
    dv = DataValidation(type="list", formula1='"Yes,No"', allow_blank=True, prompt="one\nof two")
    ws.add_data_validation(dv)
    dv.add("J1:J20")
    ws.freeze_panes = "B2"
    ws.auto_filter.ref = "A1:G3"
    ws.print_title_rows, ws.print_area = "1:1", "A1:M9"
    ws.page_setup.orientation = "landscape"
    ws.oddFooter.center.text = "Page &P\nof the plan"
    ws.sheet_properties.tabColor = "FF00FF00"
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["K"].hidden = True
    ws.row_dimensions[3].height = 40
    ws.row_dimensions[7].hidden = True
    ws.row_dimensions[8].outlineLevel = 1
    ws.row_dimensions[2].fill = PatternFill("solid", fgColor="FFEEEEEE")
    ws.protection.sheet = True
    from openpyxl.chart import BarChart, Reference
    chart = BarChart()
    chart.add_data(Reference(ws, min_col=8, max_col=9, min_row=1, max_row=5))
    ws.add_chart(chart, "L10")
    two = wb.create_sheet("Second")
    two["C4"] = "only one cell"
    two.sheet_state = "hidden"
    from openpyxl.worksheet.table import Table
    three = wb.create_sheet("Table")
    for row in (["H1", "H2"], [1, "x"], [2, "y"]):
        three.append(row)
    three.add_table(Table(displayName="T1", ref="A1:B3"))
    wb.create_sheet("Empty")
    from openpyxl.workbook.defined_name import DefinedName
    wb.defined_names["Place"] = DefinedName("Place", attr_text="'Second'!$C$4")
    return wb


def test_a_workbook_with_everything_is_the_same_file_either_way(tmp_path, ways):
    def make(way):
        first, again = str(tmp_path / f"{way}.xlsx"), str(tmp_path / f"{way} again.xlsx")
        save_workbook(everything(), first, trim="", quick=True)
        wb = load_any(first, rich_text=True)             # (as a task marking a planner's own file does)
        wb.worksheets[0]["B1"].fill = PatternFill("solid", fgColor="FFFF0000")
        save_workbook(wb, again, trim="data", quick=True)
        return [first, again]
    first, _again = ways(make)
    ws = load_workbook(first).worksheets[0]
    assert ws["B1"].value == "two\nlines" and ws["D1"].value == "=1+1" and ws["D1"].data_type == "s"
    assert ws["KA9"].value == "far to the right" and ws["B3"].comment.text.startswith("a note")


def _formula(ws):
    ws["A9"] = ArrayFormula("A9:A10", "=B1:B2*2")


def _odd(ws):
    ws["A9"] = "x"
    ws["A9"].data_type = "str"                           # (a formula's own text, as another program could leave it)


@pytest.mark.parametrize("put", [_formula, _odd])
def test_a_value_the_writer_does_not_know_sends_the_whole_workbook_the_old_way(tmp_path, ways, monkeypatch, put):
    def make(way):
        wb = everything()
        put(wb["Second"])
        path = str(tmp_path / f"{way}.xlsx")
        steps = []
        save_workbook(wb, path, progress=steps.append, quick=True)
        assert steps[-1] == 1.0
        return [path]
    plain = fsutil.plain_text
    if put is _formula:                                  # (the app keeps a formula only where a tool marks its own)
        monkeypatch.setattr("rstools.fsutil.plain_text", lambda ws, keep=None: ws.title == "Second" or plain(ws))
    ways(make, quick=False)                              # (seen before anything is written)
    monkeypatch.setattr(xlrows, "why_not", lambda wb: os.environ.get(xlrows.OLD_WAY, ""))
    os.remove(tmp_path / "new.xlsx")
    os.remove(tmp_path / "old.xlsx")
    ways(make)                                           # (and were it not: met part way, the file is made again)


@pytest.mark.parametrize("what", ["lxml", "version", "pivot"])
def test_where_openpyxl_writes_another_way_the_old_way_is_taken(tmp_path, ways, monkeypatch, what):
    wb = everything()
    if what == "lxml":
        monkeypatch.setattr(openpyxl, "LXML", True)
    elif what == "version":
        monkeypatch.setattr(openpyxl, "__version__", "3.2.0")
    else:
        wb.worksheets[1]._pivots = [object()]
    assert xlrows.why_not(wb)
    if what != "pivot":
        def make(way):
            path = str(tmp_path / f"{way}.xlsx")
            save_workbook(everything(), path, quick=True)
            return [path]
        ways(make, quick=False)


def test_a_fault_in_the_writer_costs_time_never_the_file(tmp_path, monkeypatch):
    noted = []
    monkeypatch.setattr(errorlog, "note_once", lambda where, exc: noted.append(str(exc)))
    good = str(tmp_path / "good.xlsx")
    save_workbook(everything(), good)

    def broken(self, *a):
        raise RuntimeError("made to fail")
    monkeypatch.setattr(xlrows.RowWriter, "whole", broken)
    path = str(tmp_path / "out.xlsx")
    save_workbook(everything(), path, quick=True)
    assert noted == ["made to fail"] and parts(path) == parts(good)


def test_a_stop_while_the_rows_are_written_leaves_no_file(tmp_path):
    from rstools.cancel import Cancelled

    def stop(_done):
        raise Cancelled()
    with pytest.raises(Cancelled):
        save_workbook(everything(), str(tmp_path / "out.xlsx"), progress=stop, quick=True)
    assert not os.listdir(tmp_path)


# ---- the two tasks that make a CWN
BASE = frozenset(range(5))


ONE = (X.Unit("377", "11", "BTN"),)


def _block(hc, time, dest, days=BASE, lines=(), units=ONE, in_id=""):
    return X.Block(X.Content(hc, "S", time, "2", dest, tuple(units), in_id=in_id, lines=tuple(lines)), set(days))


def _tabs(later=False):
    pairs = (X.Unit("377/1", "=12", "BTN", ends="Hove"), X.Unit("377/2", "#N/A", " x "))
    blocks = [_block("1A01", "06.00", "Victoria", lines=AWKWARD), _block("1A03", "07.05" if later else "07.00", "=A1"),
              _block("1A05", "08.00", "Hove & <B>", units=pairs, in_id="1B02"), _block("5A09", "", "", units=())]
    if later:
        blocks[2] = _block("1A07", "08.30", "Three Bridges")
    return [X.Tab("BTN", "Brighton = (BTN)", frozenset(), blocks), X.Tab("ho/v", "", frozenset(), blocks[:2]),
            X.Tab("HO/V", "#N/A", frozenset(), blocks[1:])]


def _write(path, later=False, cover=("Operator", "Carriage Working Notice", "SX May 27", "17/05/27 To 10/12/27")):
    X.write(_tabs(later), BASE, cover, path)
    return path


def test_a_cwn_made_from_the_xml_is_the_same_file_either_way(tmp_path, ways):
    paths = ways(lambda way: [_write(str(tmp_path / f"{way}.xlsx")),
                              _write(str(tmp_path / f"{way} 2.xlsx"), cover=("", "=1", "#N/A", "two\nlines"))])
    wb = load_workbook(paths[0])
    assert wb.sheetnames == ["Cover", "BTN", "ho-v", "HO-V (2)"]
    assert wb["BTN"]["A1"].value == "Brighton = (BTN)" and wb["BTN"].freeze_panes == "A3"


def _planner(path, src, later=False):
    """A CWN with a planner's own things in it: columns of their own (words, times, dates, numbers), a coloured tab, a
    drop-down, a conditional format, notes, merged cells, links, hidden rows, another sheet."""
    _write(src, later)
    wb = load_workbook(src)
    ws = wb["BTN"]
    ws["P2"], ws["Q2"] = "Remarks", "Seen"
    own = [*AWKWARD[:5], 12, 0.25, 1.5, True, datetime.time(4, 5), datetime.datetime(2026, 5, 4, 5, 6)]
    for r, v in enumerate(own, 3):
        ws.cell(r, 16, v if v != "" else None)
        ws.cell(r, 17, datetime.time(6, r))
    ws["P9"].number_format = "hh:mm"
    ws["A3"].hyperlink = "#'ho-v'!A3"
    ws["B3"].comment = Comment("mine", "Planner")
    ws.merge_cells("S3:T4")
    ws["S3"] = "both"
    ws.auto_filter.ref = "A2:O20"
    ws.sheet_properties.tabColor = "FF00FF00"
    ws.conditional_formatting.add("C3:C20", FormulaRule(formula=["$C3>1"], font=Font(b=True)))
    dv = DataValidation(type="list", formula1='"Yes,No"')
    ws.add_data_validation(dv)
    dv.add("D3:D20")
    ws.row_dimensions[5].hidden = True
    ws.row_dimensions[4].height = 31.5
    cover = wb["Cover"]
    cover.merge_cells("A1:B1")
    cover["C2"] = datetime.time(5, 6)
    extra = wb.create_sheet("My notes")
    extra["B2"] = CellRichText("a ", TextBlock(InlineFont(b=True), "bold"))
    wb.save(path)
    return path


@pytest.fixture
def planners(tmp_path):
    return (_planner(str(tmp_path / "may.xlsx"), str(tmp_path / "a.xlsx")),
            _planner(str(tmp_path / "sep.xlsx"), str(tmp_path / "b.xlsx"), later=True))


@pytest.mark.parametrize("given", [{}, {"layout": "separate", "detailed": False},
                                   {"only_changes": True, "whole_row": True}, {"highlight": False}])
def test_cwns_by_period_is_the_same_file_either_way(tmp_path, planners, ways, given):
    may, sep = planners

    def make(way):
        os.makedirs(tmp_path / way)
        return [P.combine(may, [sep], out_dir=str(tmp_path / way), name="o", **given)["path"]]
    path, = ways(make)
    assert "Brighton" in load_workbook(path)["BTN"]["A1"].value


# ---- the comparison's marked copy
@pytest.mark.parametrize("given", [{}, {"only_changed": True, "keep_links": True}, {"output_type": "acwn"},
                                   {"output_type": "highlight"}, {"days": [0], "keep_links": True}])
def test_a_marked_copy_of_a_planners_cwn_is_the_same_file_either_way(tmp_path, planners, ways, given):
    may, sep = planners

    def make(way):
        os.makedirs(tmp_path / way)
        opts = Options()
        opts.original, opts.updated, opts.output_dir, opts.output_name = may, sep, str(tmp_path / way), "o"
        for k, v in given.items():
            setattr(opts, k, v)
        done = engine.run(opts)
        assert done["changes"]
        return [done["cwn"]]
    path, = ways(make)
    ws = load_workbook(path)["BTN"]
    assert ws["P2"].value == "Remarks" and ws.sheet_properties.tabColor is not None
    if not given:
        assert ws["S3"].value == "both" and "My notes" in load_workbook(path).sheetnames
        assert any(c.value == "1A05" and c.font.strike for row in ws.iter_rows() for c in row)     # (put back, struck)


def test_a_report_is_the_same_file_either_way(tmp_path, ways, monkeypatch):
    """Every report saved through timetable.xlstyle.save (the delay, crowding, robustness and timetable checks)."""
    from rstools import made
    from rstools.timetable import xlstyle
    monkeypatch.setattr(made, "text", lambda: "25/12/2026 12:00 by the app")

    def book():
        wb = Workbook()
        ws = wb.active
        ws.title = "Summary"
        ws.append(["Item", "Detail"])
        ws.append(["Trains", 1234])
        ws.append(["Note", AWKWARD[2]])
        rows = wb.create_sheet("Trains & <more>")
        rows.append(["Train", "From", "Mins late", "Share", "When", "Note"])
        for c in rows[1]:
            c.font = Font(bold=True)
            c.fill = PatternFill("solid", fgColor="D9E1F2")
        for n in range(300):
            rows.append([f"1A{n % 100:02d}", "Brighton", n % 7 - 2, n / 300, datetime.datetime(2026, 12, 25, 6, n % 60),
                         AWKWARD[n % len(AWKWARD)]])
            if n % 9 == 0:
                rows.cell(row=n + 2, column=3).fill = PatternFill("solid", fgColor="FFC7CE")
        rows.freeze_panes = "A2"
        rows.auto_filter.ref = "A1:F301"
        rows.column_dimensions["F"].width = 40
        wb.create_sheet("Empty")
        return wb

    def make(way):
        os.makedirs(tmp_path / way)
        out = str(tmp_path / way / "report.xlsx")
        xlstyle.save(book(), out, "A report")
        return [out]
    path, = ways(make)
    assert load_workbook(path)["Trains & <more>"]["C3"].value == -1


# ---- the reorder's copy (5.0.67: it and the date split now write their rows the quick way too)
@pytest.mark.parametrize("given", [{}, {"by_time": True, "merge": True}])
def test_a_reordered_cwn_is_the_same_file_either_way(tmp_path, ways, given):
    import test_compare as C
    from cwn_compare import reorder
    src = str(tmp_path / "multi.xlsx")
    C.make_multi_day(src)

    def make(way):
        os.makedirs(tmp_path / way)
        return [reorder.reorder_cwn(src, out_dir=str(tmp_path / way), name="o", **given)["path"]]
    path, = ways(make)
    assert os.path.basename(path) == "o.xlsx" and "BTN" in load_workbook(path).sheetnames
