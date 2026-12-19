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


def _edge_page(labels=(), title="Sussex 25", index=31):
    """A station on one line across the page, with the books' pointers at each end ('To / Preston Park / See 24')."""
    line = Track("running", [(60.0, 300.0), (780.0, 300.0)])
    pointer = [Label("To", 810, 270, 4.4), Label("Preston Park", 810, 280, 4.4), Label("See 24", 810, 293, 4.5),
               Label("VTB1", 792, 290, 4.4),                       # a line's code beside it: not a pointer
               Label("To", 30, 270, 4.4), Label("Hove", 30, 280, 4.4), Label("See 75", 30, 293, 4.5)]
    return MapPage(index, 842, 595, title, [line], [Label("BRIGHTON", 400, 200, 9), Label("Plat 1", 400, 295, 4.4)]
                   + pointer + list(labels))


def _route(*stops):
    from rstools.trackmap.route import Point, Route
    pts = [Point(loc, name, arr, dep, plat) for loc, name, arr, dep, plat in stops]
    return Route("1A23XX", "", "", {0}, pts)


def test_a_train_is_drawn_running_off_the_page_towards_its_next_stop_and_on_from_its_last():
    """Victoria, Brighton...: a train whose next timing point is on another page is drawn running from its platform
    along the line to the page's edge the pointer ('To / Preston Park / See 24') names, for up to EDGE_TIME
    seconds; one arriving runs in from the edge its last point lies beyond. A line's code box beside a pointer
    ('VTB1') is not one."""
    from rstools.trackmap.running import EDGE_TIME, Places, TrackGraph, locate
    page = _edge_page()
    places = Places(page, TrackGraph(page))
    assert sorted(sorted(e.names)[0] for e in places.exits()) == ["hove", "preston park"]
    out = _route(("BRGHTN", "Brighton", None, 8 * 3600, "1"), ("PRST", "Preston Park", 8 * 3600 + 240, None, ""))
    run = locate(out, 8 * 3600 + 60, places)
    assert run is not None and run.moving and 400 < run.front[0] < 780 and run.front[1] == 300.0
    assert run.to == "Preston Park"
    assert locate(out, 8 * 3600 + EDGE_TIME + 10, places) is None          # off the page by then
    back = _route(("HOVE", "Hove", None, 9 * 3600, ""), ("BRGHTN", "Brighton", 9 * 3600 + 300, None, "1"))
    run = locate(back, 9 * 3600 + 240, places)
    assert run is not None and 60 < run.front[0] < 400                     # in from Hove's side
    assert locate(back, 9 * 3600 + 60, places) is None                      # not yet on the page
    assert places.touches(out) and places.touches(back)


def test_a_train_passing_over_the_page_is_drawn_between_the_two_edges():
    """A train with no timing point on the page whose points either side lie beyond two of its exits (Clapham
    Junction's page between Pouparts Jn and Battersea Pier Jn) is drawn passing over the page."""
    from rstools.trackmap.running import Places, TrackGraph, locate
    page = _edge_page()
    places = Places(page, TrackGraph(page))
    passing = _route(("HOVE", "Hove", None, 10 * 3600, ""), ("PRST", "Preston Park", 10 * 3600 + 600, None, ""))
    assert places.touches(passing)
    run = locate(passing, 10 * 3600 + 300, places)
    assert run is not None and run.moving and 60 < run.front[0] < 780
    far = _route(("LEWES", "Lewes", None, 10 * 3600, ""), ("FALMER", "Falmer", 10 * 3600 + 600, None, ""))
    assert not places.touches(far) and locate(far, 10 * 3600 + 300, places) is None


def test_a_strip_books_train_runs_off_the_side_its_next_page_lies_beyond():
    """The strip books (EM, LNE) have no pointers: lines run off the page's sides, and the next timing point's page
    in the book says which side (a later page: the right)."""
    from rstools.trackmap.running import Places, TrackGraph, locate
    line = Track("running", [(40.0, 300.0), (800.0, 300.0)])
    page = MapPage(31, 842, 595, "", [line], [Label("62011 : BEDFDM", 400, 33, 3), Label("Platform 1", 400, 295, 4)])
    page.codes["BEDFDM"] = (400.0, 33.0)
    later = MapPage(32, 842, 595, "", [], [Label("62008 : BEDFDN", 300, 33, 3)])
    later.codes["BEDFDN"] = (300.0, 33.0)
    places = Places(page, TrackGraph(page), book=[MapPage(30, 842, 595, "", [], []), page, later])
    assert sorted(e.side for e in places.exits()) == ["L", "R"]
    north = _route(("BEDFDM", "Bedford", None, 7 * 3600, "1"), ("BEDFDN", "Bedford North Jn", 7 * 3600 + 120, None, ""))
    run = locate(north, 7 * 3600 + 60, places)
    assert run is not None and run.front[0] > 400                           # towards the right-hand side


def test_a_timing_point_with_no_platform_is_on_the_line_the_train_is_booked_on():
    """Pouparts Jn (Sussex 3): a junction is named once beside four lines; a train from the VPT booked on the Down
    Slow passes it on the Down Slow (the line the page names so), not the line nearest the junction's name."""
    from rstools.trackmap.route import Point, Route
    from rstools.trackmap.running import Places, TrackGraph, locate
    fast = Track("running", [(0.0, 200.0), (800.0, 200.0)])
    slow = Track("running", [(0.0, 230.0), (800.0, 230.0)])
    over = [Track("points", [(250.0, 230.0), (290.0, 200.0)]), Track("points", [(500.0, 200.0), (540.0, 230.0)])]
    page = MapPage(9, 842, 595, "Sussex 3", [fast, slow] + over,                # (either line joins both stations)
                   [Label("DOWN FAST", 600, 195, 4.5), Label("DOWN SLOW", 600, 225, 4.5),
                    Label("Pouparts Jn", 400, 190, 7), Label("BATTERSEA PARK", 100, 150, 9),
                    Label("Plat 1", 100, 235, 4.4), Label("WANDSWORTH ROAD", 750, 150, 9),
                    Label("Plat 1", 750, 235, 4.4)])
    places = Places(page, TrackGraph(page))
    pts = [Point("BATTSPK", "Battersea Park", None, 0, "1", line="DBS"),
           Point("POUPJN", "Pouparts Jn", None, 120, "", stops=False, line="DBS"),
           Point("WANDRD", "Wandsworth Road", 240, None, "1")]
    route = Route("2B04XX", "", "", {0}, pts)
    assert [round(p[1]) for p in places.route_points(route)] == [230, 230, 230]
    run = locate(route, 60, places)
    assert run is not None and run.front[1] == 230.0


def test_a_red_platform_box_with_an_arrowhead_after_it_is_a_platform_not_a_line():
    """Epsom (Sussex 35): its platform box is drawn in red with an arrowhead drawn on after it closes; read as points
    it joined the lines and Epsom's timing point sat on its edge. A box closing on itself with a small tail is a
    platform (the tail left off); a red line that does not close is not."""
    from rstools.trackmap.pdfmap import tidy_tracks
    box = Track("points", [(445.3, 242.8), (445.3, 227.4), (393.7, 227.4), (393.7, 242.8), (445.3, 242.8),
                           (448.3, 243.8), (456.0, 245.7), (448.3, 247.6)])
    line = Track("running", [(300.0, 251.0), (600.0, 251.0)])
    got = tidy_tracks([box, line])
    plats = [t for t in got if t.kind == "platform"]
    assert len(plats) == 1 and plats[0].pts[-1] == (445.3, 242.8) and not any(t.kind == "points" for t in got)


def test_a_band_drawn_as_two_triangles_is_one_straight_line():
    """Streatham (Sussex 6): a line drawn as a thin filled shape of two triangles (its outline not closing on its
    first point) is the line between its two farthest points, not its outline there and back."""
    from rstools.trackmap.pdfmap import _spine
    shape = [(65.7, 290.3), (65.7, 291.6), (248.8, 290.3), (65.7, 290.3), (65.7, 291.6), (248.8, 291.6),
             (248.8, 290.3), (65.7, 291.6)]
    got = _spine(shape)
    assert len(got) == 2 and {round(p[0], 1) for p in got} == {65.7, 248.8}
    wide = [(0.0, 0.0), (50.0, 30.0), (100.0, 0.0), (0.0, 5.0)]
    assert _spine(wide) == wide                                 # not thin: as it was


