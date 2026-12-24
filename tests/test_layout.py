"""How the Excel outputs are laid out: frozen headings, filters (totals left out), landscape printing with the
headings repeated on every page, the shared heading colour, and real Excel times in stats packs."""
import os
import sys

import openpyxl

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def test_stats_pack_tabs(tmp_path):
    from rstools.statspack import compare, xlsxw
    from rstools.statspack.stats import Clock, Dur, Row, Table
    wb = xlsxw.Workbook()
    t = Table("Diagram Summary", [Row(["A1", Clock(90000), Dur(3600)], "body"),
                                  Row(["A2", Clock(3600), Dur(-60)], "body"),
                                  Row(["Total", None, Dur(7200)], "total")])
    xlsxw.render_table(wb, "Diagram Summary", "Diagram Summary", t)
    xlsxw.render_report(wb, "Report", "Report", ["Unit", "Miles"], [["1", 2], ["Total", 2]], ["body", "total"])
    path = str(tmp_path / "pack.xlsx")
    wb.save(path)
    book = openpyxl.load_workbook(path)
    ws = book["Diagram Summary"]
    assert ws.freeze_panes == "A3" and ws.auto_filter.ref == "A2:C4"           # the total row is not filtered
    assert ws.page_setup.orientation == "landscape" and ws.print_title_rows == "$1:$2"
    assert ws["B3"].number_format == "[h]:mm:ss" and abs(ws["B3"].value.total_seconds() - 90000) < 1
    assert ws["C4"].value == "-0:01:00"                                        # a negative time stays text
    assert book["Report"].auto_filter.ref == "A2:B3"
    read = dict(compare.read_pack(path))["Diagram Summary"]
    assert read.rows[0].cells[1] == 90000 and isinstance(read.rows[0].cells[1], xlsxw.Clock)
    assert isinstance(read.rows[0].cells[2], xlsxw.Dur)


def test_a_report_tabs_note_starts_at_the_left_and_wraps_across_the_table(tmp_path):
    """The note was centred on the first, narrow column with no wrap, so its start was lost."""
    from rstools.statspack import xlsxw
    note = ("Passenger trains of Monday by headcode group. Standard hour: the average hour from 10:00 to 16:00; peak "
            "extra: trains in the peak beyond that rate, each train counted when half way through its journey.")
    wb = xlsxw.Workbook()
    xlsxw.render_report(wb, "Monday", "Monday", ["Group", "Trains", "Miles"], [["1A", 2, 30], ["1B", 2, 31]],
                        note=note, made="Made today")
    xlsxw.render_report(wb, "One", "One", ["Words"], [["1A"]], note="Short.")
    path = str(tmp_path / "report.xlsx")
    wb.save(path)
    book = openpyxl.load_workbook(path)
    ws = book["Monday"]
    cell = ws["A3"]
    assert cell.value == note and cell.alignment.horizontal == "left" and cell.alignment.wrap_text
    assert [str(r) for r in ws.merged_cells.ranges] == ["A3:C3"]
    across = sum(ws.column_dimensions[c].width for c in "ABC" if c in ws.column_dimensions) or 30
    assert ws.row_dimensions[3].height >= 17 * len(note) / max(across, 30)          # tall enough to show it all
    assert ws.freeze_panes == "A5" and ws.auto_filter.ref == "A4:C6" and ws.print_title_rows == "$1:$4"
    one = book["One"]
    assert not one.merged_cells.ranges and one["A2"].value == "Short." and one["A2"].alignment.horizontal == "left"


def test_cwn_change_report(tmp_path):
    from cwn_compare.compare import Change
    from cwn_compare.report import write_report
    from rstools.timetable.xlstyle import HEAD_FILL
    changes = [Change("TIME", "VIC", "Victoria", "k", "1A01", "time", "main", old="05.00", new="05.05",
                      description="Time changed from 05.00 to 05.05")]
    path = str(tmp_path / "r.xlsx")
    write_report(path, changes, [{"round": 1, "colour": "FFFF00", "original": "a", "updated": "b"}], {})
    book = openpyxl.load_workbook(path)
    for name in ("All Changes", "Changes by Train", "New and Cancelled Trains"):
        ws = book[name]
        assert ws.freeze_panes == "A2" and ws.auto_filter.ref and ws.page_setup.orientation == "landscape"
        assert ws.print_title_rows == "$1:$1" and not ws.sheet_view.showGridLines
        assert ws["A1"].fill.fgColor.rgb == HEAD_FILL
    assert book["Summary"].page_setup.orientation == "landscape"


def test_shared_result_sheets(tmp_path):
    from rstools.timetable.xlstyle import add_sheet, new_workbook
    wb = new_workbook()
    ws = add_sheet(wb, "Results", ["A", "B"], [[1, 2], [3, 4]], [10, 10], bold_last=True)
    assert ws.freeze_panes == "A2" and ws.auto_filter.ref == "A1:B2" and ws.print_title_rows == "$1:$1"



def test_audit5_hover_notes_lose_control_characters(tmp_path):
    """RW-9: a hover note holding a control character from an input still gives a valid workbook."""
    import zipfile
    import xml.etree.ElementTree as ET
    from rstools.timetable.xlstyle import hover_note, new_workbook
    from rstools.xlsave import save_workbook
    wb = new_workbook()
    ws = wb.create_sheet("S")
    ws["A1"] = "x"
    ws["A1"].comment = hover_note("Brighton\x01 22:28\x0b\nP2")
    path = str(tmp_path / "note.xlsx")
    save_workbook(wb, path)
    with zipfile.ZipFile(path) as z:
        part = next(n for n in z.namelist() if n.startswith("xl/comments") and n.endswith(".xml"))
        ET.fromstring(z.read(part))
    assert ws["A1"].comment.text == "Brighton 22:28\nP2"


def test_the_word_change_reports_long_tables_are_cut_into_short_ones(tmp_path):
    """A real report has one table of over 40,000 rows, which took minutes to open: up to 500 rows each, the heading
    row and the column widths the same in every one, and every row there once."""
    import re
    import zipfile

    from cwn_compare.compare import Change
    from cwn_compare.report import write_report
    changes = [Change("TIME", "vic", "VIC", "b", f"1A{n:04d}XX", "arr", "main", old="1000", new="1001", sort_time=n)
               for n in range(1001)]
    path = str(tmp_path / "r.docx")
    write_report(path, changes, [{"round": 1, "colour": "FFFF00", "original": "a", "updated": "b"}], {})
    with zipfile.ZipFile(path) as z:
        body = z.read("word/document.xml").decode("utf-8")
    assert "</w:tbl><w:tbl>" not in body                                   # (Word joins two tables that touch)
    part = body[body.index("All Changes"):body.index("Changes by Train")]
    tables = re.findall(r"<w:tbl>.*?</w:tbl>", part, re.S)
    assert [t.count("<w:tr>") for t in tables] == [501, 501, 2]
    assert len({t[:t.index("</w:tr>")] for t in tables}) == 1 and all(t.count("<w:tblHeader/>") == 1 for t in tables)
    assert [int(n) for n in re.findall(r">1A(\d{4})XX<", part)] == list(range(1001))
