"""Q-021 (the owner, 16 Dec 2026): a sheet its writer set no page set-up for prints readably: landscape and one page
wide when it is wider than an A4 page in portrait, its frozen heading rows repeated on every page; a sheet with a
page set-up of its own keeps it; nothing on screen changes."""
import os
import sys
import zipfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import openpyxl  # noqa: E402

from rstools import printfit  # noqa: E402
from rstools.xlsave import save_workbook  # noqa: E402


def _sheet(wb, title, cols, frozen="A3"):
    ws = wb.create_sheet(title)
    for i in range(cols):
        ws.cell(1, i + 1, f"Head {i}")
        ws.column_dimensions[openpyxl.utils.get_column_letter(i + 1)].width = 12
    ws.freeze_panes = frozen
    return ws


def test_wide_and_narrow_sheets_without_a_set_up_print_readably(tmp_path):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    _sheet(wb, "Wide", 12), _sheet(wb, "Narrow", 4)
    own = _sheet(wb, "Own", 12)
    own.page_setup.orientation = "portrait"                 # a planner's own choice
    own.sheet_view.showGridLines = True
    path = str(tmp_path / "out.xlsx")
    save_workbook(wb, path)
    back = openpyxl.load_workbook(path)
    w, n, o = back["Wide"], back["Narrow"], back["Own"]
    assert w.page_setup.orientation == "landscape" and w.sheet_properties.pageSetUpPr.fitToPage
    assert (w.page_setup.fitToWidth, w.page_setup.fitToHeight) == (1, 0) and w.print_title_rows == "$1:$2"
    assert w.sheet_view.showGridLines is not False                  # (the screen as it was)
    assert n.page_setup.orientation is None and n.print_title_rows == "$1:$2"
    assert o.page_setup.orientation == "portrait" and not o.print_title_rows


def test_a_write_only_sheet_is_set_up_before_its_first_row(tmp_path):
    wb = openpyxl.Workbook(write_only=True)
    ws = wb.create_sheet("Wide")
    for i in range(12):
        ws.column_dimensions[openpyxl.utils.get_column_letter(i + 1)].width = 12
    ws.freeze_panes = "A2"
    printfit.fit(ws)
    ws.append([f"Head {i}" for i in range(12)])
    path = str(tmp_path / "wo.xlsx")
    wb.save(path)
    back = openpyxl.load_workbook(path)["Wide"]
    assert back.page_setup.orientation == "landscape" and back.sheet_properties.pageSetUpPr.fitToPage
    assert back.print_title_rows == "$1:$1"


def test_the_stats_pack_differences_repeat_their_heading_row(tmp_path):
    from rstools.statspack.compare import write_differences
    from rstools.statspack.xlsxw import Workbook
    wb = Workbook()
    write_differences(wb, [], "Stats pack differences", summary=[("Trains", 1, 2, 1)])
    path = str(tmp_path / "d.xlsx")
    wb.save(path)
    with zipfile.ZipFile(path) as z:
        book = z.read("xl/workbook.xml").decode()
    assert "_xlnm.Print_Titles" in book and "!$5:$5" in book


def test_a_summary_sheet_goes_first_and_is_the_one_open(tmp_path):
    from rstools import summarysheet
    wb = openpyxl.Workbook()
    wb.active.title = "Results"
    wb.active.sheet_view.tabSelected = True
    summarysheet.add(wb, "What was checked", ["Timetable: plan.xml.", "", "Found: 2 trains."])
    path = str(tmp_path / "s.xlsx")
    save_workbook(wb, path)
    back = openpyxl.load_workbook(path)
    assert back.sheetnames == ["Summary", "Results"] and back.active.title == "Summary"
    assert [r[0] for r in back["Summary"].iter_rows(values_only=True)] == [
        "What was checked", "Timetable: plan.xml.", "Found: 2 trains."]
    assert not back["Results"].sheet_view.tabSelected


def test_the_stats_pack_writer_puts_its_summary_in_front(tmp_path):
    from rstools.statspack.output import XlsxSink
    from rstools.statspack.stats import Row, Table
    sink = XlsxSink()
    sink.table("Glossary", "Glossary", Table("Glossary", [Row(["today", "inputs"])]))
    sink.wb.print_rows[0] = (1, 2)
    sink.summary("What was read", ["Days: Mon."])
    assert [n for n, _x in sink.wb.sheets] == ["Summary", "Glossary"]
    assert 0 not in sink.wb.print_rows and sink.wb.print_rows[1] == (1, 2)    # the Glossary's moved with it


def test_the_platform_workings_print_as_they_did(tmp_path):
    """(The owner's choice: the platform workings are left alone.)"""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    _sheet(wb, "Brighton", 12)
    path = str(tmp_path / "w.xlsx")
    save_workbook(wb, path, trim="data", fit=False)
    back = openpyxl.load_workbook(path)["Brighton"]
    assert back.page_setup.orientation is None and not back.print_title_rows
    import inspect
    from cwn_compare import workings_berthing
    assert "fit=False" in inspect.getsource(workings_berthing)
