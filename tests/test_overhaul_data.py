"""Fixes from the UI overhaul's data review: Excel times past 24:00 read by the one time-cell reader everywhere, the
Section 4 / TPR PDFs highlighted in a helper process within the PDF limits, an update's files put on the disk before
they take the app's name, the berthing XML parsed once while it is unchanged, and the right plural in a reorder
note. Synthetic data only."""
import datetime as dt
import os
import sys
from types import SimpleNamespace as NS

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------------------- times past 24:00 ([h]:mm cells)
def test_a_train_list_time_past_midnight_in_an_h_mm_cell_reads_as_the_clock_time():
    """openpyxl reads a 24:30 cell formatted [h]:mm as a timedelta; the train list showed '1 day, 0:30:00' and so
    marked an unchanged time as changed."""
    from rstools.timetable.trainlist import _text
    assert _text(dt.timedelta(days=1, seconds=1800), True) == "0030"
    assert _text(dt.timedelta(hours=6, minutes=34, seconds=30), True) == "0634½"
    # what was read the same before is read the same now
    assert _text(1 + 1 / 48, True) == "0030" and _text(0.25, True) == "0600" and _text(5.0, True) == "5"
    assert _text(dt.time(6, 34, 30), False) == "0634½" and _text(dt.datetime(1899, 12, 30, 6, 5), False) == "0605"
    assert _text(dt.datetime(2026, 1, 2, 3, 4), False) == "02/01/2026 03:04" and _text("0634a", True) == "0634a"


def test_two_train_lists_with_a_time_past_midnight_as_h_mm_and_as_text_are_the_same(tmp_path):
    import openpyxl
    from rstools.timetable.trainlist import compare_train_lists, read_train_list
    paths = []
    for n, dep in ((1, dt.timedelta(days=1, minutes=30)), (2, "00:30")):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Headcode", "UID", "Days", "Origin", "Origin Dep", "Destination"])
        ws.append(["1A00", "C10000", "SX", "Brighton", dep, "Bedford"])
        if isinstance(dep, dt.timedelta):
            ws["E2"].number_format = "[h]:mm"
        paths.append(str(tmp_path / f"l{n}.xlsx"))
        wb.save(paths[-1])
    a, b = (read_train_list(p) for p in paths)
    assert a.rows[0][4] == "0030"
    assert compare_train_lists(a, b).changes == []


def test_the_associations_tracker_reads_an_h_mm_time_past_midnight():
    from rstools.associations.tracker import _time
    assert _time(dt.timedelta(days=1, minutes=30)) == "00.30"
    assert _time(dt.datetime(1899, 12, 31, 0, 30)) == "00.30"            # 1.02 formatted hh:mm
    assert _time(dt.time(6, 34, 40)) == "06.34" and _time(5.37) == "05.37" and _time(1510) == "15.10"


def test_the_station_books_day_time_is_the_six_hour_rule():
    """stationbook's sort time for a through train used its own copy of the six-hour rule; it is clock.roll_on's."""
    from rstools.stationbook import Builder
    day = 86400
    for diag_dep, dep in ((23 * 3600, 30 * 60), (day + 3600, 2 * 3600), (6 * 3600, 5 * 3600), (8 * 3600, 3600),
                          (12 * 3600, 6 * 3600), (12 * 3600, 6 * 3600 - 1)):
        units = [(NS(moves=[NS(dep=diag_dep)]), 0, False)]
        t = diag_dep // day * day + dep % day
        assert Builder._day_time(dep, units) == (t + day if t < diag_dep - 6 * 3600 else t), (diag_dep, dep)


# ------------------------------------------------------------------------- PDFs highlighted in a helper process
def _blank_pdf(path, pages):
    from pypdf import PdfWriter
    w = PdfWriter()
    for _i in range(pages):
        w.add_blank_page(612, 792)
    with open(path, "wb") as fh:
        w.write(fh)


def _comparison(src):
    from rstools.timetable.doccompare import CHANGED
    item = NS(status=CHANGED, label="100.1 MID WEEK", changes=[("Windows", "0140", "0110")], fields=[],
              refs_a=[], refs_b=[(src, 1, (50.0, 50.0, 200.0, 70.0))])
    return NS(items=[item], first=[], second=[src])