def test_a_line_broken_straight_across_a_crossing_or_through_a_named_tunnel_is_joined():
    """Two running-line ends facing each other on one straight line are joined when a drawn line crosses between
    them (Streatham, Sussex 6) or a label names a tunnel there (Limpsfield Tunnel, Sussex 56, its letters read out
    of order); not two ends merely facing each other across an empty gap, nor ends off line."""
    from rstools.trackmap.running import TrackGraph
    west, east = Track("running", [(60.0, 305.0), (379.0, 305.0)]), Track("running", [(415.0, 305.0), (780.0, 305.0)])
    tunnel = TrackGraph(MapPage(0, 842, 595, "S", [west, east], [Label("Limpsfield unnel T", 393, 358, 4)]))
    assert tunnel._run((100.0, 305.0), (700.0, 305.0))
    crossing = Track("running", [(397.0, 200.0), (397.0, 400.0)])
    assert TrackGraph(MapPage(0, 842, 595, "S", [west, east, crossing], []))._run((100.0, 305.0), (700.0, 305.0))
    assert not TrackGraph(MapPage(0, 842, 595, "S", [west, east], []))._run((100.0, 305.0), (700.0, 305.0))
    off = Track("running", [(415.0, 310.0), (780.0, 310.0)])
    assert not TrackGraph(MapPage(0, 842, 595, "S", [west, off], [Label("Tunnel", 393, 340, 4)]))._run(
        (100.0, 305.0), (700.0, 310.0))


def test_a_junction_is_its_own_place_and_has_no_platforms():
    """'Streatham North Jn' is not part of Streatham station: it is placed by its own labels, on any line near
    them (a junction named beside several lines), never on the station's platforms."""
    from rstools.trackmap.route import Point
    from rstools.trackmap.running import Places, TrackGraph, places_of
    pts = [Point("STRHAM", "Streatham", None, 0, "1"), Point("STRENJN", "Streatham North Jn", None, 60, "")]
    assert places_of(pts) == {"STRHAM": "Streatham", "STRENJN": "Streatham North Jn"}
    lines = [Track("running", [(0.0, 100.0 + 25 * i), (800.0, 100.0 + 25 * i)]) for i in range(4)]
    page = MapPage(12, 842, 595, "Sussex 6", lines, [Label("STREATHAM", 230, 40, 9), Label("Plat 1", 200, 95, 4),
                                                     Label("Streatham North Jn", 500, 90, 7),
                                                     Label("(Slows)", 500, 80, 7)])
    places = Places(page, TrackGraph(page), places=places_of(pts))
    got = {round(p[1]) for p in places.options("STRENJN", "Streatham North Jn")}
    assert got == {100, 125, 150, 175}                       # each line within reach of its name
    assert all(round(p[0]) == 500 for p in places.options("STRENJN", "Streatham North Jn"))


def _two_line_page():
    """Two running lines, Alpha's platforms on the left and Beta's on the right, no crossover between them."""
    from rstools.trackmap.pdfmap import Label, MapPage, Track
    tracks = [Track("running", [(50.0, 100.0), (750.0, 100.0)]), Track("running", [(50.0, 140.0), (750.0, 140.0)])]
    labels = [Label("ALPHA", 120, 60, 9), Label("Plat 1", 120, 94), Label("Plat 2", 120, 146),
              Label("BETA", 560, 40, 9), Label("Plat 1", 560, 94), Label("Plat 2", 560, 146)]
    return MapPage(5, 842, 595, "", tracks, labels)


def _stop_route(points):
    from rstools.trackmap.route import Point, Route
    return Route("2T58XX", "k", "p", {0}, [Point(loc, name, t, t, plat) for loc, name, t, plat in points])


def test_a_stop_with_no_platform_is_on_the_platform_of_the_line_its_train_runs_in_on():
    """West Worthing, Polegate, Newhaven Harbour: the XML gives no platform. The train stays on the running line of
    its direction: the platform it can run to from its timing point before (and on to its point after); with no
    way to tell (no point either side drawn), none is guessed."""
    from rstools.trackmap.direction import _best_platform
    from rstools.trackmap.running import Places, TrackGraph
    page = _two_line_page()
    graph = TrackGraph(page)
    places = Places(page, graph, {}, {}, [])
    beta = [(graph.snap((560.0, 94.0))[2], "1"), (graph.snap((560.0, 146.0))[2], "2")]
    down = _stop_route([("ALPHA", "Alpha", 100, "2"), ("BETA", "Beta", 400, "")])
    assert _best_platform(places, down, 1, beta) == "2"
    up = _stop_route([("ALPHA", "Alpha", 100, "1"), ("BETA", "Beta", 400, "")])
    assert _best_platform(places, up, 1, beta) == "1"
    alone = _stop_route([("GAMMA", "Gamma", 100, ""), ("BETA", "Beta", 400, "")])
    assert _best_platform(places, alone, 1, beta) == ""


def test_only_a_stations_own_platforms_are_chosen_by_direction():
    from rstools.trackmap.direction import chosen_by_direction
    page = _two_line_page()
    assert chosen_by_direction(page, "Beta", "BETA", "Beta")
    assert not chosen_by_direction(page, "Beta", "BETACS", "Beta Carriage Sidings")    # a siding of it
    assert not chosen_by_direction(page, "Beta Jn", "BETAJN", "Beta Jn")                # a junction


def test_the_timing_point_nearest_a_stands_time_is_used_across_midnight():
    """TEST-53: a route calling twice at the station: the call nearest the stand's time is taken, an arrival for a
    unit arriving and a departure for one leaving, counting a call just after midnight as near one just before."""
    from rstools.trackmap.direction import _point_of
    from rstools.trackmap.route import Point, Route
    route = Route("2T58XX", "k", "p", {0}, [Point("BETA", "Beta", 280, 300, ""), Point("ALPHA", "Alpha", 900, 900),
                                            Point("BETA", "Beta", 49_000, 50_000, "")])
    assert _point_of(route, "BETA", 290, True) == 0
    assert _point_of(route, "BETA", 49_100, True) == 2
    assert _point_of(route, "BETA", 86_350, False) == 0            # 00:05 the next day is 23:59's neighbour
    assert _point_of(route, "GAMMA", 300, True) is None


def _stand(loc, plat="", arrived="", leaves="", start=3600, end=7200, passing=False):
    from rstools.trackmap.occupancy import Stand
    return Stand("BI1", "377/4", loc, plat, start, end, arrived, leaves, ("BI1",), passing=passing)


def test_units_with_no_platform_are_put_on_the_platform_of_their_trains_direction(monkeypatch):
    """TEST-53: by_direction gives a unit standing at Beta (no platform in the XML) the platform its train ran in
    on, or for a unit there from the start of the day the one its train leaves from; a unit with a platform, one
    passing through, one at a place with fewer than two drawn platforms and one whose train is not in the XML are
    left as they are."""
    from rstools.trackmap import direction, route as route_mod
    page = _two_line_page()
    routes = {"2T58": [_stop_route([("ALPHA", "Alpha", 100, "2"), ("BETA", "Beta", 3600, "")])],
              "2T59": [_stop_route([("BETA", "Beta", 7200, ""), ("ALPHA", "Alpha", 7600, "1")])]}
    monkeypatch.setattr(route_mod, "routes_for",
                        lambda _xml, headcode, _day=None, near=None: routes.get(headcode[:4], []))
    came = _stand("BETA", arrived="2T58")
    from_start = _stand("BETA", leaves="2T59", start=0)
    has_plat = _stand("BETA", plat="1", arrived="2T58")
    passing = _stand("BETA", arrived="2T58", passing=True)
    unknown = _stand("BETA", arrived="9Z99")
    elsewhere = _stand("GAMMA", arrived="2T58")
    stands = [came, from_start, has_plat, passing, unknown, elsewhere]
    names = {"ALPHA": "Alpha", "BETA": "Beta", "GAMMA": "Gamma"}
    assert direction.by_direction(page, "Sussex", "plan.xml", 0, stands, "Beta", names) == 2
    assert (came.plat, from_start.plat) == ("2", "1")
    assert (has_plat.plat, passing.plat, unknown.plat, elsewhere.plat) == ("1", "", "", "")
    assert direction.by_direction(page, "Sussex", "", 0, [_stand("BETA", arrived="2T58")], "Beta", names) == 0


