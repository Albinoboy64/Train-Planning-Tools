"""Files with one home in the app recognised by their content (rstools/filekind.py, stage 10): crew prints and
compendiums go to Settings > Crew rules, a Section 4 PDF to Timing Tools; the rest stay with the page shown.
Made-up files only (CLAUDE.md)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import filekind  # noqa: E402


def test_each_file_goes_to_its_home(tmp_path):
    pytest.importorskip("reportlab")
    import test_crew_pdfbook as pdfbook
    import test_crew_prints as made
    import test_timetable as tt
    crew_print = made.docx(tmp_path / "Dec 26 drivers.docx", made.TLGN)
    book = made.compendium_docx(tmp_path / "book.docx", made.BOOK)
    gn = pdfbook.draw_book(tmp_path / "GN.pdf")              # (its first page does not name a compendium)
    s4 = tmp_path / "s4.pdf"
    tt.write_s4_pdf(str(s4), [])
    letter = made.docx(tmp_path / "letter.docx", ["Dear planner"])
    cwn = tmp_path / "cwn.xlsx"
    cwn.write_bytes(b"not read here")
    assert [filekind.kind(str(p)) for p in (crew_print, book, gn, s4, letter, cwn)] == [
        "crew_print", "compendium", "", "section4", "", ""]
    paths = [str(p) for p in (cwn, crew_print, s4, book, letter)]
    on_stock = filekind.sort(paths, "stock")
    assert (on_stock.page, on_stock.crew_prints, on_stock.compendiums, on_stock.timing) == (
        [str(cwn), str(letter)], [str(crew_print)], [str(book)], [str(s4)])
    assert filekind.sort(paths, "timing").timing == [] and str(s4) in filekind.sort(paths, "timing").page
    assert not filekind.sort([str(cwn), str(tmp_path / "gone.docx")], "stock").elsewhere


def test_a_pdf_compendium_is_known_by_its_first_page(tmp_path):
    pytest.importorskip("reportlab")
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(tmp_path / "gn.pdf"))
    c.drawString(60, 780, "Train Planning Compendium")
    c.showPage()
    c.save()
    assert filekind.kind(str(tmp_path / "gn.pdf")) == "compendium"
