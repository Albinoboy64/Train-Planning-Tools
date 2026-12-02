"""The track map's smooth (anti-aliased) lines (rstools.trackmap.raster) and the background warm-up of the kept maps
(engine.warm_up). Made-up tracks only."""
import os
import re
import threading
from types import SimpleNamespace

import pytest

from rstools.trackmap import raster

pytest.importorskip("PIL.ImageDraw")
COLOURS = {"running": "#6E6E80", "siding": "#5DAA45", "points": "#C0504D"}


def _track(kind, *pts):
    return SimpleNamespace(kind=kind, pts=[tuple(p) for p in pts])


def _pixels(ppm: bytes):
    head = re.match(rb"P6 (\d+) (\d+) 255\n", ppm)
    assert head
    w, h = int(head.group(1)), int(head.group(2))
    body = ppm[head.end():]
    assert len(body) == w * h * 3
    return w, h, [tuple(body[i:i + 3]) for i in range(0, len(body), 3)]


def test_symbols_are_left_out_and_platforms_drawn_first():
    got = raster.strokes([_track("running", (0, 0), (100, 0)), _track("running", (5, 5), (8, 7)),     # a signal
                          _track("platform", (10, 10), (12, 12)), _track("siding", (0, 0))])        # one point
    assert [s.kind for s in got] == ["platform", "running"]
    assert got[1].box == (0.0, 0.0, 100.0, 0.0)


def test_a_sloping_line_has_soft_edges_and_a_plain_one_does_not():
    lines = raster.strokes([_track("running", (0, 0), (100, 37))])
    w, h, smooth = _pixels(raster.render(lines, 1.0, 0, 0, 100, 40, COLOURS))
    assert (w, h) == (100, 40)
    _w, _h, hard = _pixels(raster.render(lines, 1.0, 0, 0, 100, 40, COLOURS, fine=1))
    assert len(set(smooth)) > len(set(hard)) + 3        # shades between the line and the white page
    assert len(set(hard)) <= 3


def test_the_picture_follows_the_zoom_and_skips_what_is_out_of_sight():
    lines = raster.strokes([_track("siding", (50, 50), (150, 50))])
    _w, _h, px = _pixels(raster.render(lines, 2.0, 50, 40, 60, 40, COLOURS))      # page (50, 40) at top left
    assert px[20 * 60 + 30] != (255, 255, 255)           # (50, 50) is 20 pixels down at k = 2
    _w, _h, px = _pixels(raster.render(lines, 2.0, 500, 500, 60, 40, COLOURS))
    assert set(px) == {(255, 255, 255)}


def test_a_huge_picture_is_drawn_less_finely_not_refused(monkeypatch):
    monkeypatch.setattr(raster, "MAX_PIXELS", 100 * 100 * 4)
    lines = raster.strokes([_track("running", (0, 0), (100, 100))])
    w, h, _px = _pixels(raster.render(lines, 1.0, 0, 0, 100, 100, COLOURS))
    assert (w, h) == (100, 100)
    assert raster.line_width("running", 0.5) == 2.0 and raster.line_width("running", 40) == 4.0


def test_the_exe_keeps_the_drawing_module():
    with open(os.path.join(os.path.dirname(__file__), "..", "packaging", "TrainPlanningTools.spec"),
              encoding="utf-8") as fh:
        spec = fh.read()
    excluded = spec[spec.index("EXCLUDES = ["):spec.index("]", spec.index("EXCLUDES = ["))]
    assert '"PIL.ImageDraw"' not in excluded


def test_warm_up_reads_every_kept_map_and_stops_when_asked(monkeypatch):
    from rstools.trackmap import engine, pdfmap
    page = pdfmap.MapPage(0, 100, 100, "A 1", [pdfmap.Track("running", [(0, 0), (90, 0)])] * 4,
                          [pdfmap.Label("Brighton", 10, 10, 9)])
    monkeypatch.setattr(pdfmap, "stored_maps", lambda: ["a", "b"])
    read = []
    monkeypatch.setattr(engine, "load_map", lambda n: read.append(n) or [page])
    assert engine.warm_up() == 2 and read == ["a", "b"]
    assert "blob" in page.__dict__ and engine.overview(page) is False
    stop = threading.Event()
    stop.set()
    assert engine.warm_up(stop) == 0


