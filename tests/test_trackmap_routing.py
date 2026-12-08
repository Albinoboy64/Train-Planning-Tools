"""Track map routing: a train kept to its route's lines (the Brighton lines, not the Chatham lines beside them),
leaving by the exit its timing points en route lead toward, a station drawn as two sides found on the side the XML
names, and a junction put on the line the train is booked on. Synthetic pages only."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.trackmap.pdfmap import Label, MapPage, Track  # noqa: E402


def test_line_names_and_codes_give_the_route_letter():
    from rstools.trackmap.running import code_line, other_line
    from rstools.trackmap.scene import label_line, route_of
    assert label_line("DOWN BRIGHTON FAST") == ("Down", "Fast") and route_of(label_line("DOWN BRIGHTON FAST")) == "B"
    assert route_of(label_line("UP CHATHAM SLOW")) == "C"
    for text in ("UP FAST", "DOWN SLOW LINE", "UP MAIN"):
        assert route_of(label_line(text)) == "", text
    assert code_line("DBF") == ("Down", "Fast") and route_of(code_line("DBF")) == "B"
    assert route_of(code_line("SL")) == "" and route_of(code_line("UML")) == ""
    assert other_line(code_line("DBF"), label_line("DOWN CHATHAM FAST"))
    assert not other_line(code_line("DBF"), label_line("DOWN BRIGHTON FAST"))
    assert not other_line(code_line("DBF"), label_line("DOWN FAST"))          # no route written: the same line
    assert {code_line("DBF"): 1}[("Down", "Fast")] == 1                         # kept and compared as the pair


def _two_routes():
    """One line in from the left splitting into the Down Chatham Fast (top) and Down Brighton Fast (bottom), joining
    again on the right; both as long as each other."""
    tracks = [Track("running", [(0.0, 115.0), (100.0, 115.0)]),
              Track("points", [(100.0, 115.0), (130.0, 100.0)]), Track("points", [(100.0, 115.0), (130.0, 130.0)]),
              Track("running", [(130.0, 100.0), (470.0, 100.0)]), Track("running", [(130.0, 130.0), (470.0, 130.0)]),
              Track("points", [(470.0, 100.0), (500.0, 115.0)]), Track("points", [(470.0, 130.0), (500.0, 115.0)]),
              Track("running", [(500.0, 115.0), (600.0, 115.0)])]
    labels = [Label("DOWN CHATHAM FAST", 300, 94, 6), Label("DOWN BRIGHTON FAST", 300, 136, 6)]
    return MapPage(0, 700, 300, "Routes 1", tracks, labels)


def test_a_train_booked_on_one_routes_line_keeps_off_the_other_routes_line_alongside():
    """Victoria: the Down Brighton Fast and the Down Chatham Fast are both a Down Fast; the VPT's 'DBF' keeps the
    train on the Brighton line, 'DCF' on the Chatham."""
    from rstools.trackmap.running import TrackGraph, code_line
    g = TrackGraph(_two_routes())
    a, b = (20.0, 115.0), (580.0, 115.0)
    assert all(y == 130.0 for x, y in g.path(a, b, code_line("DBF")) if 130 <= x <= 470)
    assert all(y == 100.0 for x, y in g.path(a, b, code_line("DCF")) if 130 <= x <= 470)
    assert g.line_between((200.0, 130.0), (300.0, 130.0)) == ("Down", "Fast")


def _victoria(aliases=()):
    """A terminus on the left whose line splits into two running off the right: the top by a pointer to Battersea
    Pier Jn, the bottom by one to Battersea Park."""
    tracks = [Track("running", [(60.0, 200.0), (300.0, 200.0)]),
              Track("running", [(300.0, 200.0), (400.0, 100.0), (780.0, 100.0)]),
              Track("running", [(300.0, 200.0), (400.0, 300.0), (780.0, 300.0)])]
    labels = [Label("VICTORIA", 100, 150, 9), Label("Plat 1", 100, 195, 4.4),
              Label("To", 810, 90, 4.4), Label("Battersea Pier Jn", 810, 100, 4.4), Label("See 2", 810, 113, 4.5),
              Label("To", 810, 290, 4.4), Label("Battersea Park", 810, 300, 4.4), Label("See 2", 810, 313, 4.5)]
    page = MapPage(5, 842, 595, "Kent 1", tracks, labels)
    page.aliases = list(aliases)
    return page


def test_a_fixes_exit_row_names_a_pointer_and_the_train_leaves_by_the_exit_its_points_lead_toward(tmp_path):
    """Victoria (Kent 1, Sussex 1): the pointer 'Battersea Pier Jn' is the Eastern side's junction; the Central
    side's lines leave by 'Battersea Park' and lead to a Battersea Pier Jn too (a fixes 'exit' row). A train whose
    next point is Battersea Pier Jn and the one after Battersea Park leaves by the Battersea Park exit (the TIPLOCs
    en route); one going on to Brixton (beyond neither) keeps the pointer that names the junction."""
    from rstools.trackmap import fixes
    from rstools.trackmap.route import Point, Route
    from rstools.trackmap.running import Places, TrackGraph
    path = tmp_path / "fixes.csv"
    path.write_text("Book,Page,Fix,Points,What was wrong,Name\n"
                    'Kent,Kent 1,exit,810 295,"the Central side\'s junction",Battersea Pier Jn\n'
                    "Kent,Kent 1,exit,810 295,no name\n", encoding="utf-8")
    got = fixes.for_book("Kent Track Diagrams.pdf", str(path))["kent 1"]
    assert [(f.kind, f.name) for f in got] == [("exit", "Battersea Pier Jn")]
    assert fixes.apply([], got, Track) == []                                   # (no track drawn)
    page = _victoria(fixes.aliases(got))
    places = Places(page, TrackGraph(page))
    named = sorted(sorted(e.names) for e in places.exits())
    assert any("battersea park" in n and any(x.startswith("battersea pier") for x in n) for n in named)

    def leaving(*after):
        pts = [Point("VICTRIC", "Victoria", None, 3600, "1")] + [Point(t, n, None, 3600 + 60 * k, "", stops=False)
                                                                 for k, (t, n) in enumerate(after, 1)]
        got = places.edge_run(Route("1A01XX", "", "", {0}, pts), 0, None, None)
        assert got is not None
        return got[0][-1][1]
    assert leaving(("BATRSPJ", "Battersea Pier Jn"), ("BATRSEA", "Battersea Park")) == 300.0
    assert leaving(("BATRSPJ", "Battersea Pier Jn"), ("BRIXTON", "Brixton")) == 100.0


def test_a_station_drawn_as_two_sides_is_found_on_the_side_the_xml_names():
    """Kent 1 writes 'VICTORIA' by 'SOUTH EASTERN SIDE' and again by 'SOUTH CENTRAL SIDE': 'London Victoria (C)' is
    the Central side's, '(E)' the Eastern's."""
    from rstools.trackmap.scene import anchor_of
    labels = [Label("VICTORIA", 200, 100, 9), Label("SOUTH EASTERN SIDE", 330, 100, 6),
              Label("VICTORIA", 200, 400, 9), Label("SOUTH CENTRAL SIDE", 330, 400, 6)]
    page = MapPage(0, 842, 595, "Kent 1", [], labels)
    assert anchor_of(page, "London Victoria (C)") == (200, 400)
    assert anchor_of(page, "London Victoria (E)") == (200, 100)


def test_a_junction_is_put_on_its_booked_line_a_little_beyond_the_nearer_lines():
    """Pouparts Jn (Sussex 3): its name is written by the Up Fast and the Longhedge curve, 103 pt from the Down
    Slow; a train booked on the Down Slow passes it there, not on the line nearest the name."""
    from rstools.trackmap.route import Point, Route
    from rstools.trackmap.running import Places, TrackGraph
    slow = Track("running", [(0.0, 200.0), (800.0, 200.0)])
    fast = Track("running", [(0.0, 300.0), (800.0, 300.0)])
    over = [Track("points", [(150.0, 200.0), (190.0, 300.0)]), Track("points", [(600.0, 300.0), (640.0, 200.0)])]
    page = MapPage(9, 842, 595, "Sussex 3", [slow, fast] + over,
                   [Label("DOWN SLOW", 600, 195, 4.5), Label("UP FAST", 600, 295, 4.5),
                    Label("Pouparts Jn", 400, 320, 7), Label("BATTERSEA PARK", 60, 150, 9),
                    Label("Plat 1", 60, 205, 4.4), Label("WANDSWORTH ROAD", 750, 150, 9),
                    Label("Plat 1", 750, 205, 4.4)])
    places = Places(page, TrackGraph(page))
    pts = [Point("BATTSPK", "Battersea Park", None, 0, "1", line="DS"),
           Point("POUPJN", "Pouparts Jn", None, 120, "", stops=False, line="DS"),
           Point("WANDRD", "Wandsworth Road", 240, None, "1")]
    assert [round(p[1]) for p in places.route_points(Route("2B04XX", "", "", {0}, pts))] == [200, 200, 200]


def test_a_short_step_back_inside_a_line_is_smoothed_so_trains_run_through_it():
    """Balham Jn (Sussex 5): the Down Brighton Slow is drawn in two strokes meeting 1.2 pt back from each other, a
    kink no train could run through; the network takes its middle."""
    from rstools.trackmap.running import TrackGraph
    page = MapPage(0, 842, 595, "", [Track("running", [(554.3, 228.2), (561.4, 231.8), (560.5, 232.6),
                                                       (756.3, 426.5)])], [])
    assert len(TrackGraph(page)._run((556.0, 229.0), (700.0, 371.0))) >= 2


def test_a_lone_timing_point_on_a_page_is_put_on_the_line_it_is_booked_on():
    """Balcombe Tunnel Jn (Sussex 20), the only point of an empty train on the page, booked on the slow ('SL'):
    put on the slow line near its name, not the fast line nearest it."""
    from rstools.trackmap.route import Point, Route
    from rstools.trackmap.running import Places, TrackGraph
    page = MapPage(0, 842, 595, "Sussex 20", [Track("running", [(0.0, 100.0), (800.0, 100.0)]),
                                              Track("running", [(0.0, 150.0), (800.0, 150.0)])],
                   [Label("DOWN FAST", 600, 95, 4.5), Label("DOWN SLOW", 600, 145, 4.5),
                    Label("Balcombe Tunnel Jn", 300, 60, 7)])
    places = Places(page, TrackGraph(page))
    pts = [Point("BLCMBE", "Balcombe", None, 0, "1", line="SL"),
           Point("BLCMTNJ", "Balcombe Tunnel Jn", None, 120, "", stops=False, line="SL"),
           Point("THBDGS", "Three Bridges", 240, None, "3")]
    assert places.route_points(Route("5B07XX", "", "", {0}, pts))[1][1] == 150.0


def test_a_crossover_drawn_upright_is_never_taken_back_the_way_the_train_came():
    """Two lines joined by a crossover drawn straight down (two bends of 90 degrees, each one a train may take):
    a train runs over it on to the line beyond, but never over it and back the way it came (the two bends turn
    it right round), even where that is the only way the tracks give."""
    from rstools.trackmap.running import TrackGraph, _turns_round
    tracks = [Track("running", [(0.0, 100.0), (300.0, 100.0)]), Track("running", [(0.0, 120.0), (600.0, 120.0)]),
              Track("points", [(300.0, 100.0), (300.0, 120.0)])]
    g = TrackGraph(MapPage(0, 842, 595, "", tracks, []))
    on = g._run((50.0, 100.0), (550.0, 120.0))
    assert on and on[0] == (50.0, 100.0) and on[-1] == (550.0, 120.0)
    assert g._run((50.0, 100.0), (250.0, 120.0)) == []                      # over the crossover and back: never
    assert g._search((50.0, 100.0), (250.0, 120.0), 2000)                   # (the tracks do join them)
    assert _turns_round([(50.0, 100.0), (300.0, 100.0), (300.0, 120.0), (250.0, 120.0)])
    assert not _turns_round([(50.0, 100.0), (300.0, 100.0), (300.0, 120.0), (550.0, 120.0)])
    assert not _turns_round([(50.0, 100.0), (300.0, 100.0), (300.0, 101.5), (250.0, 101.5)])   # (a band's edges)


def test_names_written_over_each_other_are_shown_once_but_lines_and_platforms_always():
    """Victoria (Kent 1) writes 'DOWN CARRIAGE SIDINGS' and 'UP CARRIAGE SIDING' over each other; the window
    writes the larger name only. A line's or platform's name is always written, and names side by side both are."""
    from rstools.trackmap.pdfmap import apart
    names = [((300.0, 100.0), "CARRIAGE SIDINGS", 6.0), ((302.0, 101.0), "CARRIAGE SDGS", 4.0),
             ((100.0, 200.0), "DOWN FAST", 4.0), ((101.0, 201.0), "UP FAST", 4.0),
             ((50.0, 300.0), "P 1", 3.0), ((51.0, 300.5), "P 2", 3.0), ((400.0, 300.0), "BRIGHTON", 9.0),
             ((470.0, 300.0), "HOVE", 9.0)]
    assert [n[1] for n in apart(names)] == ["CARRIAGE SIDINGS", "DOWN FAST", "UP FAST", "P 1", "P 2", "BRIGHTON",
                                            "HOVE"]


def test_a_line_code_with_no_direction_takes_it_from_the_codes_beside_it():
    """5B07 comes off the Up Main at Copyhold Jn ('UML') and is booked 'SL' through Balcombe Tunnel Jn: the Up
    Slow. Not across a long stop, where the train may turn back."""
    from rstools.trackmap.route import Point
    from rstools.trackmap.running import _booked
    pts = [Point("CPYHDJ", "Copyhold Jn", None, 0, "", stops=False, line="UML"),
           Point("BLCMTNJ", "Balcombe Tunnel Jn", None, 120, "", stops=False, line="SL"),
           Point("THBDGS", "Three Bridges", 240, 300, "3", line="SL")]
    assert _booked(pts, 1, 2) == ("Up", "Slow")
    assert _booked(pts, 2, 3) == ("Up", "Slow")
    turned = [Point("HWRDSHT", "Haywards Heath", 0, 60, "3", line="UML"),
              Point("BRGHTN", "Brighton", 600, 1800, "4", line="SL"),             # 20 minutes: may turn back
              Point("PRST", "Preston Park", None, 1900, "", stops=False, line="SL")]
    assert _booked(turned, 1, 2) == ("", "Slow")
    assert _booked([Point("X", "X", None, 0, "", line="SL"), Point("Y", "Y", 60, None, "")], 0, 1) == ("", "Slow")
    depot = [Point("SELHRSD", "Selhurst Depot", None, 0, "DEP", line="DR"),       # a depot's road: no direction
             Point("SLHRST", "Selhurst", None, 60, "2", line="SL"),
             Point("BALHAM", "Balham", None, 300, "2", stops=False, line="UBS")]
    assert _booked(depot, 1, 2) == ("Up", "Slow")


def test_a_sidings_length_from_its_name_and_a_full_train_filling_it_short_of_its_points():
    """Littlehampton's 'NO. 3 Shed Road (12 CARS) 340yds': a 12-car siding. However long it is drawn, a 12-car
    train fills it from its stop end to just short of its points (never fouling them); a 4-car unit a third of it.
    A siding drawn too short squeezes the train in the same way."""
    from rstools.trackmap.occupancy import Stand
    from rstools.trackmap.pdfmap import Track
    from rstools.trackmap.scene import FOUL_GAP, Road, label_capacity, scene
    assert label_capacity("NO. 3 Shed Road (12 CARS) 340yds") == (12, None)
    assert label_capacity("220yds (Electrified) NO.2 SIDING 8 CARS") == (8, None)
    assert label_capacity("220yds") == (None, 201.2) and label_capacity("WALL SIDING") == (None, None)
    for drawn in (300.0, 60.0):
        track = Track("siding", [(0.0, 0.0), (drawn, 0.0)])
        road = Road(("LTLHMPS", "3"), "NO. 3 Shed Road (12 CARS)", [(0.0, 0.0), (drawn, 0.0)], buffers=True,
                    cars=12, track=track)
        units = [Stand(u, "377/4", "LTLHMPS", "3", 0, 3600, "5H01", "5H02", ("A", "B", "C"), i)
                 for i, u in enumerate("ABC")]
        full = scene(units, {road.key: road}, 60, {"377/4": 4}, metres={"377/4": 81.6})
        (tr,) = full.trains
        assert abs(tr.b[0] - (drawn - FOUL_GAP)) < 1.5 and tr.a[0] < 1.5 and not tr.over, (drawn, tr.a, tr.b)
        one = scene(units[:1], {road.key: road}, 60, {"377/4": 4}, metres={"377/4": 81.6})
        assert abs(one.trains[0].b[0] - (drawn - FOUL_GAP) / 3) < 1.5


def test_a_train_runs_in_to_where_its_units_stand_and_out_from_there():
    """Victoria: a train arriving runs on to the buffer stops, where its units are then drawn, not to the
    platform's name half way along (no jump forward as it stops); one leaving starts from where they stood."""
    from types import SimpleNamespace
    from rstools.trackmap.occupancy import Stand
    from rstools.trackmap.pdfmap import Label, MapPage, Track
    from rstools.trackmap.route import Point, Route
    from rstools.trackmap.running import Places, TrackGraph, locate, stand_ends
    from rstools.trackmap.scene import Road, scene
    line = Track("running", [(20.0, 100.0), (700.0, 100.0)])
    page = MapPage(0, 842, 595, "Kent 1", [line], [Label("VICTORIA", 100, 60, 9), Label("Plat 1", 300, 95, 4.4),
                                                   Label("CLAPHAM", 650, 60, 9), Label("Plat 2", 650, 95, 4.4)])
    road = Road(("VICTRIC", "1"), "Plat 1", [(20.0, 100.0), (700.0, 100.0)], extent=(0.0, 0.0), platform=True,
                track=line)
    stands = [Stand("A", "377/4", "VICTRIC", "1", 600, 1200, "1A01XX", "1A02XX", ("A",), 0)]
    view = SimpleNamespace(night=False, stands=stands, locations={"VICTRIC": "London Victoria"},
                           at=lambda t: scene(stands, {road.key: road}, t, {"377/4": 4}))
    places = Places(page, TrackGraph(page), {road.key: road})
    came = Route("1A01XX", "", "", {0}, [Point("CLPHMJC", "Clapham", None, 0, "2"),
                                         Point("VICTRIC", "Victoria", 600, None, "1")])
    ends = stand_ends(view, places, came)
    stop = view.at(600).trains[0].a
    assert ends[(1, "arr")] == stop and stop[0] < 40                          # the buffer stops, not 300
    run = locate(came, 599, places, ends=ends)
    assert run is not None and run.moving and abs(run.front[0] - stop[0]) < 3
    went = Route("1A02XX", "", "", {0}, [Point("VICTRIC", "Victoria", None, 1200, "1"),
                                         Point("CLPHMJC", "Clapham", 1800, None, "2")])
    ends = stand_ends(view, places, went)
    run = locate(went, 1201, places, ends=ends)
    assert run is not None and run.front[0] < 80                              # from where it stood