def test_a_place_no_map_draws_is_marked_beside_the_places_its_trains_run_between():
    """Stewarts Lane Jn: no page draws it. Its trains call at Battersea Pier Jn and Stewarts Lane depot either side
    (neighbours); a page drawing two of them marks it halfway along the way between; a page drawing one, at the
    track by a pointer writing its own words ('To Stewarts Lane Depot'); a page drawing none, not at all."""
    from types import SimpleNamespace as NS

    from rstools.trackmap.offmap import mark, markers, neighbours
    from rstools.trackmap.pdfmap import Label, MapPage, Track
    calls = [NS(loc=x) for x in ("BATRSPJ", "STWTJN", "STWTTMD")]
    xml = NS(trains={"a": NS(calls=calls), "b": NS(calls=list(reversed(calls)))},
             locations={"BATRSPJ": "Battersea Pier Jn", "STWTJN": "Stewarts Lane Jn",
                        "STWTTMD": "Stewarts Lane T&RSMD"})
    near = neighbours(xml, ["STWTJN"])
    assert {n for n, _nm in near["STWTJN"]} == {"BATRSPJ", "STWTTMD"}
    line = [Track("running", [(50.0, 300.0), (750.0, 300.0)])]
    both = MapPage(1, 842, 595, "", line, [Label("Battersea Pier Jn", 150, 292, 6),
                                           Label("Stewarts Lane T&RSMD", 650, 292, 6)])
    got = mark(both, "", "STWTJN", "Stewarts Lane Jn", near["STWTJN"])
    assert got is not None and got[0] == 2 and abs(got[1][0] - 400) < 2 and abs(got[1][1] - 300) < 1
    road = markers(both, "", [("STWTJN", "")], {"STWTJN": "Stewarts Lane Jn"}, near)[("STWTJN", "")]
    assert road.depot and road.label == "Stewarts Lane Jn (off the map)"
    one = MapPage(2, 842, 595, "", line + [Track("running", [(600.0, 60.0), (700.0, 60.0)])],
                  [Label("Battersea Pier Jn", 150, 292, 6), Label("To", 655, 30, 6),
                   Label("Stewarts Lane Depot", 655, 40, 6), Label("See 79", 655, 50, 6)])
    got = mark(one, "", "STWTJN", "Stewarts Lane Jn", near["STWTJN"])
    assert got is not None and got[0] == 1 and abs(got[1][1] - 60) < 1
    none = MapPage(3, 842, 595, "", line, [Label("Elsewhere", 150, 292, 6)])
    assert mark(none, "", "STWTJN", "Stewarts Lane Jn", near["STWTJN"]) is None


def test_a_main_line_broken_where_several_lines_cross_it_carries_on():
    """Streatham's Up Brighton Slow (Sussex 6) is drawn broken for 115 pt where the spurs and the Portsmouth lines
    cross it, with a crossing's green symbols touching both ends: joined across. Not across a gap only one line
    crosses, nor between lines that do not face each other on one straight line."""
    from rstools.trackmap.pdfmap import MapPage, Track
    from rstools.trackmap.running import TrackGraph
    slow = [Track("running", [(66.0, 291.0), (249.0, 291.0)]), Track("running", [(364.0, 291.0), (779.0, 291.0)])]
    crossing = [Track("running", [(250.0 + 30 * i, 150.0), (300.0 + 30 * i, 450.0)]) for i in range(3)]
    g = TrackGraph(MapPage(12, 842, 595, "", slow + crossing, []))
    assert g._search((100.0, 291.0), (700.0, 291.0), 2000) and g._run((100.0, 291.0), (700.0, 291.0), 2000)
    g = TrackGraph(MapPage(12, 842, 595, "", slow + crossing[:1], []))
    assert not g._run((100.0, 291.0), (700.0, 291.0), 2000)
    offset = [slow[0], Track("running", [(364.0, 300.0), (779.0, 300.0)])]
    g = TrackGraph(MapPage(12, 842, 595, "", offset + crossing, []))
    assert not g._run((100.0, 291.0), (700.0, 300.0), 2000)


def test_a_line_drawn_broken_for_a_short_way_carries_on():
    """Sussex 90's lines under the Tramlink bridge (17 pt, nothing crossing), lines broken by a signal or a label
    drawn on them: joined, up to 2.5 pt off one line. Not across a longer bare gap, nor between short stubs."""
    from rstools.trackmap.pdfmap import MapPage, Track
    from rstools.trackmap.running import TrackGraph
    up = [Track("running", [(250.0, 388.0), (620.0, 388.0)]), Track("running", [(637.0, 390.0), (714.0, 390.0)])]
    g = TrackGraph(MapPage(96, 842, 595, "", up, []))
    assert g._run((300.0, 388.0), (700.0, 390.0), 2000)
    far = [up[0], Track("running", [(660.0, 388.0), (760.0, 388.0)])]
    assert not TrackGraph(MapPage(96, 842, 595, "", far, []))._run((300.0, 388.0), (700.0, 388.0), 2000)
    stubs = [Track("running", [(250.0, 388.0), (280.0, 388.0)]), Track("running", [(295.0, 388.0), (325.0, 388.0)])]
    assert not TrackGraph(MapPage(96, 842, 595, "", stubs, []))._run((260.0, 388.0), (320.0, 388.0), 2000)


def test_a_large_connector_letter_joins_both_lines_of_a_strip():
    """Sussex 90's circled 'A' (10 pt): of the two lines at each end, one is within CONNECT (40 pt) of the letter,
    the other further. Where the larger reach (by the letter's size) pairs more of the lines, both are joined."""
    from rstools.trackmap.pdfmap import Label, MapPage, Track
    from rstools.trackmap.running import TrackGraph
    top = [Track("running", [(62.0, 147.0), (400.0, 147.0)]), Track("running", [(63.0, 168.0), (400.0, 168.0)])]
    low = [Track("running", [(400.0, 388.0), (714.0, 388.0)]), Track("running", [(400.0, 409.0), (709.0, 409.0)])]
    page = MapPage(96, 842, 595, "", top + low, [Label("A", 47.7, 117.8, 10.4), Label("A", 751.9, 396.0, 9.8)])
    g = TrackGraph(page)
    assert len(g.jumps) == 4                       # two ends each side, each joined to its pair


def test_line_ends_a_few_points_apart_facing_each_other_are_one_line():
    """A line broken by a symbol drawn on it (an arrowhead, a signal, points): two loose ends facing each other
    within 12 pt join; a curve meeting a straight piece (the Down Epsom line on Wessex 78: 7 pt, 40 degrees) within
    8 pt. Ends side by side, or pointing away, do not."""
    from rstools.trackmap.pdfmap import MapPage, Track
    from rstools.trackmap.running import TrackGraph

    def joined(tracks, a, b):
        return bool(TrackGraph(MapPage(1, 842, 595, "", tracks, []))._run(a, b, 2000))
    straight = [Track("running", [(100.0, 200.0), (300.0, 200.0)]), Track("running", [(310.0, 200.0), (500.0, 200.0)])]
    assert joined(straight, (150.0, 200.0), (450.0, 200.0))
    bent = [Track("running", [(325.0, 188.0), (453.0, 186.3)]),
            Track("running", [(460.4, 186.7), (467.0, 192.0), (553.0, 295.0)])]
    assert joined(bent, (350.0, 187.7), (540.0, 279.4))
    apart = [Track("running", [(100.0, 200.0), (300.0, 200.0)]), Track("running", [(300.0, 220.0), (500.0, 220.0)])]
    assert not joined(apart, (150.0, 200.0), (450.0, 220.0))


def test_a_long_level_band_carrying_on_a_line_is_that_line():
    """Sussex 90 draws West Croydon's Up Wallington as a stroke to x 460, then as a filled band to the 'NFE' box
    80 pt short of the page's side: the band is the line (so the Up Bay's crossover reaches it). A short band from a
    line's end that stops in mid-page, or a long one touching no line, is not."""
    from rstools.trackmap.pdfmap import _band_links
    tracks = [{"kind": "running", "pts": [(60.0, 147.0), (460.0, 147.0)]}]
    bands = [{"kind": "running", "pts": [(460.0, 147.0), (762.0, 147.0)]},
             {"kind": "running", "pts": [(60.0, 300.0), (300.0, 300.0)]}]
    _band_links(tracks, bands, 842.0)
    assert [t["pts"] for t in tracks[1:]] == [[(460.0, 147.0), (762.0, 147.0)]]
    tracks = [{"kind": "running", "pts": [(60.0, 147.0), (460.0, 147.0)]}]
    _band_links(tracks, [{"kind": "running", "pts": [(460.0, 147.0), (560.0, 147.0)]}], 842.0)
    assert len(tracks) == 1


