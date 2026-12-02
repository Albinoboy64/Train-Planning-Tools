"""One synthetic book in each drawing family's style, read end to end (pdfmap.import_map): the family is found from
its pages, a rule of that family is used, and no page uses a rule its family leaves out - so a change made for one
book cannot quietly change another's. Synthetic drawings only (CLAUDE.md)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

pytest.importorskip("reportlab")
pytest.importorskip("pypdfium2")

GREY = (109, 110, 112)
GREEN = (99, 188, 70)


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    return tmp_path


def _pdf(path, draw):
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(str(path), pagesize=(842, 595))
    draw(c)
    c.showPage()
    c.save()
    return str(path)


def _rgb(c, rgb, fill=False):
    from reportlab.lib.colors import Color
    colour = Color(*(v / 255 for v in rgb))
    (c.setFillColor if fill else c.setStrokeColor)(colour)


def _read(path):
    import gzip
    import json

    from rstools.trackmap import pdfmap
    name = pdfmap.import_map(path, progress=lambda _f: None)
    with gzip.open(os.path.join(pdfmap.store_dir(), name + ".json.gz"), "rt", encoding="utf-8") as fh:
        raw = json.load(fh)
    family = raw[pdfmap.FAMILY]
    allowed = pdfmap.book_rules(family, path)
    for p in raw["pages"]:
        assert set(p.get(pdfmap.RULES) or {}) <= allowed, (family, p.get(pdfmap.RULES))
    assert raw[pdfmap.FAMILY_FORMAT_KEY] == pdfmap.FAMILY_FORMAT[family]
    return family, raw["pages"][0], pdfmap.load_map(name)[0]


def test_a_thin_line_book(store):
    """The Sussex and Kent books' style: thin lines in the known colours; a bridge's green mark across two lines is
    not a siding (bridge_marks)."""
    def draw(c):
        _rgb(c, GREY)
        c.setLineWidth(1.0)
        for y in range(40, 480, 20):
            c.line(40, y, 800, y)
        _rgb(c, GREEN)
        p = c.beginPath()
        p.moveTo(646, 428)
        p.lineTo(650, 432)
        p.lineTo(650, 468)
        p.lineTo(646, 472)
        c.drawPath(p, stroke=1, fill=0)
    family, raw, page = _read(_pdf(store / "Thin book.pdf", draw))
    assert family == "thin lines" and raw["rules"].get("bridge_marks") == 1
    assert not any(t.kind == "siding" for t in page.tracks)


def test_a_strip_book(store):
    """The East Midlands and LNE books' style: thick coloured lines; a line shown only as its thin red dash-dot line
    between two coloured stretches is filled in (red_dash_dot)."""
    def draw(c):
        _rgb(c, (0, 0, 255))
        c.setLineWidth(2.0)
        for y in (300, 330, 360):
            c.line(40, 595 - y, 800, 595 - y)
        c.line(40, 595 - 200, 300, 595 - 200)
        c.line(400, 595 - 200, 800, 595 - 200)
        _rgb(c, (238, 29, 35))
        c.setLineWidth(1.0)
        c.setDash([5, 1, 1, 1, 1, 1])
        c.line(40, 595 - 200, 800, 595 - 200)
    family, raw, page = _read(_pdf(store / "Strip book.pdf", draw))
    assert family == "strip" and raw["rules"].get("red_dash_dot") == 1
    assert any(t.kind == "running" and {round(t.pts[0][0]), round(t.pts[-1][0])} == {300, 400} for t in page.tracks)


def test_a_line_band_book(store):
    """The Wessex book's style: running lines drawn as thin filled blue bands among stroked sidings (line_bands)."""
    def draw(c):
        _rgb(c, (0, 120, 190), fill=True)
        for y in (200, 230, 260, 290):
            c.rect(40, 595 - y, 760, 1.3, fill=1, stroke=0)
        _rgb(c, GREEN)
        c.setLineWidth(0.72)
        for y in (320, 340, 360):
            c.line(300, 595 - y, 700, 595 - y)
    family, raw, page = _read(_pdf(store / "Band book.pdf", draw))
    assert family == "line bands" and raw["rules"].get("line_bands") == 1
    assert sum(1 for t in page.tracks if t.kind == "running") == 4


def test_a_track_band_book(store):
    """The WCML book's style: tracks drawn as filled bands coloured by track circuit, its plain lines as thin black
    bands (black_bands) and its platforms as red blocks."""
    def draw(c):
        _rgb(c, (0, 160, 0), fill=True)
        for k in range(6):
            c.rect(40 + 120 * k, 595 - 200, 110, 2, fill=1, stroke=0)
            c.rect(40 + 120 * k, 595 - 260, 110, 2, fill=1, stroke=0)
        _rgb(c, (0, 0, 0), fill=True)
        c.rect(40, 595 - 330, 760, 2, fill=1, stroke=0)          # a plain line, drawn black
        _rgb(c, (255, 0, 0), fill=True)
        c.rect(300, 595 - 230, 200, 12, fill=1, stroke=0)         # a platform
    family, raw, page = _read(_pdf(store / "Track band book.pdf", draw))
    assert family == "track bands" and raw["rules"].get("black_bands") == 1
    assert any(t.kind == "running" and t.length > 700 for t in page.tracks)
    assert any(t.kind == "platform" for t in page.tracks)