def test_the_maps_small_notes_are_refused_when_far_too_large(tmp_path, monkeypatch):
    from rstools import limits
    from rstools.trackmap import pdfmap
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    os.makedirs(pdfmap.store_dir(), exist_ok=True)
    with open(pdfmap._trim_path("Book"), "w", encoding="utf-8") as fh:
        fh.write('{"keep": [1, 2]}' + " " * 500)
    assert pdfmap.kept_pages("Book") == {1, 2}
    monkeypatch.setattr(limits, "_cache", {**limits.DEFAULTS, "SETTINGS_CSV_MAX_BYTES": 100})
    assert pdfmap.kept_pages("Book") is None               # (planted or damaged: not read, every page kept)


def test_the_trains_bars_are_drawn_smoothly_with_a_see_through_background():
    """When the view is still, the window draws the trains' bars as one picture over the track: smoothed edges,
    see-through elsewhere, a red edge under a bar longer than its road, a dot at a running train's front; written as
    PNG (Tk keeps its transparency; the app is built without Pillow's image formats)."""
    import io

    from PIL import Image
    bars = [raster.Bar(((20.0, 20.0), (80.0, 26.0)), "#1E5AC8", 8.0, edge="#C0504D", edge_width=12.0),
            raster.Bar(((30.0, 60.0), (90.0, 60.0)), "#333333", 10.0, round_ends=True,
                       dot=(90.0, 60.0, 7.0, "#333333", "#FFFFFF"))]
    x0, y0, png = raster.render_bars(bars, 200, 100)
    img = Image.open(io.BytesIO(png))
    assert img.mode == "RGBA" and x0 >= 0 and y0 >= 0
    alpha = list(img.getchannel("A").tobytes())
    assert 0 in alpha and 255 in alpha and any(0 < a < 255 for a in alpha)       # clear, solid and smoothed edges
    r, g, b, a = img.getpixel((round(50 - x0), round(23 - y0)))
    assert a == 255 and b > r                                                    # the bar's own blue
    r, g, b, a = img.getpixel((round(50 - x0), round(23 - y0 - 5)))
    assert a == 255 and r > b                                                    # its red edge just outside it
    assert raster.render_bars([], 200, 100) is None


def test_small_names_are_left_out_when_zoomed_well_out_and_large_ones_never():
    """The window writes small text no smaller than it can be read, so zoomed well out the platforms' and lines'
    names (4.4 pt on the page) would run into each other: they are left out until zoomed in; a station's name
    (9 pt) is written at every zoom, and a name of unknown size always."""
    from rstools.trackmap.pdfmap import legible
    assert legible(4.4, 1.9) and not legible(4.4, 0.8)
    assert legible(9.0, 0.3) and legible(0.0, 0.3)


def test_a_track_drawn_dashed_in_the_book_is_drawn_dashed(tmp_path):
    """The East Midlands book's slow lines and the strip books' sidings are drawn dashed or dotted: the reader notes
    it with the track (Track.dashed) and the map draws it dashed, along its bends."""
    from reportlab.lib.colors import Color
    from reportlab.pdfgen import canvas
    from rstools.trackmap.pdfmap import page_from_dict, read_page_layout
    assert raster.dashes([(0.0, 0.0), (20.0, 0.0), (20.0, 10.0)], 7.0, 4.0) == [
        [(0.0, 0.0), (7.0, 0.0)], [(11.0, 0.0), (18.0, 0.0)], [(20.0, 2.0), (20.0, 9.0)]]
    path = str(tmp_path / "dashed.pdf")
    c = canvas.Canvas(path, pagesize=(842, 595))
    c.setStrokeColor(Color(109 / 255, 110 / 255, 112 / 255))
    c.setLineWidth(1.0)
    for y in range(40, 480, 20):
        c.line(40, y, 800, y)
    c.setDash(6, 3)
    c.line(40, 500, 800, 500)                                   # a line drawn dashed
    c.showPage()
    c.save()
    page = page_from_dict(read_page_layout(path, 0))
    assert [t.dashed for t in page.tracks if abs(t.pts[0][1] - 95) < 1] == [True]
    assert not any(t.dashed for t in page.tracks if abs(t.pts[0][1] - 115) < 1)
    lines = raster.strokes([t for t in page.tracks if abs(t.pts[0][1] - 95) < 1])
    _w, _h, px = _pixels(raster.render(lines, 1.0, 0, 85, 200, 20, COLOURS))
    row = [px[10 * 200 + x] for x in range(40, 200)]
    assert any(p == (255, 255, 255) for p in row) and any(p != (255, 255, 255) for p in row)   # gaps and dashes