def test_connector_ends_a_little_further_from_a_large_letter_still_pair():
    """Sussex 89's 8.7 pt 'A': the two lines end 24 and 44 pt from one, 31 and 51 pt from the other - paired at
    six times the letter's height, the reach that pairs the most lines with as many ends at both."""
    from rstools.trackmap.pdfmap import Label, MapPage, Track
    from rstools.trackmap.running import TrackGraph
    right = [Track("running", [(400.0, 171.0), (779.0, 171.0)]), Track("running", [(400.0, 151.0), (779.0, 151.0)])]
    left = [Track("running", [(44.0, 371.0), (400.0, 371.0)]), Track("running", [(44.0, 392.0), (400.0, 392.0)])]
    page = MapPage(95, 842, 595, "", right + left, [Label("A", 780, 195, 8.7), Label("A", 51, 341, 8.7)])
    assert len(TrackGraph(page).jumps) == 4


def test_another_stations_platform_labels_are_not_a_trains_options():
    """Sussex 34: BANSTEAD and EPSOM DOWNS have no platform labels of their own; SUTTON's PLATFORM 1-4 (150 pt away,
    much nearer SUTTON) are not theirs to run through. A station's own nearby platform label still is."""
    from rstools.trackmap.pdfmap import Label
    from rstools.trackmap.running import _elsewhere
    labels = [Label("SUTTON", 343, 220, 9), Label("PLATFORM 4", 346, 321, 4), Label("BANSTEAD", 240, 436.7, 9),
              Label("Plat 1", 250, 400, 4)]
    assert _elsewhere(labels, (240, 436.7), labels[1])
    assert not _elsewhere(labels, (240, 436.7), labels[3])
    assert not _elsewhere(labels, (343, 220), labels[1])


def test_stops_with_no_platform_are_chosen_with_the_next_booked_platform_as_one_chain():
    """Sussex 62: Leigh and Penshurst give no platform and Edenbridge gives platform 1, on the Up, with no crossover
    between the lines. Each was put on the Down (nearer its name): Penshurst ran on from Leigh either way, so the
    tie went to its name. Chosen as one chain, the train runs Up through all three."""
    from rstools.trackmap.running import Places, TrackGraph
    down, up = Track("running", [(0.0, 200.0), (800.0, 200.0)]), Track("running", [(0.0, 240.0), (800.0, 240.0)])
    labels = [Label("LEIGH", 700, 150, 9), Label("P1", 700, 195, 5), Label("P2", 700, 245, 5),
              Label("PENSHURST", 400, 150, 9), Label("P1", 400, 195, 5), Label("P2", 400, 245, 5),
              Label("EDENBRIDGE", 100, 150, 9), Label("P1", 100, 245, 5)]
    page = MapPage(61, 842, 595, "Sussex 62", [down, up], labels)
    places = Places(page, TrackGraph(page))
    assert places.where("PNSHRST", "Penshurst")[1] == 200.0
    route = SimpleNamespace(points=[_point("LEIGHK", "Leigh"), _point("PNSHRST", "Penshurst"),
                                    _point("EDNB", "Edenbridge", "1")])
    assert [round(p[1]) for p in places.route_points(route)] == [240, 240, 240]


def _pairs(g):
    return {tuple(sorted((tuple(round(v) for v in g.nodes[a]), tuple(round(v) for v in g.nodes[b]))))
            for a, (b, _h) in g.jumps.items()}


def test_lines_with_arrowheads_drawn_on_their_ends_pair_at_connector_letters():
    """Sussex 84's B: the Down West London line ends in an arrowhead drawn as one stroke doubling over itself (so the
    end is not a loose end of the network), and a motorway's line crosses it just inside. It is still paired at the
    letter, along its own way in: Up with Up and Down with Down, not crossed."""
    from rstools.trackmap.running import TrackGraph
    left = [Track("running", [(62.0, 260.0), (400.0, 260.0)]), Track("running", [(62.0, 281.0), (400.0, 281.0)]),
            Track("points", [(80.0, 277.0), (62.0, 281.0), (80.0, 285.0), (74.0, 281.0), (80.0, 277.0)]),
            Track("running", [(70.0, 150.0), (85.0, 400.0)])]
    right = [Track("running", [(400.0, 434.0), (803.0, 434.0)]), Track("running", [(400.0, 456.0), (803.0, 456.0)]),
             Track("points", [(785.0, 452.0), (803.0, 456.0), (785.0, 460.0), (791.0, 456.0), (785.0, 452.0)])]
    page = MapPage(90, 842, 595, "Sussex 84", left + right, [Label("B", 56, 239, 8.7), Label("B", 810, 415, 8.7)])
    assert _pairs(TrackGraph(page)) == {((62, 260), (803, 434)), ((62, 281), (803, 456))}


def test_a_line_further_from_one_connector_letter_than_the_paired_lines_is_left_out():
    """Kent 3's A: the Up and Down Atlantic end 22 and 42 pt from it and the Chatham Reversible 61; at the other A
    the two Chatham Main lines 40 and 60. The furthest end has no partner and is clearly further than the rest: the
    two pairs are joined in order and it is left out (rather than one line joined to the wrong one)."""
    from rstools.trackmap.running import TrackGraph
    top = [Track("running", [(400.0, y), (779.0, y)]) for y in (128.0, 147.0, 168.0)]
    low = [Track("running", [(33.0, y), (400.0, y)]) for y in (375.0, 395.0)]
    page = MapPage(9, 842, 595, "Kent 3", top + low, [Label("A", 788, 188, 8.7), Label("A", 38, 335, 8.7)])
    assert _pairs(TrackGraph(page)) == {((33, 375), (779, 147)), ((33, 395), (779, 168))}


def test_frames_boundaries_strip_axes_and_connector_circles_are_not_track():
    """Drawn in a track's colour but no track, so neither drawn nor routed over: Kent 72's frame round Becketts AHB
    crossing (turning square twice), Sussex 91's control-area boundary (a staircase of square turns), Anglia 60's
    dashed box corner (one square turn), the EM book's rule just above a strip's mileage ticks, and the circle
    round a connector letter read as a platform. A slanting line, a curve and a platform box are kept."""
    import math
    from collections import Counter

    from rstools.trackmap.pdfmap import _not_track, _square_corner
    frame = [(52.0, 487.0), (252.0, 487.0), (252.0, 414.0), (95.0, 414.0)]
    stairs = [(815.0, 0.0), (815.0, 125.0), (705.0, 125.0), (705.0, 340.0), (405.0, 340.0)]
    corner = [(31.0, 532.0), (809.0, 532.0), (809.0, 369.0)]
    slant = [(52.0, 487.0), (152.0, 487.0), (182.0, 457.0), (400.0, 457.0)]
    curve = [(500.0 + 30 * math.sin(a / 10), 300.0 - 30 * math.cos(a / 10)) for a in range(16)]
    circle = [(400 + 9 * math.cos(a / 4), 200 + 9 * math.sin(a / 4)) for a in range(26)]
    box = [(570.0, 100.0), (640.0, 100.0), (640.0, 112.0), (570.0, 112.0), (570.0, 100.0)]
    assert _square_corner(frame) and _square_corner(stairs) and _square_corner(corner)
    assert not _square_corner(slant) and not _square_corner(curve)
    assert not _square_corner([(361.0, 196.0), (427.0, 131.0), (447.0, 154.0), (380.0, 210.0)])  # joined, Kent 57
    red_box = [(100.0, 50.0), (180.0, 50.0), (180.0, 62.0), (100.0, 62.0), (100.0, 50.0)]
    assert _square_corner([(100.0, 50.0), (180.0, 50.0), (180.0, 92.0)])
    labels = [{"text": f"0{m}m", "x": x, "y": 280.0, "size": 4.4} for m, x in ((1, 41.0), (2, 420.0), (3, 799.0))]
    labels += [{"text": "20ch", "x": x + 1, "y": 287.0, "size": 4.4} for x in (41.0, 420.0, 799.0)]
    tracks = [{"kind": "running", "pts": frame}, {"kind": "points", "pts": stairs}, {"kind": "running", "pts": corner},
              {"kind": "running", "pts": slant}, {"kind": "siding", "pts": curve},
              {"kind": "running", "pts": [(42.0, 268.0), (800.0, 268.0)]},           # the strip's axis
              {"kind": "running", "pts": [(42.0, 136.0), (800.0, 136.0)]},           # a line on the strip above
              {"kind": "platform", "pts": circle}, {"kind": "platform", "pts": box},
              {"kind": "points", "pts": [(p[0], p[1] + 300) for p in red_box]}]     # a red platform box: kept
    rules: Counter = Counter()
    _not_track(tracks, labels, rules, lambda _r: True)
    assert [t["pts"][0] for t in tracks] == [slant[0], curve[0], (42.0, 136.0), box[0], (100.0, 350.0)]
    assert rules == {"square_frames": 3, "mileage_axes": 1, "letter_circles": 1}
    tracks = [{"kind": "running", "pts": frame}]
    _not_track(tracks, labels, rules, lambda r: r != "square_frames")      # (a family without the rule keeps it)
    assert len(tracks) == 1
    from rstools.trackmap.pdfmap import _bridge_mark
    mark = [(646.0, 167.0), (650.0, 163.0), (650.0, 127.0), (646.0, 123.0)]           # across a line at 150
    ends_on = [(696.0, 174.0), (700.0, 170.0), (700.0, 130.0), (696.0, 126.0)]        # a line only ends on it
    assert _bridge_mark(mark) and _bridge_mark(ends_on)
    assert not _bridge_mark([(646.0, 167.0), (650.0, 163.0), (650.0, 127.0), (654.0, 123.0)])      # (an S)
    tracks = [{"kind": "running", "pts": [(600.0, 150.0), (700.0, 150.0)]}, {"kind": "siding", "pts": mark},
              {"kind": "siding", "pts": ends_on}]
    _not_track(tracks, [], rules, lambda _r: True)
    assert [t["pts"] for t in tracks] == [[(600.0, 150.0), (700.0, 150.0)], ends_on] and rules["bridge_marks"] == 1
    note = [(702.0, 162.0), (787.0, 162.0), (787.0, 204.0), (702.0, 204.0), (702.0, 162.0)]   # 'Panel 10' (Kent 5)
    plat = [(450.0, 512.0), (570.0, 512.0), (570.0, 526.0), (450.0, 526.0), (450.0, 512.0)]  # a platform
    deep = [(500.0, 100.0), (560.0, 100.0), (560.0, 140.0), (500.0, 140.0), (500.0, 100.0)]  # one named in it
    words = [{"text": t, "x": x, "y": y, "size": 6.0} for t, x, y in (("Victoria", 744.0, 170.0), ("Panel 10", 744.0,
                                                                      190.0), ("Platform 4", 530.0, 120.0))]
    words.append({"text": "RRV", "x": 432.0, "y": 436.0, "size": 7.0})
    stem = [(430.0, 426.0), (430.0, 376.0)]                                          # the RRV box's arrow (Kent 1)
    tracks = [{"kind": "platform", "pts": note}, {"kind": "points", "pts": note}, {"kind": "platform", "pts": plat},
              {"kind": "platform", "pts": deep}, {"kind": "running", "pts": stem},
              {"kind": "running", "pts": [(300.0, 426.0), (300.0, 376.0)]}]
    _not_track(tracks, words, rules, lambda _r: True)
    assert [t["pts"][0] for t in tracks] == [plat[0], deep[0], (300.0, 426.0)]
    assert rules["note_boxes"] == 2 and rules["rrv_arrows"] == 1
    tracks = [{"kind": "running", "pts": frame}]
    click = [{"text": t, "x": 690.0, "y": y, "size": 12.0} for t, y in (("Click", 500.0), ("on the location to", 500.0),
                                                                          ("visit that page", 515.0))]
    _not_track(tracks, click, rules, lambda _r: True)          # LNE page 4: a map of the pages, its rivers and coasts
    assert not tracks and rules["click_maps"] == 1