def test_the_pdfs_are_highlighted_in_a_helper_process_within_the_pdf_limits(tmp_path, monkeypatch):
    """The planner's Section 4 / TPR PDFs were opened and copied with pypdf in the job thread; they are parsed in a
    helper process (rstools.isolate), held to the PDF page limit."""
    import pypdf
    from rstools import isolate, limits
    from rstools.timetable import pdfmark
    src = str(tmp_path / "s4.pdf")
    _blank_pdf(src, 2)
    called = []
    real = isolate.run

    def run(fn, *args, **kw):
        called.append(fn)
        return real(fn, *args, **kw)
    monkeypatch.setattr(isolate, "run", run)
    out_dir = tmp_path / "out"
    out_dir.mkdir()
    said: list = []
    made = pdfmark.highlight_pdfs(_comparison(src), str(out_dir), said.append)
    assert called == [pdfmark._annotate]
    assert [os.path.basename(p) for p in made] == ["s4 \u2013 highlighted.pdf"]
    notes = [str(a.get_object()["/Contents"]) for pg in pypdf.PdfReader(made[0]).pages for a in pg.get("/Annots", [])]
    assert notes == ["Changed – 100.1 MID WEEK. Windows: 0140 -> 0110"]
    # a PDF with more pages than the limit is refused in the helper, and nothing is saved
    monkeypatch.setattr(limits, "_cache", {**limits.DEFAULTS, "PDF_MAX_PAGES": 1})
    later = tmp_path / "later"
    later.mkdir()
    said.clear()
    assert pdfmark.highlight_pdfs(_comparison(src), str(later), said.append) == []
    assert any(m.startswith("Warning: could not highlight s4.pdf") and "pages" in m for m in said), said
    assert os.listdir(later) == []


# ------------------------------------------------------------------------- an update's files on the disk first
def test_an_updates_files_are_flushed_to_the_disk_before_they_are_put_in_place(tmp_path, monkeypatch):
    """install.unpack wrote the new version without fsync and the swap renamed it into place: a power cut just
    after could leave empty DLLs. Each file is on the disk, whole, before unpack returns."""
    import test_install
    from rstools import install
    z = tmp_path / "rel.zip"
    z.write_bytes(test_install.app_zip())
    import threading
    synced = []
    real = os.fsync
    me = threading.get_ident()

    def fsync(fd):                     # (only this thread's: os.fsync is the whole process's, and a helper thread
        if threading.get_ident() == me:    # another test left running may save a file meanwhile)
            synced.append(os.fstat(fd).st_size)
        return real(fd)
    monkeypatch.setattr(install.os, "fsync", fsync)
    dest = install.unpack(str(z), str(tmp_path / install.STAGING))
    sizes = sorted(os.path.getsize(os.path.join(root, n)) for root, _d, names in os.walk(dest) for n in names)
    assert sorted(synced) == sizes and sizes                  # every file, with all of its bytes


# ------------------------------------------------------------------------- the berthing XML parsed once
def test_the_berthing_xml_is_parsed_once_while_it_is_unchanged(tmp_path, monkeypatch):
    import test_berthing as tb
    from rstools import attune_xml
    from rstools.berthing.xmlread import read_xml
    path = tmp_path / "plan.xml"
    path.write_text(tb.xml(*tb.base_plan()))
    parsed = []
    real = attune_xml.records

    def records(p, *a, **k):
        parsed.append(p)
        return real(p, *a, **k)
    monkeypatch.setattr(attune_xml, "records", records)
    first = read_xml(str(path))
    assert read_xml(str(path)) is first and len(parsed) == 1
    other = read_xml(str(path), 1)                              # another source: its own diagrams, no new parse
    assert len(parsed) == 1 and {d.source for d in other.diagrams} == {1}
    assert {d.source for d in first.diagrams} == {0} and other.trains is first.trains
    path.write_text(path.read_text() + "\n<!-- edited -->\n")
    st = os.stat(path)
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 10_000_000_000))
    again = read_xml(str(path))
    assert len(parsed) == 2 and again is not first


# ------------------------------------------------------------------------- words
def test_a_reorder_note_counts_rows_with_the_right_plural():
    from cwn_compare.reorder import TIMINGS, MergeRules, difference
    one, two = NS(units=[], rows=[{"v": ["x"]}]), NS(units=[], rows=[{"v": ["x"]}, {"v": ["y"]}])
    assert difference(one, two, {}, MergeRules()) == (TIMINGS, "1 row (units and notes) vs 2")
    assert difference(two, one, {}, MergeRules()) == (TIMINGS, "2 rows (units and notes) vs 1")


@pytest.mark.parametrize("rel", ["cwn_compare/days.py", "cwn_compare/engine.py"])
def test_tracebacks_are_written_through_errorlog(rel):
    """CLAUDE.md: traceback is loaded only by errorlog.format_exc()."""
    with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        text = fh.read()
    assert "import traceback" not in text and "errorlog.format_exc()" in text
