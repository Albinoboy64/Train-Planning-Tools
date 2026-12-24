"""UXR-8: every Excel report says when it was made and by which version, in one form (rstools.made); what is not a
report (CWNs, station working books, berthing charts, the trackers' own sheets) does not. Synthetic inputs only."""
import datetime
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import openpyxl
import pytest

from cwn_compare import __version__

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEXT = r"\d\d/\d\d/\d{4} \d\d:\d\d by Train Planning Tools " + re.escape(__version__)


def made_lines(path):
    """(sheet, cell) of each Made line: 'Made: ...' in a cell, or a row 'Made' | '...'. A stats pack's Glossary
    counts by its Created (version)."""
    got = []
    for ws in openpyxl.load_workbook(path).worksheets:
        for row in ws.iter_rows():
            for c in row:
                if not isinstance(c.value, str):
                    continue
                beside = str(ws.cell(c.row, c.column + 1).value)
                if re.search(rf"(^|\n)Made: {TEXT}$", c.value) or c.value == "Made" and re.fullmatch(TEXT, beside) \
                        or c.value == "Created (version)":
                    got.append((ws.title, c.coordinate))
    return got


def test_every_report_has_one_made_line_and_nothing_else_does(tmp_path, monkeypatch):
    from test_outputs import every_output
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    kinds = {"report": 0, "other": 0}
    for path in every_output(str(tmp_path)):
        tabs = openpyxl.load_workbook(path, read_only=True).sheetnames
        # a CWN, a reordered CWN, a station working book and a berthing chart
        other = "Cover" in tabs or any(t.startswith("Alpha") for t in tabs) or (
            "_CWNCompareData" in tabs or os.path.basename(path).startswith("multi")
            or "Brighton" in tabs)
        kinds["other" if other else "report"] += 1
        assert len(made_lines(path)) == (0 if other else 1), (os.path.basename(path), tabs)
    assert kinds["report"] >= 10 and kinds["other"] >= 3, kinds


# the modules that save a workbook themselves, and why each needs no line of its own. Every other report saves through
# xlstyle.save, which adds the line.
SAVES_ITSELF = {
    "rstools/timetable/xlstyle.py": "save adds the line", "rstools/xlsave.py": "the writer itself",
    "rstools/timetable/tovr.py": "the changes sheet adds it; the tracker is read back",
    "rstools/associations/tracker.py": "a tracker; its Summary has the line (associations.engine)",
    "cwn_compare/report.py": "in its Summary", "cwn_compare/workings_check.py": "in its Platform Checks note",
    "rstools/berthing/writer.py": "a berthing chart", "rstools/stationbook.py": "a station working book",
    "cwn_compare/engine.py": "a CWN", "cwn_compare/reorder.py": "a CWN", "cwn_compare/datesplit.py": "a CWN",
    "cwn_compare/fromxml.py": "a CWN", "cwn_compare/periods.py": "a CWN",
    "rstools/trackmap/engine.py": "the map's coverage list adds it",
    "cwn_compare/other_trains.py": "platform workings", "cwn_compare/workings_berthing.py": "platform workings",
}


def test_a_new_writer_of_workbooks_is_checked_for_its_made_line():
    found = set()
    for top in ("rstools", "cwn_compare"):
        for base, _dirs, names in os.walk(os.path.join(ROOT, top)):
            for name in names:
                if name.endswith(".py"):
                    path = os.path.join(base, name)
                    with open(path, encoding="utf-8") as fh:
                        if re.search(r"\b(save_workbook|save_written)\(", fh.read()):
                            found.add(os.path.relpath(path, ROOT).replace("\\", "/"))
    assert found == set(SAVES_ITSELF), "a new writer: give its report a Made line (rstools.made), or say why not here"


@pytest.mark.parametrize("tabs, where", [
    (["Results", "Summary"], ("Summary", "A3")),              # a one-column Summary: a line like its own
    (["Results", "Notes"], ("Notes", "A3")),
    (["With note", "Other"], ("With note", "A2")),            # under the note, above the table
    (["Results", "Other"], ("Results", "A4")),                # nowhere better: clear of the table
])
def test_where_the_line_goes(tmp_path, tabs, where):
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    wb = new_workbook()
    for tab in tabs:
        if tab in ("Summary", "Notes"):
            add_sheet(wb, tab, ["Lines"], [["A line."]], [60])
        else:
            add_sheet(wb, tab, ["A", "B"], [["x", 1]], [20, 20], heading="Heading" if tab == "With note" else "",
                      note="How to read it." if tab == "With note" else "")
    path = str(tmp_path / "r.xlsx")
    save(wb, path, "Report")
    assert made_lines(path) == [where]


@pytest.mark.parametrize("names, where", [(["Capacity", "Notes"], ("Notes", "A4")),
                                          (["Summary Mon", "Routes Mon"], ("Summary Mon", "A2"))])
def test_a_unit_report_with_no_summary(tmp_path, names, where):
    from rstools.statspack.output import XlsxSink
    from rstools.statspack.units import Report
    sink = XlsxSink()
    sink.reports([Report(n, n, ["Note"], [["A row."]]) for n in names])
    path = str(tmp_path / "u.xlsx")
    sink.save(path)
    assert made_lines(path) == [where]


def test_two_runs_at_other_times_and_versions_have_the_same_fingerprint(tmp_path, monkeypatch):
    """(The samples check would fail each day otherwise; Word and PDF copies too.)"""
    import cwn_compare
    from rstools import made
    from rstools.docexport import Section, write_document
    from rstools.outputread import fingerprint, masker
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save

    def files(folder, when, version):
        class Clock(datetime.datetime):
            @classmethod
            def now(cls, tz=None):
                return when
        monkeypatch.setattr(made.datetime, "datetime", Clock)
        monkeypatch.setattr(cwn_compare, "__version__", version)
        os.makedirs(folder)
        wb = new_workbook()
        add_sheet(wb, "Summary", ["Item", "Detail"], [["Trains", 3]], [20, 60])
        out = [os.path.join(folder, f"r.{ext}") for ext in ("xlsx", "docx", "pdf")]
        save(wb, out[0], "Report")
        for path in out[1:]:
            write_document(path, "Report", [Section("Trains", ["Train"], [["1A01"]])])
        return [fingerprint(p, masker(when.date(), version, folder)) for p in out]
    real = datetime.datetime
    first = files(str(tmp_path / "a"), real(2026, 12, 24, 9, 5), "5.0.34")
    assert first == files(str(tmp_path / "b"), real(2027, 1, 3, 23, 59), "5.1.0")


def test_word_and_pdf_copies_name_the_version(tmp_path):
    from rstools.docexport import Section, write_document
    from rstools.outputread import read_output
    for ext in ("docx", "pdf"):
        path = str(tmp_path / f"r.{ext}")
        write_document(path, "Report", [Section("Trains", ["Train"], [["1A01"]])])
        text = "\n".join(x for lines in read_output(path, lambda t: t).values() for x in lines)
        assert re.search(f"Created {TEXT}", text), text