def _olympia_page():
    """Sussex 84 in small: Imperial Wharf's 'Plat 2' is 83 pt from KENSINGTON OLYMPIA and 86 from IMPERIAL WHARF;
    Olympia's own 'Platform 2' is 113 pt from its name, under its platform loop, its hatching drawn as points
    strokes; Shepherd's Bush's 'Plat 2' is where a road bridge's side (read as a siding) crosses the Down line."""
    tracks = [Track("running", [(400.0, 141.0), (800.0, 141.0)]),          # Down West London, top strip
              Track("running", [(60.0, 281.0), (800.0, 281.0)]),           # Down West London, middle strip
              Track("running", [(403.0, 284.0), (441.0, 300.0), (583.0, 300.0), (620.0, 283.0)]),   # the loop
              Track("siding", [(94.0, 239.0), (322.0, 302.0)])]             # Uxbridge Road bridge's side
    tracks += [Track("points", [(x, 300.0), (x + 30.0, 334.0)]) for x in (475.0, 479.0, 483.0)]
    labels = [Label("IMPERIAL WHARF", 591, 66, 8.7), Label("Plat 1", 570, 109, 4.4), Label("Plat 2", 572, 151, 4.4),
              Label("KENSINGTON OLYMPIA", 504, 199, 9), Label("Platform 2", 487, 311, 4.4),
              Label("SHEPHERDS BUSH", 256, 210, 9), Label("Plat 1", 249, 251, 4.4), Label("Plat 2", 250, 288, 4.4)]
    return MapPage(90, 842, 595, "Sussex 84", tracks, labels)


def test_another_stations_own_platform_label_is_not_taken_when_the_station_has_its_own():
    """Kensington Olympia's platform 2 was put on Imperial Wharf's 'Plat 2' (the nearest so numbered), so a train
    stood at Imperial Wharf while at Olympia. That label is Imperial Wharf's own: Olympia's 'Platform 2' is used,
    on the loop (not on its hatching), and Imperial Wharf keeps its own."""
    from rstools.trackmap.running import Places, TrackGraph
    page = _olympia_page()
    places = Places(page, TrackGraph(page))
    assert places.where("KENOLYM", "Kensington Olympia", "2") == (487.0, 300.0)
    assert places.where("CSEAH", "Imperial Wharf", "2") == (572.0, 141.0)


def test_a_platform_is_put_on_the_running_line_rather_than_a_siding_crossing_it():
    from rstools.trackmap.running import Places, TrackGraph
    page = _olympia_page()
    spot = Places(page, TrackGraph(page)).where("SHPDSB", "Shepherds Bush", "2")
    assert spot is not None and spot[1] == 281.0


def test_a_depot_shown_only_by_its_station_may_be_at_any_of_its_platforms():
    """Sussex 7 does not draw Selhurst depot: its exit's timing point (road 'DEP', line code 'DR', a road of the
    depot's, not the Down Relief) is put where the page names Selhurst. It was kept on the Down by its line code, with
    no way to platform 2 on the Up; now it is at whichever of Selhurst's platforms the train runs on to."""
    from rstools.trackmap.running import Places, TrackGraph, places_of
    down, up = Track("running", [(0.0, 200.0), (800.0, 200.0)]), Track("running", [(0.0, 240.0), (800.0, 240.0)])
    page = MapPage(13, 842, 595, "Sussex 7", [down, up],
                   [Label("DOWN SLOW", 100, 195, 4.5), Label("UP SLOW", 100, 245, 4.5),
                    Label("SELHURST", 400, 160, 9), Label("P1", 400, 195, 5), Label("P2", 400, 245, 5)])
    pts = [_point("SLHDSRX", "Selhurst Depot Selhurst Ex", "DEP", "DR"), _point("SELHRST", "Selhurst", "2", "SL")]
    places = Places(page, TrackGraph(page), {}, places_of(pts))
    assert [round(p[1]) for p in places.route_points(SimpleNamespace(points=pts))] == [240, 240]


def test_moves_inside_a_depot_shown_only_by_its_station_are_not_drawn_on_its_one_spot():
    """Sussex 44 names Selhurst but does not draw its depot: every depot timing point is put on the station's spot,
    and each shunt from one depot road to another was drawn there, one over the other (1,854 frames of trains on top
    of each other). Only the depot's point next to the railway drawn is kept: the train comes out to the station."""
    from rstools.trackmap.running import Places, TrackGraph, places_of
    down = Track("running", [(0.0, 200.0), (800.0, 200.0)])
    page = MapPage(50, 842, 595, "Sussex 44", [down], [Label("SELHURST", 400, 160, 9)])
    pts = [_point("SLHRSTD", "Selhurst T&R.S.M.D"), _point("SLHDTRB", "Selhurst Depot Tennison Ro"),
           _point("SLHDYRD", "Selhurst Depot Yard Roads", "YD1"), _point("SLHDSRX", "Selhurst Depot Selhurst Ex"),
           _point("SELHRST", "Selhurst", "1", "SL")]
    places = Places(page, TrackGraph(page), {}, {**places_of(pts), **{p.loc: "Selhurst" for p in pts}})
    got = places.route_points(SimpleNamespace(points=pts))
    assert got[:3] == [None, None, None] and got[3] is not None and got[4] == got[3]


def test_a_depots_name_with_dotted_initials_is_found_written_without_them():
    from rstools.trackmap.pdfmap import place_variants
    assert "selhurst t and rsmd" in place_variants("Selhurst T&R.S.M.D")
    assert place_variants("St. Albans") == ["st albans"]


