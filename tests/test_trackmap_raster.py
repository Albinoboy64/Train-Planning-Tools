"""The track map's page tracks (rstools.trackmap.raster) and the background warm-up of the kept maps (engine.warm_up).
Made-up tracks only."""
import os
import threading
from types import SimpleNamespace


from rstools.trackmap import raster



def _track(kind, *pts):
    return SimpleNamespace(kind=kind, pts=[tuple(p) for p in pts])


def test_symbols_are_left_out_and_platforms_drawn_first():
    got = raster.strokes([_track("running", (0, 0), (100, 0)), _track("running", (5, 5), (8, 7)),     # a signal
                          _track("platform", (10, 10), (12, 12)), _track("siding", (0, 0))])        # one point
    assert [s.kind for s in got] == ["platform", "running"]
    assert got[1].box == (0.0, 0.0, 100.0, 0.0)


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
    assert lines and lines[0].dashed                           # drawn dashed by the map (tpt_qt/trackmap/scene.py)
