"""The track map's network: trains follow the drawn track between stations more often - route bands not taken for
lines, a timing point with no platform put on the platform a train can reach, strips of a page joined by their
connector letters, lines drawn broken where they cross others joined across, and bands carrying on a drawn line
(Havant). Synthetic pages only."""
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.trackmap.pdfmap import Label, MapPage, Track  # noqa: E402


def _thin_page(path, band):
    """A page in thin KINDS lines (the Sussex book), with a wide translucent route band over one of them; or, with
    no thin lines, a strip book's page whose track is drawn in thick coloured strokes."""
    from reportlab.lib.colors import Color
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(path, pagesize=(842, 595))
    if band == "thin":
        c.setLineWidth(1.5)
        c.setStrokeColor(Color(90 / 255, 92 / 255, 93 / 255))
        for i in range(24):
            c.line(60, 595 - 100 - 15 * i, 780, 595 - 100 - 15 * i)
    c.setLineWidth(8.0)
    c.setStrokeColor(Color(132 / 255, 137 / 255, 195 / 255))
    c.line(60, 595 - 500, 780, 595 - 500)
    c.showPage()
    c.save()


def test_a_wide_route_band_over_a_thin_line_page_is_not_a_line(tmp_path):
    """Sussex 5's blue-grey band marking a route (8 pt wide) was read as a running line down its middle, and a
    train's timing point was put on it, off the real lines; a strip book's thick coloured track is still read."""
    import pytest
    pytest.importorskip("reportlab")
    pytest.importorskip("pypdfium2")
    from rstools.trackmap.pdfmap import read_page_layout
    path = str(tmp_path / "band.pdf")
    _thin_page(path, "thin")
    got = read_page_layout(path, 0)
    assert not any(abs(t["pts"][0][1] - 500) < 2 for t in got["tracks"] if t["kind"] == "running")
    path = str(tmp_path / "strip.pdf")
    _thin_page(path, "strip")
    got = read_page_layout(path, 0)
    assert any(abs(t["pts"][0][1] - 500) < 2 for t in got["tracks"] if t["kind"] == "running")


def _point(loc, name, plat="", line=""):
    return SimpleNamespace(loc=loc, name=name, plat=plat, line=line, time=0, first=0)


def test_a_timing_point_with_no_platform_is_on_the_platform_the_train_runs_through():
    """Thornton Heath (Sussex 7): half a VPT's timing points give no platform. The point was put on the line nearest
    the station's name (the down slow, platform 1) while the train ran on the up slow (platform 2), so the train had
    no way along the track; now it is on whichever of the station's platforms the train runs to and on from."""
    from rstools.trackmap.running import Places, TrackGraph, locate
    down, up = Track("running", [(0.0, 200.0), (800.0, 200.0)]), Track("running", [(0.0, 240.0), (800.0, 240.0)])
    labels = [Label("NORBURY", 100, 150, 9), Label("P1", 100, 195, 5), Label("P2", 100, 245, 5),
              Label("THORNTON HEATH", 400, 170, 9), Label("P1", 400, 195, 5), Label("P2", 400, 245, 5),
              Label("SELHURST", 700, 150, 9), Label("P1", 700, 195, 5), Label("P2", 700, 245, 5)]
    page = MapPage(13, 842, 595, "Sussex 7", [down, up], labels)
    places = Places(page, TrackGraph(page))
    assert places.where("THTH", "Thornton Heath")[1] == 200.0              # by its name alone: the nearer line
    assert {round(p[1]) for p in places.options("THTH", "Thornton Heath")} == {200, 240}
    route = SimpleNamespace(points=[_point("SELHRST", "Selhurst", "2"), _point("THTH", "Thornton Heath"),
                                    _point("NORBURY", "Norbury", "2")])
    spots = places.route_points(route)
    assert [round(p[1]) for p in spots] == [240, 240, 240]
    assert places.route_points(route) is spots                             # worked out once per train

    def where(t):
        return SimpleNamespace(state="between", index=0, next=1) if t else None
    route.where = where
    route.points[0].time, route.points[1].first = 0, 100
    run = locate(route, 50, places)
    assert run is not None and abs(run.front[1] - 240) < 0.5 and 400 < run.front[0] < 700


def _strips():
    """Two strips of one page: the top strip's line runs off at 'A' on the right, the next strip's line starts at
    'A' on the left."""
    top, low = Track("running", [(60.0, 100.0), (700.0, 100.0)]), Track("running", [(80.0, 400.0), (780.0, 400.0)])
    return [top, low], [Label("A", 725, 100, 8.7), Label("A", 55, 400, 8.7)]