def test_a_line_starting_just_beside_one_that_turns_off_carries_it_on():
    """Keymer Jn (Sussex 22): the Down Main runs in, then bends away towards Lewes; the main line on to Burgess Hill
    is drawn starting 4 pt below it, not touching. A train runs on along the main line; one coming back along it
    does not turn back onto the Down Main through the join."""
    from rstools.trackmap.running import TrackGraph
    main = Track("running", [(65.7, 362.6), (439.6, 361.2), (443.3, 360.8), (446.0, 360.1), (449.9, 357.9),
                             (455.6, 353.1), (458.0, 350.7), (779.0, 29.7)])
    on = Track("running", [(446.9, 364.1), (449.9, 363.2), (452.9, 362.6), (457.0, 361.2), (779.5, 361.2)])
    g = TrackGraph(MapPage(28, 842, 595, "Sussex 22", [main, on], []))
    assert g._run((100.0, 361.9), (600.0, 361.2), 2000.0)
    assert not g._run((600.0, 361.2), (600.0, 191.0), 2000.0)


def test_a_stroked_line_of_several_parts_is_not_joined_across_the_gap():
    """EM page 13 draws the Up and Down Slow as one path of two parts: they were read as one line running back
    across the strip from the end of one to the start of the next. Parts nearer than PART_GAP (a line drawn in
    dashes, the Wessex book's sidings) stay one line."""
    from rstools.trackmap.pdfmap import _parts
    pts = [(42.0, 167.0), (800.0, 167.0), (42.0, 195.0), (800.0, 195.0)]
    assert _parts(pts, [0, 2]) == [[(42.0, 167.0), (800.0, 167.0)], [(42.0, 195.0), (800.0, 195.0)]]
    dashes = [(0.0, 0.0), (5.0, 0.0), (8.0, 0.0), (13.0, 0.0)]
    assert _parts(dashes, [0, 2]) == [dashes]


def _strip_page(extra=()):
    """Two strips with mileage ticks ('01m' over '20ch'): the top one's last tick is the next one's first."""
    labels = []
    for y, ticks in ((33.0, ("0m", "1m", "1m")), (288.0, ("1m", "1m", "2m"))):
        for x, (m, ch) in zip((41.0, 420.0, 799.0), zip(ticks, ("40ch", "0ch", "20ch") if y < 100
                                                          else ("20ch", "60ch", "40ch"))):
            labels += [Label(f"0{m}", x, y, 4.4), Label(ch, x + 1, y + 7, 4.4)]
    tracks = [Track("running", [(42.0, y), (800.0, y)]) for y in (136.0, 164.0, 408.0, 436.0)]
    return MapPage(60, 842, 595, "", tracks + list(extra), labels)


def test_strips_carry_on_where_one_strips_last_mileage_is_the_nexts_first():
    """EM page 61: Blackfriars to Farringdon on the top strip carries on to St Pancras on the next with no
    connector letter; both are marked 01m 20ch."""
    from rstools.trackmap.running import TrackGraph, _axes
    page = _strip_page()
    assert [(a[0][2], a[-1][2]) for a in _axes(page)] == [("0m 40ch", "1m 20ch"), ("1m 20ch", "2m 40ch")]
    g = TrackGraph(page)
    assert _pairs(g) == {((42, 408), (800, 136)), ((42, 436), (800, 164))}


def test_a_short_piece_drawn_over_a_lines_end_does_not_carry_it_on():
    """EM page 157 draws each track circuit as a short piece over the line: one over the line's last stretch left
    the line with no end, so its strip was not carried on."""
    from rstools.trackmap.running import TrackGraph
    over = [Track("running", [(736.0, 136.0), (800.0, 136.0)]), Track("running", [(746.0, 164.0), (800.0, 164.0)])]
    assert _pairs(TrackGraph(_strip_page(over))) == {((42, 408), (800, 136)), ((42, 436), (800, 164))}


def test_signal_and_line_codes_are_not_station_names():
    """Blackfriars' 'Platform 2' (EM page 61) was taken for another station's platform: the signal labels 'TVS1068
    TVS1066' beside it counted as a station's name written as large."""
    from rstools.trackmap.running import _elsewhere
    labels = [Label("Blackfriars Station", 87, 20, 4.4), Label("Platform 2", 87, 130, 4.4),
              Label("TVS1068 TVS1066", 86, 142, 4.4), Label("HHH : FTL", 193, 41, 4.4)]
    assert not _elsewhere(labels, (87, 20), labels[1])


def test_a_points_number_run_into_a_lines_name_is_read_past():
    from rstools.trackmap.scene import label_line
    assert label_line("835 UP CHATHAM SLOW") == ("Up", "Slow")
    assert label_line("1 UP SIDINGS") == ("", "")


def test_a_fault_in_a_books_drawing_is_put_right_from_the_fixes_list(tmp_path):
    """Peckham Rye (Kent 57): the Down and Up South London stop at a green break line and carry on as the band
    between them, joined only by the break line (a frame, not track). The fixes list joins them for that book's page
    only; a row that does not read is skipped; 'remove' takes out what lies inside its box."""
    from rstools.trackmap import fixes
    from rstools.trackmap.running import TrackGraph
    path = tmp_path / "fixes.csv"
    path.write_text("Book,Page,Fix,Points,What was wrong\n"
                    'Kent,Kent 57,running,692 236 692 256,"lines joined only by a break line"\n'
                    "Kent,Kent 57,remove,600 400 640 420,a leader line\n"
                    "Kent,Kent 57,running,692 236,one point only\n"
                    "Sussex,Sussex 3,running,1 1 2 2,another book\n", encoding="utf-8")
    got = fixes.for_book("Kent Track Diagrams November 2024.pdf", str(path))
    assert list(got) == ["kent 57"] and [f.kind for f in got["kent 57"]] == ["running", "remove"]
    tracks = [Track("running", [(300.0, 236.0), (692.0, 236.0)]), Track("running", [(300.0, 256.0), (692.0, 256.0)]),
              Track("running", [(692.0, 246.0), (787.0, 282.0), (787.0, 400.0)]),
              Track("siding", [(605.0, 405.0), (635.0, 415.0)])]
    fixed = fixes.apply(tracks, got["kent 57"], Track)
    assert len(fixed) == 4 and fixed[-1].pts == [(692.0, 236.0), (692.0, 256.0)]
    g = TrackGraph(MapPage(63, 842, 595, "Kent 57", fixed, []))
    assert g._search((400.0, 236.0), (787.0, 390.0), 2000) and g._search((400.0, 256.0), (787.0, 390.0), 2000)
    assert not fixes.for_book("Wessex Track Diagrams.pdf", str(path))


def test_a_fixes_row_that_does_not_read_is_listed_with_its_line_and_why(tmp_path):
    """IMP-39: rows of the fixes list that cannot be used are skipped, and each is listed with its line and the
    reason, so the track map window can say so (they were skipped without a word). Blank rows say nothing."""
    from rstools.trackmap import fixes
    path = tmp_path / "fixes.csv"
    path.write_text("Book,Page,Fix,Points,What was wrong,Name\n"
                    "Kent,Kent 57,running,692 236 692 256,good,\n"
                    "Kent,Kent 57,running,692 236,one point only,\n"
                    ",,,,,\n"
                    "Kent,Kent 57,join,1 1 2 2,unknown fix,\n"
                    ",Kent 57,siding,1 1 2 2,no book,\n"
                    "Kent,Kent 57,exit,5 5,no name,\n"
                    "Kent,Kent 57,exit,5 5,good exit,Battersea Park\n", encoding="utf-8")
    assert [f.note for f in fixes.all_fixes(str(path))] == ["good", "good exit"]
    bad = fixes.problems(str(path))
    assert [b.split(":", 1)[0] for b in bad] == ["line 3", "line 5", "line 6", "line 7"]
    assert "two points" in bad[0] and "'join'" in bad[1] and "Book and Page" in bad[2] and "Name" in bad[3]
    assert fixes.problems(str(tmp_path / "missing.csv")) == ()