def test_a_roads_length_from_the_berthing_chart_when_the_tpr_has_none(tmp_path, monkeypatch):
    """SNGX's siding lengths are in its berthing chart: the built-in chart's capacities, tied to the XML's roads by
    the berth list (Bognor 'Sdg 1', 16 cars: BOGNSID S1; 'Middle Rd': any road of BOGNMR). A TPR length wins."""
    from rstools.berthing import mapping
    from rstools.trackmap import lengths
    monkeypatch.setattr(mapping, "user_path", lambda: str(tmp_path / "berth_locations.csv"))    # (built-in list)
    lengths._BERTHS.clear()
    table = lengths.berth_cars()
    assert lengths.chart_cars("BOGNSID", "S1", table) == 16 and lengths.chart_cars("BOGNMR", "", table) == 12
    assert lengths.chart_cars("NOWHERE", "1", table) is None
    assert lengths._cars_of("8(16)") == 8 and lengths._cars_of("") is None and lengths._cars_of("120") is None


def test_a_train_between_two_points_drawn_at_one_spot_stands_there_a_train_long():
    """Sussex 44: Selhurst Depot's points are found by the station's name, so a train from Selhurst into the depot
    has both ends at one spot. It is drawn standing there with its body along the track it came by, not as a
    'moving' dot that the spacing cannot move (drawn over every other train waiting there)."""
    from rstools.trackmap.route import Point, Route
    from rstools.trackmap.running import Places, TrackGraph, locate
    line = Track("running", [(20.0, 100.0), (700.0, 100.0)])
    page = MapPage(0, 842, 595, "Sussex 44", [line], [Label("SELHURST", 300, 95, 9), Label("NORWOOD", 650, 95, 9)])
    places = Places(page, TrackGraph(page), {}, {"SELHRST": "Selhurst", "SLHDTRB": "Selhurst"})
    route = Route("5Y77XX", "", "", {0}, [Point("NRWDJN", "Norwood", 0, 0, ""),
                                          Point("SELHRST", "Selhurst", 600, 660, ""),
                                          Point("SLHDTRB", "Selhurst Depot Tennison Ro", 1800, 1800, "")])
    run = locate(route, 1200, places)
    assert run is not None and not run.moving
    assert abs(run.front[0] - 300) < 3 and run.body[0][0] > run.front[0] + 20     # its body back towards Norwood