def test_the_strips_of_a_page_are_joined_by_their_connector_letters():
    """Waddon and West Croydon, Pulborough and Billingshurst: a page drawn in strips joins them by a letter written
    where one leaves off and again where the next starts. A train runs on from one strip to the next; it is never
    drawn across the page between them."""
    from rstools.trackmap.running import TrackGraph, _pieces
    tracks, labels = _strips()
    g = TrackGraph(MapPage(0, 842, 595, "S", tracks, labels))
    way = g._run((200.0, 100.0), (600.0, 400.0))
    assert way and way[0] == (200.0, 100.0) and way[-1] == (600.0, 400.0)
    pieces = _pieces(way, g)
    assert len(pieces) == 2 and all(len({round(p[1]) for p in piece}) == 1 for piece in pieces)
    back = g._run((600.0, 400.0), (100.0, 100.0))                          # and back the other way
    assert back and [len(p) > 1 for p in _pieces(back, g)] == [True, True]
    lone = TrackGraph(MapPage(0, 842, 595, "S", tracks, labels[:1] + [Label("B", 55, 400, 8.7)]))
    assert not lone._run((200.0, 100.0), (600.0, 400.0))                   # no pair: not joined


def _bundle(n):
    """n lines coming down (bent, as Peckham Rye's South London lines), stopping 5 pt short of two lines they
    cross, and the line beyond them that they meet."""
    tracks = [Track("running", [(0.0, 300.0), (800.0, 300.0)]), Track("running", [(0.0, 321.0), (800.0, 321.0)]),
              Track("running", [(300.0, 327.0), (800.0, 327.0)])]
    for i in range(n):
        x = 400.0 + 30 * i
        tracks.append(Track("running", [(x - 60, 150.0), (x, 220.0), (x, 295.0)]))
    return tracks


def test_lines_drawn_broken_where_they_cross_others_are_joined_across():
    """Kent 57: the South London lines stop just short of the Catford Loop lines and carry on beyond them; joined to
    the line beyond when two or more are broken across the same line (a lone end by a line is more often a
    symbol), and never for a short or straight line (a signal's post, a bridge's side)."""
    from rstools.trackmap.running import TrackGraph
    g = TrackGraph(MapPage(0, 842, 595, "K", _bundle(2), []))
    assert g._run((340.0, 150.0), (700.0, 327.0))
    g = TrackGraph(MapPage(0, 842, 595, "K", _bundle(1), []))
    assert not g._run((340.0, 150.0), (700.0, 327.0))
    straight = _bundle(0) + [Track("running", [(x, 200.0), (x, 295.0)]) for x in (400.0, 430.0)]
    g = TrackGraph(MapPage(0, 842, 595, "K", straight, []))
    assert not g._run((400.0, 200.0), (700.0, 327.0))


def test_a_band_carrying_on_a_drawn_line_is_a_line_on_a_page_of_stroked_lines():
    """Havant (Wessex 49): its Up Main through platform 1 is drawn as thin grey bands between stroked grey curves,
    on a page whose stroked lines outweigh its bands (so its bands are not read as lines). A band with each end at a
    drawn line's end, or one so and the other at the page's side, is a line; one along the side or joining
    nothing is not."""
    from rstools.trackmap.pdfmap import _band_links
    curves = [{"kind": "running", "pts": [(141.6, 337.6), (179.1, 316.9)]},
              {"kind": "running", "pts": [(302.6, 337.6), (265.1, 316.9)]},
              {"kind": "running", "pts": [(349.5, 337.6), (390.5, 312.7)]}]
    bands = [{"kind": "running", "pts": [(26.9, 337.5), (144.3, 337.5)]},       # page side to a curve
             {"kind": "running", "pts": [(301.7, 337.5), (351.1, 337.5)]},      # curve to curve
             {"kind": "running", "pts": [(2.0, 471.0), (2.0, 594.0)]},          # the page's side
             {"kind": "running", "pts": [(500.0, 200.0), (600.0, 200.0)]}]      # joining nothing
    tracks = list(curves)
    _band_links(tracks, bands, 842.0)
    added = [t["pts"] for t in tracks[len(curves):]]
    assert added == [bands[0]["pts"], bands[1]["pts"]]


def test_a_lines_last_short_stroke_carries_it_on():
    """Victoria (Kent 1): crossovers 224 and 222A are drawn as chains of strokes whose last (9.5 and 7.3 pt) is
    shorter than a track, so they stopped short of the lines they join and platforms 16-19 had no way to the
    carriage sidings. A short stroke starting at a line's end and keeping about its direction carries it on; one
    turning away, or not touching the end, does not."""
    from rstools.trackmap.pdfmap import _carry_strokes
    tracks = [{"kind": "running", "pts": [(249.1, 434.2), (377.3, 363.2)]},
              {"kind": "running", "pts": [(337.7, 387.6), (370.4, 377.2)]}]
    dashes = [[(377.3, 363.2), (386.5, 360.8)], [(370.3, 377.2), (376.8, 373.9)],
              [(249.1, 434.2), (249.1, 444.0)],                  # turning away (an arrow's stem)
              [(390.0, 360.0), (398.0, 358.0)]]                  # not at an end
    _carry_strokes(tracks, dashes)
    assert tracks[0]["pts"][-1] == (386.5, 360.8) and tracks[1]["pts"][-1] == (376.8, 373.9)
    assert tracks[0]["pts"][0] == (249.1, 434.2) and len(dashes) == 2