def test_the_users_own_fixes_are_added_to_the_built_in_ones_and_followed_when_edited():
    """A map_fixes.csv in the data folder adds the user's rows to the built-in list, read again when it changes."""
    import os

    from rstools.trackmap import fixes
    head = "Book,Page,Fix,Points,What was wrong\n"
    built_in = fixes.for_book("Zzbook Track Diagrams.pdf")
    assert not built_in                                     # (no built-in row for this synthetic book)
    path = fixes.user_path()
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(head + "Zzbook,Zz 1,running,0 0 10 0,a gap\n")
    assert [f.note for f in fixes.for_book("Zzbook Track Diagrams.pdf")["zz 1"]] == ["a gap"]
    first = fixes.user_stamp()
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(head + "Zzbook,Zz 1,running,0 0 10 0,a gap\nZzbook,Zz 1,siding,0 5 10 5,a siding left out\n")
    os.utime(path, ns=(1, first[1] + 10**9))
    assert fixes.user_stamp() != first                      # loaded maps are read again with the new rows
    assert [f.kind for f in fixes.for_book("Zzbook Track Diagrams.pdf")["zz 1"]] == ["running", "siding"]
    assert len(fixes.for_book("Kent Track Diagrams.pdf")) == len(fixes.for_book("Kent Track Diagrams.pdf",
                                                                                   fixes.FIXES))


def test_a_lines_gaps_where_only_its_red_dash_dot_line_is_drawn_are_filled():
    """LNE 11 draws each line as a thin red dash-dot line with each track circuit as a band over it; where no band is
    drawn only the red line shows, so Harringay's line was read in pieces. The gaps are filled at the height of
    the pieces beside them; a red line 3 pt beside a line already read along it (LNE 24) adds nothing, and one
    beside nothing is a line of its own."""
    from rstools.trackmap.pdfmap import _red_gaps
    tracks = [{"kind": "running", "pts": [(171.0, 332.0), (232.0, 332.0)]},
              {"kind": "running", "pts": [(338.0, 332.0), (364.0, 332.0)]},
              {"kind": "running", "pts": [(384.0, 332.0), (603.0, 332.0)]},
              {"kind": "running", "pts": [(41.0, 125.0), (800.0, 125.0)]}]
    reds = [[(41.0, 331.0), (801.0, 331.0)], [(42.0, 122.0), (800.0, 122.0)], [(42.0, 450.0), (800.0, 450.0)]]
    assert _red_gaps(tracks, reds) == 5
    added = [t["pts"] for t in tracks[4:]]
    assert added[:4] == [[(41.0, 332.0), (171.0, 332.0)], [(232.0, 332.0), (338.0, 332.0)],
                         [(364.0, 332.0), (384.0, 332.0)], [(603.0, 332.0), (801.0, 332.0)]]
    assert added[4] == [(42.0, 450.0), (800.0, 450.0)]


def test_a_strip_books_junction_is_offered_on_each_line_of_its_strip():
    """West Hampstead South Junction (EM page 13) is marked by its code in a box above the strip; Langley Junction
    (LNE 75) by its name there. Trains booked through it without a platform may run on any line of that strip at
    its mileage, not only on the curve nearest the box, nor on the next strip's lines."""
    from rstools.trackmap.running import Places, TrackGraph
    page = _strip_page([Track("running", [(720.0, 136.0), (760.0, 100.0), (790.0, 80.0)])])
    page.codes["WHMPSJN"] = (742.0, 40.0)
    page.labels.append(Label("Langley Junction", 300.0, 110.0, 5.0))
    places = Places(page, TrackGraph(page), {}, {})
    got = places.options("WHMPSJN", "West Hampstead South Jn")
    assert {round(q[1]) for q in got} >= {136, 164} and not any(q[1] > 280 for q in got)
    got = places.options("LNGYJN", "Langley Jn")
    assert {(round(q[0]), round(q[1])) for q in got} >= {(300, 136), (300, 164)}


def test_strip_ends_carry_on_in_order_between_lines_paired_by_name():
    """EM page 13: the top strip ends with 4 lines (the Fasts named, the Slows not, at its edge), the next starts
    with 6 (the Hendon lines above the Fasts). The Fasts pair by name; the two lines below them on each side carry
    on in order; above them, one curve to two Hendon lines, nothing is guessed. Two nodes at one end count once."""
    from rstools.trackmap.running import _between, _one_each
    ends_a = [(82.0, 1), (111.0, 2), (139.0, 3), (167.0, 4), (195.0, 5)]
    ends_b = [(351.0, 11), (380.0, 12), (408.0, 13), (436.0, 14), (465.0, 15), (493.0, 16)]
    assert _between(ends_a, ends_b, [(2, 13), (3, 14)]) == [(4, 15), (5, 16)]
    assert _between(ends_a, ends_b, [(2, 14), (3, 13)]) == []                     # (crossing over: no order)
    adj = {20: [(1, 1.0)], 21: [(1, 1.0), (2, 1.0), (3, 1.0)]}
    assert _one_each([(362.6, 20), (363.4, 21), (392.0, 22)], adj) == [(363.4, 21), (392.0, 22)]


def test_names_in_tiny_text_one_over_the_other_are_a_control_boundary_not_the_places():
    """LNE 40 writes 'Peterborough' over 'Huntingdon' in 2.9 pt text between its lines: the workstations either
    side of a control boundary, on a page with neither station. A station's own name is kept."""
    labels = [Label("Peterborough", 117, 166, 2.9), Label("Huntingdon", 116, 171, 2.9),
              Label("Yaxley Lode", 466, 110, 4.4), Label("3700", 47, 160, 3.2), Label("3701", 47, 165, 3.2)]
    page = MapPage(40, 842, 595, "", [], labels)
    assert page.panels == [True, True, False, False, False]


def test_a_line_end_where_two_strokes_of_one_curve_start_together_is_still_loose():
    """Willesden's B (Anglia 151): the curve to the connector letter is drawn as two strokes from one point, so the
    end had two neighbours 0.2 pt apart and counted as joined to other tracks; a junction's node does not."""
    from rstools.trackmap.running import _one_way
    nodes = [(397.5, 376.7), (401.2, 368.9), (401.2, 368.7), (420.0, 377.0)]
    assert _one_way(nodes, {0: [(1, 8.7), (2, 8.9)]}, 0)
    assert not _one_way(nodes, {0: [(1, 8.7), (3, 22.5)]}, 0)


def test_a_strip_books_red_platform_block_is_a_platform():
    """The LNE and EM books draw each platform as a red filled block with 'Platform 2' in it (LNE 12); a red block
    with a step in it is one too; a thin red band (a track circuit) or a block in another colour is not."""
    from rstools.trackmap.pdfmap import _red_block
    block = [(179.0, 336.0), (262.0, 336.0), (262.0, 357.0), (179.0, 357.0)]
    step = [(179.0, 336.0), (262.0, 336.0), (262.0, 357.0), (230.0, 357.0), (230.0, 352.0), (179.0, 352.0)]
    assert _red_block((239, 65, 35), block) and _red_block((237, 28, 36), step)
    assert not _red_block((239, 65, 35), [(179.0, 336.0), (262.0, 336.0), (262.0, 339.0), (179.0, 339.0)])
    assert not _red_block((0, 120, 190), block)


def test_marks_across_the_lines_and_small_closed_symbols_are_not_track():
    """A green line crossing two running lines square and joining neither is a bridge's mark or a railway passing
    over (Wessex 4, 30), not a siding; a siding crossing a line on a slant, or crossed only by a shed's short sides
    (Wessex 98), is kept. A bracket at the page's side the lines leave at (Sussex 41) goes; Norwood's carriage
    washer, drawn as a small closed rhombus of line strokes (Sussex 44), goes."""
    from collections import Counter

    from rstools.trackmap.pdfmap import _drop_boxes, _not_track
    lines = [{"kind": "running", "pts": [(100.0, y), (700.0, y)]} for y in (200.0, 230.0)]
    over = {"kind": "siding", "pts": [(400.0, 180.0), (402.0, 250.0)]}
    slant = {"kind": "siding", "pts": [(300.0, 190.0), (420.0, 240.0)]}
    shed = [{"kind": "running", "pts": [(x, 150.0), (x, 280.0)]} for x in (520.0, 590.0)]
    road = {"kind": "siding", "pts": [(500.0, 215.0), (610.0, 215.0)]}            # a shed road, its sides across
    bracket = {"kind": "running", "pts": [(49.0, 195.0), (45.0, 199.0), (45.0, 231.0), (49.0, 235.0)]}
    tracks = lines + [over, slant] + shed + [road, bracket]
    rules: Counter = Counter()
    _not_track(tracks, [], rules, lambda _r: True, 842.0)
    assert over not in tracks and bracket not in tracks and slant in tracks and road in tracks
    rhombus = [{"kind": "running", "pts": [(459.5, 403.7), (480.7, 382.4)]},
               {"kind": "running", "pts": [(494.2, 395.9), (472.9, 417.0), (459.5, 403.7)]},
               {"kind": "running", "pts": [(480.7, 382.4), (494.2, 395.9)]}]
    kept = [{"kind": "running", "pts": [(100.0, 300.0), (800.0, 300.0)]}]
    tracks = kept + rhombus
    _drop_boxes(tracks)
    assert tracks == kept


