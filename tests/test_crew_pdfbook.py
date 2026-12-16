"""A crew diagram compendium given only as PDF (rstools/crew/pdfbook.py): its walking times tables read from a
drawn page, through the compendium reader. Made-up pages only (CLAUDE.md)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
pytest.importorskip("reportlab")
pytest.importorskip("pypdfium2")

from rstools.crew import compendium  # noqa: E402

COLS = (40, 140, 260, 380, 430, 560)        # column edges: Location, From, To, Mins, Remarks
ROWS = [  # (location lines, from, to, mins); rules between rows except where noted
    (["Xtown"], "SOP Point", "All Platforms", "7"),
    ([], "SOP Point", "Taxi Point", "3"),
    (["Ytown", "Carriage Sidings"], "Any Road", "Platform 2", "12"),     # (a name on two lines, one cell)
    ([], "Any Road", "Taxi Point", "15"),
]


def draw_book(path, rows=ROWS, table=True):
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=(595, 842))
    c.setFont("Helvetica-Bold", 14)
    c.drawString(60, 780, "Appendix D: Walking Times")
    if table:
        c.setFont("Helvetica-Bold", 11)
        y = 740
        for x, word in zip((60, 170, 290, 390, 450), ("Location", "From", "To", "Mins", "Remarks")):
            c.drawString(x, y, word)
        c.line(COLS[0], y - 6, COLS[-1], y - 6)
        c.setFont("Helvetica", 10)
        y -= 22
        for names, a, b, mins in rows:
            for k, name in enumerate(names):
                c.drawString(50, y - 12 * k, name)
            c.drawString(150, y, a)
            c.drawString(270, y, b)
            c.drawString(395, y, mins)
            height = 12 * max(1, len(names)) + 6
            c.line(COLS[0], y - height + 10, COLS[-1], y - height + 10)
            y -= height
        c.setFont("Helvetica-Bold", 14)
        c.drawString(60, y - 30, "Appendix E: Something Else")
        c.setFont("Helvetica", 10)
        c.drawString(150, y - 60, "Not a walk")
        c.drawString(395, y - 60, "9")
    c.showPage()
    c.save()
    return str(path)


def test_the_walking_times_of_a_pdf_compendium(tmp_path):
    got = compendium.read(draw_book(tmp_path / "GN compendium.pdf"))
    assert list(got) == ["walking"]
    assert [(r["From"], r["To"], r["Minutes"], r["Source"]) for r in got["walking"]] == [
        ("Xtown SOP Point", "Xtown All Platforms", "7", "GN compendium.pdf"),
        ("Xtown SOP Point", "Xtown Taxi Point", "3", "GN compendium.pdf"),
        ("Ytown Carriage Sidings Any Road", "Ytown Carriage Sidings Platform 2", "12", "GN compendium.pdf"),
        ("Ytown Carriage Sidings Any Road", "Ytown Carriage Sidings Taxi Point", "15", "GN compendium.pdf")]


def test_a_pdf_with_no_walking_times_says_so(tmp_path):
    with pytest.raises(compendium.CompendiumError, match="save the compendium as Word"):
        compendium.read(draw_book(tmp_path / "other.pdf", table=False))
    bad = tmp_path / "bad.pdf"
    bad.write_bytes(b"not a pdf")
    with pytest.raises(compendium.CompendiumError, match="could not be opened as a PDF"):
        compendium.read(str(bad))
