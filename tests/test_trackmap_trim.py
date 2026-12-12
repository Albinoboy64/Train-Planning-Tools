"""Trimming the kept track maps to the pages a timetable's trains use (rstools.trackmap.trim), and bringing every page
back. Synthetic books only."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

pytest.importorskip("reportlab")
pytest.importorskip("pypdfium2")


def make_book(path, pages):
    """A book of pages, each (heading, shift): eight level roads joined by crossovers, shifted down by `shift` (two
    pages with the same shift are drawn the same), with 'Plat n' labels and the heading."""
    from reportlab.lib.colors import Color
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(path, pagesize=(842, 595))
    blue, red = Color(66 / 255, 48 / 255, 146 / 255), Color(199 / 255, 46 / 255, 31 / 255)
    for heading, shift in pages:
        for k in range(8):
            y = 595 - (120 + 40 * k + shift)
            c.setFillColor(blue)
            c.rect(300, y, 400, 0.7, fill=1, stroke=0)
            c.setStrokeColor(red)
            c.setLineWidth(0.72)
            c.line(260, y - 20, 300.3, y)
            c.setFillColor(Color(0, 0, 0))
            c.setFont("Helvetica", 5)
            c.drawString(660, y + 4, f"Plat {k + 1}")
        c.setFont("Helvetica", 12)
        c.drawString(600, 560, heading)
        c.showPage()
    c.save()


@pytest.fixture
def world(tmp_path, monkeypatch):
    import test_berthing as tb
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    trains, diagrams = tb.base_plan()
    (tmp_path / "plan.xml").write_text(tb.xml(trains, diagrams))
    return tmp_path


def test_a_trimmed_map_keeps_its_pages_when_read_again_and_all_come_back(world):
    from rstools.trackmap.pdfmap import import_map, kept_pages, load_map, trim_map, untrim_map
    make_book(str(world / "book.pdf"), [("BRIGHTON", 0), ("ELSEWHERE", 7), ("FARAWAY", 13)])
    name = import_map(str(world / "book.pdf"))
    assert [p.index for p in load_map(name)] == [0, 1, 2]
    assert trim_map(name, {0, 1}) == (2, 1)
    assert kept_pages(name) == {0, 1} and [p.index for p in load_map(name)] == [0, 1]
    import_map(str(world / "book.pdf"))                       # read again (a newer app): still trimmed
    assert [p.index for p in load_map(name)] == [0, 1]
    untrim_map(name)
    assert kept_pages(name) is None and [p.index for p in load_map(name)] == [0, 1, 2]


def test_a_failed_read_when_bringing_pages_back_leaves_the_map_listed_as_trimmed(world, monkeypatch):
    """The trim note was removed before the PDF was read again, so a read that failed left the map trimmed but
    no longer listed as trimmed (audit 4). The note is put back; nothing is left beside it."""
    from rstools.trackmap import pdfmap
    make_book(str(world / "book.pdf"), [("BRIGHTON", 0), ("ELSEWHERE", 7), ("FARAWAY", 13)])
    name = pdfmap.import_map(str(world / "book.pdf"))
    pdfmap.trim_map(name, {0, 1})
    before = sorted(os.listdir(pdfmap.store_dir()))

    def broken(path, name=""):
        assert pdfmap.kept_pages(name) is None                  # (every page is read: the note is set aside)
        raise pdfmap.TrackMapError("could not be read")
    monkeypatch.setattr(pdfmap, "import_map", broken)
    with pytest.raises(pdfmap.TrackMapError):
        pdfmap.untrim_map(name)
    assert pdfmap.kept_pages(name) == {0, 1} and sorted(os.listdir(pdfmap.store_dir())) == before


def test_the_trim_keeps_the_pages_the_trains_use_their_neighbours_and_one_copy(world):
    """BRIGHTON (where the XML's trains call) is drawn the same in two books: one copy is kept (drawn twice in one
    book, its copy is not even read). Page 2 is kept as the next page (trains run off the edge there); page 3 names
    nowhere the trains go and is dropped."""
    from rstools.trackmap.pdfmap import import_map, load_map
    from rstools.trackmap.trim import apply_trim, plan_trim, trimmed_maps, untrim_all
    make_book(str(world / "book.pdf"), [("BRIGHTON", 0), ("ELSEWHERE", 7), ("FARAWAY", 13)])
    make_book(str(world / "other.pdf"), [("BRIGHTON", 0)])
    make_book(str(world / "twice.pdf"), [("BRIGHTON", 0), ("BRIGHTON", 0)])
    name, other = import_map(str(world / "book.pdf")), import_map(str(world / "other.pdf"))
    twice = import_map(str(world / "twice.pdf"))
    assert [p.index for p in load_map(twice)] == [0]
    plan = plan_trim(str(world / "plan.xml"))
    keep = plan.keep[name]
    assert plan.copies == 2 and 1 in keep and 2 not in keep
    assert sum(0 in plan.keep[n] for n in (name, other, twice)) == 1      # one copy of BRIGHTON, in any book
    assert apply_trim(plan) and name in trimmed_maps()
    assert len(load_map(name)) == len(keep)
    assert untrim_all(stop=lambda: True) == ([], []) and name in trimmed_maps()     # stopped: nothing read
    import pytest
    from rstools.trackmap.trim import TrimStopped
    with pytest.raises(TrimStopped):
        plan_trim(str(world / "plan.xml"), stop=lambda: True)
    done, problems = untrim_all()
    assert name in done and not problems and len(load_map(name)) == 3