def _drawing(index, names, lines, extra=(), dx=0.0):
    """A page drawing `names` (each once) along `lines` (y of each running line, broken where None)."""
    labels = [Label(t, 60.0 + 35 * k + dx, 100.0 + 9 * (k % 5), 5.0) for k, t in enumerate(names)]
    labels += [Label(t, 70.0 + 30 * k, 400.0, 4.0) for k, t in enumerate(extra)]
    tracks = []
    for y, gap in lines:
        if gap is None:
            tracks.append(Track("running", [(40.0, y), (800.0, y)]))
        else:
            tracks += [Track("running", [(40.0, y), (gap, y)]), Track("running", [(gap + 30, y), (800.0, y)])]
    return MapPage(index, 842, 595, "", tracks, labels)


def test_pages_drawn_twice_are_offered_once_the_better_copy_kept():
    """The East Midlands book repeats its pages with each track circuit coloured and numbered (EM 23 and its copy
    EM 114, read in more pieces), and the Kent and Sussex books draw some pages the same. Copies are found by their
    names at the same places; for a place, the copy finding most of it is offered, else the better joined, else the
    one with fewer names written over it. Another page sharing a few names is no copy."""
    from rstools.trackmap.copies import groups
    from rstools.trackmap.engine import PageChoice, _one_copy
    names = [f"SIG{k:03d}" for k in range(14)]
    four = [(200.0, None), (230.0, None), (260.0, None), (290.0, None)]
    clean = _drawing(23, names, four)
    back = _drawing(114, names, [(200.0, 300.0), (230.0, 500.0)] + four[2:], extra=[str(600 + k) for k in range(12)])
    other = _drawing(40, names[:5] + [f"OTHER{k}" for k in range(12)], four, dx=7.0)
    sussex = _drawing(36, names, four)
    maps = {"EM": [clean, back, other], "Sussex": [sussex]}
    g = groups(maps)
    assert g[("EM", 23)] == g[("EM", 114)] == g[("Sussex", 36)] and ("EM", 40) not in g

    def choice(n, p, found):
        return PageChoice(n, p, frozenset(found), 2, True)
    picks = _one_copy(maps, [choice("EM", back, {"a", "b"}), choice("EM", clean, {"a", "b"}),
                             choice("EM", other, {"a"})])
    assert [c.page.index for c in picks] == [23, 40]           # (tied: the copy read in fewer pieces, in its place)
    picks = _one_copy(maps, [choice("EM", back, {"a", "b"}), choice("EM", clean, {"a"})])
    assert [c.page.index for c in picks] == [114]              # (the copy finding more of the place)


def test_the_wcml_books_black_lines_are_lines_and_its_strip_frames_are_not():
    """The WCML book draws its plain lines (no track circuit coloured) as thin black filled bands, long ones dropped
    as frames before (Willesden's West London lines, LNW 6: Mitre Bridge Jn to Willesden No7). A strip's frame is a
    level black band with its mileage ticks ('50', '51') hanging from it: no line (LNW 30)."""
    from rstools.trackmap.pdfmap import _band, _strip_frames
    band = [(225.0, 168.0), (781.0, 168.0), (781.0, 170.0), (225.0, 170.0)]
    assert _band((0, 0, 0), band)[0] == "black"
    assert _band((0, 0, 0), [(225.0, 168.0), (300.0, 168.0), (300.0, 170.0), (225.0, 170.0)])[0] == "points"
    frame = [(61.0, 28.0), (781.0, 30.0)]
    line = [(225.0, 169.0), (781.0, 169.0)]
    ticks = [{"kind": "points", "pts": [(x, 29.0), (x + 1.0, 48.0)]} for x in (63.0, 349.0, 637.0)]
    crossover = {"kind": "points", "pts": [(300.0, 169.0), (330.0, 199.0)]}
    frames, gone = _strip_frames([frame, line], ticks + [crossover])
    assert frames == [frame] and gone == {id(t) for t in ticks}


def _counted_graphs(monkeypatch):
    """running.TrackGraph counting what it makes (weakly held: how many are still kept), and the shared cache
    emptied for the test."""
    import weakref
    from collections import OrderedDict

    from rstools.trackmap import running
    made: list = []

    class Counted(running.TrackGraph):
        def __init__(self, page):
            super().__init__(page)
            made.append(weakref.ref(self))
    monkeypatch.setattr(running, "TrackGraph", Counted)
    monkeypatch.setattr(running, "_GRAPHS", OrderedDict())
    return made


def test_a_pages_track_network_is_made_once_for_all_that_use_it(monkeypatch):
    """Audit 4: the window, the units' platforms by direction, the marks for places off the maps, the signs and the
    copies' quality each made the page's track network (three caches and two made afresh: up to four built and
    three held). Now one shared cache makes it once and holds that one."""
    import gc

    from rstools.trackmap import copies, direction, route as route_mod, running, signs
    from rstools.trackmap.offmap import mark
    made = _counted_graphs(monkeypatch)
    page = _two_line_page()
    routes = {"2T58": [_stop_route([("ALPHA", "Alpha", 100, "2"), ("BETA", "Beta", 3600, "")])]}
    monkeypatch.setattr(route_mod, "routes_for",
                        lambda _xml, headcode, _day=None, near=None: routes.get(headcode[:4], []))
    g = running.graph_of(page)                                       # the view (session.build_view, the window)
    came = _stand("BETA", arrived="2T58")
    assert direction.by_direction(page, "Sussex", "plan.xml", 0, [came], "Beta",
                                  {"ALPHA": "Alpha", "BETA": "Beta"}) == 1 and came.plat == "2"
    mark(page, "Sussex", "GAMMA", "Gamma", [("ALPHA", "Alpha"), ("BETA", "Beta")])
    signs.signs_of(page)
    copies.quality("Sussex", page)
    assert running.graph_of(page) is g
    gc.collect()
    assert len(made) == 1 and sum(r() is not None for r in made) == 1     # built once, and only that one held


def test_the_shared_track_networks_are_made_once_across_threads_and_kept_for_the_last_pages(monkeypatch):
    """Threads wanting the same page wait for the one making it (made once); a thread wanting another page already
    made is not held up meanwhile; only the last GRAPHS_KEPT pages used are kept."""
    import threading

    from rstools.trackmap import running
    made = _counted_graphs(monkeypatch)
    slow, quick = _two_line_page(), _two_line_page()
    quick_graph = running.graph_of(quick)
    started, release = threading.Event(), threading.Event()
    base = running.TrackGraph

    class Slow(base):                                                    # type: ignore[misc, valid-type]
        def __init__(self, page):
            started.set()
            release.wait(5)
            super().__init__(page)
    monkeypatch.setattr(running, "TrackGraph", Slow)
    got: list = []
    threads = [threading.Thread(target=lambda: got.append(running.graph_of(slow))) for _ in range(4)]
    for t in threads:
        t.start()
    assert started.wait(5)
    quick_got: list = []                     # not held up by the one being made: it returns while that one still waits
    other = threading.Thread(target=lambda: quick_got.append(running.graph_of(quick)))
    other.start()
    other.join(60)
    assert quick_got == [quick_graph]
    release.set()
    for t in threads:
        t.join(5)
    assert len(got) == 4 and all(x is got[0] for x in got) and len(made) == 2
    monkeypatch.setattr(running, "TrackGraph", base)
    pages = [_two_line_page() for _ in range(running.GRAPHS_KEPT + 3)]
    for p in pages:
        running.graph_of(p)
        running.graph_of(quick)                                         # (used again each time: kept)
    assert len(running._GRAPHS) == running.GRAPHS_KEPT
    assert running.graph_of(quick) is quick_graph and id(pages[0]) not in running._GRAPHS


def test_a_signal_live_has_not_learned_is_not_drawn_red():
    # (19 Dec 2026) unknown signals were drawn in the red of a signal at danger, so most of the map looked red
    from rstools.livefeed.onmap import SIGNAL_COLOURS
    from rstools.trackmap import style
    assert style.SIGNAL_MARK.upper() not in {c.upper() for c in SIGNAL_COLOURS}
    import os
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    with open(os.path.join(here, "tpt_qt", "trackmap", "network.py"), encoding="utf8") as f:
        src = f.read()
    assert "signal = _rgb(style.SIGNAL_MARK)" not in src
