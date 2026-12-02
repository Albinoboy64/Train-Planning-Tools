"""More accurate track maps: lines named from the labels beside them (UP FAST, DOWN BRIGHTON SLOW), a train kept to
the line its VPT books it on, never turning back through a set of points, crossovers that stop short of their line
joined, text written in runs over each other read in order, and sidings drawn at a slant or next to a running
line's name. Synthetic pages only."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.trackmap.pdfmap import Label, MapPage, Track  # noqa: E402


def test_line_names_are_read_from_labels_and_line_codes():
    from rstools.trackmap.running import code_line, label_line, other_line
    assert label_line("UP BRIGHTON FAST") == ("Up", "Fast")
    assert label_line("DN MAIN") == ("Down", "Main") and label_line("Down Slow") == ("Down", "Slow")
    assert label_line("UP SLOW TONBRIDGE LOOP") == ("Up", "Slow")
    assert label_line("UP LINE") == ("Up", "")
    for text in ("UP SIDINGS", "UP SIDING WEST", "BRIGHTON", "UP", "DOWN SIDINGS SOUTH", "Upper Warlingham"):
        assert label_line(text) == ("", ""), text
    assert code_line("DBF") == ("Down", "Fast") and code_line("UML") == ("Up", "Main")
    assert code_line("SL") == ("", "Slow")
    assert other_line(("Up", "Fast"), ("Up", "Slow")) and other_line(("Down", ""), ("Up", "Fast"))
    assert not other_line(("", "Slow"), ("Up", "Slow")) and not other_line(("Up", "Fast"), ("", ""))


def _fast_and_slow():
    """One line in from the left splitting into the up fast (top) and up slow (bottom), joining again on the right;
    the two are as long as each other, named by labels beside them (the slow's name beside its second piece)."""
    tracks = [Track("running", [(0.0, 115.0), (100.0, 115.0)]),
              Track("points", [(100.0, 115.0), (130.0, 100.0)]), Track("points", [(100.0, 115.0), (130.0, 130.0)]),
              Track("running", [(130.0, 100.0), (470.0, 100.0)]),
              Track("running", [(130.0, 130.0), (300.0, 130.0)]), Track("running", [(300.0, 130.0), (470.0, 130.0)]),
              Track("points", [(470.0, 100.0), (500.0, 115.0)]), Track("points", [(470.0, 130.0), (500.0, 115.0)]),
              Track("running", [(500.0, 115.0), (600.0, 115.0)])]
    labels = [Label("UP FAST", 300, 94, 6), Label("UP SLOW", 400, 136, 6), Label("LEFTON", 50, 90, 8),
              Label("RIGHTON", 550, 90, 8)]
    return MapPage(0, 700, 300, "Lines 1", tracks, labels)


def test_a_train_keeps_to_the_line_it_is_booked_on():
    from rstools.trackmap.running import TrackGraph
    g = TrackGraph(_fast_and_slow())
    assert sorted(g.names.values()) == [("Up", "Fast"), ("Up", "Slow"), ("Up", "Slow")]   # carried along the slow
    a, b = (20.0, 115.0), (580.0, 115.0)
    assert all(y == 130.0 for x, y in g.path(a, b, ("Up", "Slow")) if 130 <= x <= 470)
    assert all(y == 100.0 for x, y in g.path(a, b, ("", "Fast")) if 130 <= x <= 470)
    assert g.path(a, b)[0] == a and g.path(a, b)[-1] == b                  # no line given: the shortest


def test_a_vpt_line_code_puts_the_moving_train_on_its_line():
    from rstools.trackmap.route import Point, Route
    from rstools.trackmap.running import Places, TrackGraph, locate
    page = _fast_and_slow()
    places = Places(page, TrackGraph(page))
    for code, y in (("SL", 130.0), ("FL", 100.0)):
        r = Route("1A01XX", "", "", {0}, [Point("LEFTON", "Lefton", None, 3600, line=code),
                                          Point("RIGHTON", "Righton", 4200, None)])
        run = locate(r, 3900, places)
        assert run is not None and run.moving and run.front[1] == y, (code, run)


def test_a_train_never_turns_back_through_a_set_of_points():
    from rstools.trackmap.running import TrackGraph
    page = MapPage(0, 700, 300, "V", [Track("running", [(0.0, 100.0), (600.0, 100.0)]),
                                      Track("points", [(300.0, 100.0), (250.0, 70.0)]),
                                      Track("siding", [(250.0, 70.0), (50.0, 70.0)])])
    g = TrackGraph(page)
    p, q = (100.0, 100.0), (100.0, 70.0)
    assert g._run(p, q) == []                       # only by reversing at the points: no way a train runs ...
    assert g.path(p, q) == [p, q]                   # ... and the way back round is far longer: straight across
    ok = MapPage(0, 700, 300, "Y", [Track("running", [(0.0, 100.0), (600.0, 100.0)]),
                                    Track("points", [(200.0, 100.0), (250.0, 70.0)]),
                                    Track("siding", [(250.0, 70.0), (500.0, 70.0)])])
    assert TrackGraph(ok)._run((100.0, 100.0), (400.0, 70.0)) == [(100.0, 100.0), (200.0, 100.0), (250.0, 70.0),
                                                                    (400.0, 70.0)]


def test_a_crossover_stopping_short_of_its_line_is_joined():
    from rstools.trackmap.pdfmap import _join_crossovers
    tracks = [{"kind": "running", "pts": [(0.0, 100.0), (400.0, 100.0)]},
              {"kind": "running", "pts": [(0.0, 130.0), (400.0, 130.0)]},
              {"kind": "points", "pts": [(150.0, 100.0), (194.0, 126.0)]},      # stops 4 short of the lower line
              {"kind": "points", "pts": [(300.0, 100.0), (310.0, 106.0)]}]      # points at nothing near
    _join_crossovers(tracks)
    end = tracks[2]["pts"][-1]
    assert abs(end[1] - 130.0) < 0.01 and 196 < end[0] < 202 and tracks[2]["pts"][0] == (150.0, 100.0)
    assert tracks[3]["pts"] == [(300.0, 100.0), (310.0, 106.0)]


def test_text_written_in_runs_over_each_other_is_read_in_order():
    from rstools.trackmap.pdfmap import _interleaved

    def run(text, x0, y=10.0, w=3.0, h=5.0):
        chars = list(text)
        boxes, x = [], x0
        for c in chars:
            if c != " ":
                boxes.append((x, y, x + w, y + h))
            x += w
        return chars, boxes
    runs = [run("NO      CARS", 0.0), run(".1 12", 6.0), run("390yds", 60.0)]
    got = _interleaved(runs)
    assert ["".join(c) for c, _b in got] == ["NO.1 12 CARS", "390yds"]
    assert _interleaved([run("PLAT 1", 0.0), run("PLAT 2", 0.0, y=20.0)]) == []       # two lines: as read


def test_road_numbers_written_with_cars_and_yards_are_read():
    from rstools.trackmap.scene import _ROAD_NO
    for text in ("NO.1 12 CARS 390yds elec.", "NO. 2 SIDING 410yds elec.", "NO.4 12 CARS", "No. 3", "Road 3"):
        assert _ROAD_NO.match(text), text
    assert not _ROAD_NO.match("390yds elec.")


def test_sidings_drawn_at_a_slant_and_beside_a_running_lines_name_keep_their_roads():
    from rstools.trackmap.scene import sidings_of
    slant = [Track("siding", [(100.0 - 7 * i, 60.0 + 12 * i), (220.0 - 7 * i, 130.0 + 12 * i)]) for i in range(3)]
    ladder = Track("siding", [(100.0, 60.0), (140.0, 84.0)])
    page = MapPage(0, 600, 400, "S", slant + [ladder, Track("running", [(40.0, 120.0), (400.0, 330.0)])],
                   [Label("DOWN BRANCH SIDINGS", 160, 40, 6)])
    sid = sidings_of(page, page.labels[0], page.tracks, "Horsham Down Sidings")
    assert len(sid.roads) == 3 and ladder not in sid.roads
    roads = [Track("siding", [(300.0, 100.0 + 13 * i), (500.0, 100.0 + 13 * i)]) for i in range(2)]
    page = MapPage(0, 600, 400, "C", roads + [Track("running", [(200.0, 150.0), (600.0, 150.0)])],
                   [Label("CARRIAGE SIDINGS", 400, 80, 6), Label("DOWN LOOP", 400, 120, 6)])
    assert len(sidings_of(page, page.labels[0], page.tracks, "Horsham Carriage Sidings").roads) == 2


def test_a_book_drawing_its_lines_as_thin_filled_bands_is_read(tmp_path):
    """The Wessex book: running lines drawn as thin filled bands in blue and grey (not strokes), bays as long red
    lines, station names underlined in blue. Its lines are read as running lines and its bays as roads; the
    underline under a name is not a line."""
    import pytest
    pytest.importorskip("reportlab")
    pytest.importorskip("pypdfium2")
    from reportlab.lib.colors import Color
    from reportlab.pdfgen import canvas
    from rstools.trackmap.pdfmap import read_page_layout
    path = str(tmp_path / "wessex.pdf")
    c = canvas.Canvas(path, pagesize=(842, 595))
    blue, grey = Color(0, 120 / 255, 190 / 255), Color(118 / 255, 118 / 255, 118 / 255)
    for i, y in enumerate((300, 320, 340, 360, 380, 400)):
        c.setFillColor(blue if i % 2 else grey)
        c.rect(60, 595 - y, 700, 0.8, fill=1, stroke=0)             # the lines, as filled bands
    c.setFillColor(blue)
    c.rect(60, 595 - 250, 120, 0.8, fill=1, stroke=0)              # (a fourth blue band, a short line)
    c.setStrokeColor(Color(51 / 255, 204 / 255, 51 / 255))         # sidings, stroked as in the other books
    for i in range(8):
        c.line(500, 595 - 450 - 10 * i, 760, 595 - 450 - 10 * i)
    c.setStrokeColor(Color(241 / 255, 51 / 255, 56 / 255))
    c.setLineWidth(1.0)
    p = c.beginPath()                                               # a bay: level, then down to the line
    p.moveTo(200, 595 - 200)
    p.lineTo(400, 595 - 200)
    p.lineTo(440, 595 - 300)
    c.drawPath(p, stroke=1, fill=0)
    c.setFillColor(Color(0, 0, 0))
    c.setFont("Helvetica", 12)
    c.drawString(300, 595 - 100, "PORTSMOUTH")
    c.setFillColor(blue)
    c.rect(300, 595 - 104, 80, 0.8, fill=1, stroke=0)               # the name underlined
    c.showPage()
    c.save()
    got = read_page_layout(path, 0)
    running = [t for t in got["tracks"] if t["kind"] == "running"]
    level = [t for t in running if abs(t["pts"][0][1] - t["pts"][-1][1]) < 1.5 and min(p[0] for p in t["pts"]) < 100
             and max(p[0] for p in t["pts"]) > 700]
    assert len(level) >= 6                                          # the six lines
    assert not any(abs(t["pts"][0][1] - 104) < 3 for t in running)  # not the underline
    assert any(t["pts"][0][1] == pytest.approx(200, abs=1.5) or t["pts"][-1][1] == pytest.approx(200, abs=1.5)
               for t in running)                                    # the bay is a road


def test_an_islands_two_platforms_in_one_label_are_two_labels(tmp_path):
    """'P3 P4' (Clapham Junction) and 'Plat 4 Plat 5' (Lewes) name the two sides of an island: two labels, the first
    a touch above the second, so the first takes the track above and the second the one below."""
    import pytest
    pytest.importorskip("reportlab")
    pytest.importorskip("pypdfium2")
    from reportlab.pdfgen import canvas
    from rstools.trackmap.pdfmap import read_page_layout
    path = str(tmp_path / "island.pdf")
    c = canvas.Canvas(path, pagesize=(842, 595))
    c.setFont("Helvetica", 6)
    c.drawString(300, 300, "P3 P4")
    c.drawString(500, 300, "Plat 12")
    c.showPage()
    c.save()
    labels = {lb["text"]: lb for lb in read_page_layout(path, 0)["labels"]}
    assert set(labels) == {"P3", "P4", "Plat 12"}
    assert labels["P3"]["x"] < labels["P4"]["x"] and labels["P3"]["y"] < labels["P4"]["y"]


def test_a_signal_written_by_its_number_alone_is_found_and_drawn_as_a_signal():
    from rstools.trackmap.scene import label_for, match_roads
    page = MapPage(0, 600, 400, "CP", [Track("running", [(100.0, 200.0), (500.0, 200.0)])],
                   [Label("CRYSTAL PALACE", 300, 100, 9), Label("167", 250, 192, 5), Label("1678", 400, 192, 5)])
    key = ("CRYS167", "")
    got = label_for(key, "Crystal Palace Vc167", "Crystal Palace", page.labels, (300, 100))
    assert got is not None and got.text == "167"
    roads = match_roads(page, [key], {"CRYS167": "Crystal Palace Vc167"}, "Crystal Palace", tiplocs=["CRYS167"])
    assert roads[key].signal


def test_the_wash_road_row_found_wrong_is_dropped_from_a_users_list():
    from rstools.trackmap.mapnames import _stale
    assert _stale("LTLHWSR", "CARRIAGE WASHING MACHINE") and not _stale("LTLHWSR", "WASHING")


def test_an_overview_page_is_never_the_page_of_a_place():
    from rstools.trackmap.engine import _candidates, overview
    names = [Label(f"STATION {i}", 10 + i, 10 + i, 5) for i in range(300)] + [Label("ORPINGTON", 400, 300, 9)]
    lines = [Track("running", [(0.0, 200.0 + 20 * i), (800.0, 200.0 + 20 * i)]) for i in range(5)]
    index = MapPage(2, 842, 595, "", lines, names)            # (a few lines of a key: not a drawing)
    real = MapPage(30, 842, 595, "Kent 28", lines, [Label("ORPINGTON", 400, 100, 12)] + names[:20])
    assert overview(index) and not overview(real)
    assert [p.title for _r, _n, p in _candidates({"Kent": [index, real]}, "Orpington", ["ORPNGTN"])] == ["Kent 28"]


def test_the_coverage_report_names_the_page_a_road_is_on_when_not_the_best_one(tmp_path, monkeypatch):
    from rstools.trackmap import engine
    from rstools.trackmap.follow import coverage_summary
    rows = [engine.Cover("Cambridge", 10, 3, 2, "Anglia", "Page 46", ["Cambridge Reception Sdgs (on Page 47)"], 1)]
    text, _lines = coverage_summary(rows, "x.xlsx")
    assert "(1 more platforms / roads on another page)" in text
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    path = engine.save_coverage(rows, str(tmp_path), 0)
    import openpyxl
    ws = openpyxl.load_workbook(path).active
    assert [c.value for c in ws[1]][-2:] == ["On other pages", "Not on this page"]
    assert ws["G2"].value == 1 and "on Page 47" in ws["H2"].value


def test_a_crossover_in_two_halves_is_one_line():
    """Sussex 44's 1517A/B: two curved halves, the straight middle of the S left out as too short for track."""
    from rstools.trackmap.pdfmap import _join_split_crossovers
    first = {"kind": "points", "pts": [(369.2, 193.1), (372.6, 193.1), (382.1, 195.8), (385.0, 197.5)]}
    second = {"kind": "points", "pts": [(392.4, 205.1), (395.2, 206.8), (404.5, 209.5), (407.9, 209.5)]}
    apart = {"kind": "points", "pts": [(500.0, 300.0), (520.0, 300.0)]}         # runs another way: left alone
    tracks = [first, second, apart]
    _join_split_crossovers(tracks)
    assert len(tracks) == 2 and tracks[0]["pts"][0] == (369.2, 193.1) and tracks[0]["pts"][-1] == (407.9, 209.5)


def test_an_s_curve_crossover_ending_level_beside_its_lines_is_joined():
    from rstools.trackmap.pdfmap import _join_curved_crossovers
    up = {"kind": "running", "pts": [(0.0, 100.0), (400.0, 100.0)]}
    down = {"kind": "running", "pts": [(0.0, 130.0), (400.0, 130.0)]}
    s_curve = {"kind": "points", "pts": [(150.0, 103.0), (160.0, 103.5), (175.0, 115.0), (190.0, 126.5),
                                         (200.0, 127.0)]}                    # 3 points short of each line
    siding = {"kind": "points", "pts": [(250.0, 104.0), (300.0, 104.0), (310.0, 104.0)]}   # beside one line only
    tracks = [up, down, s_curve, siding]
    _join_curved_crossovers(tracks)
    assert s_curve["pts"][0] == (150.0, 100.0) and s_curve["pts"][-1] == (200.0, 130.0)
    assert len(siding["pts"]) == 3


def test_a_tunnel_drawn_dashed_joins_its_two_lines():
    from rstools.trackmap.pdfmap import _join_tunnels
    west = {"kind": "running", "pts": [(0.0, 300.0), (100.0, 300.0)]}
    east = {"kind": "running", "pts": [(160.0, 300.0), (300.0, 300.0)]}
    other = {"kind": "running", "pts": [(400.0, 300.0), (500.0, 300.0)]}   # further on: not joined to west too
    dashes = [[(110.0, 300.0), (120.0, 300.0)], [(130.0, 300.0), (140.0, 300.0)], [(145.0, 300.0), (152.0, 300.0)]]
    tracks = [west, east, other]
    _join_tunnels(tracks, dashes)
    assert tracks[3:] == [{"kind": "running", "pts": [(100.0, 300.0), (160.0, 300.0)]}]
    tracks = [west, east]
    _join_tunnels(tracks, dashes[:1])                                      # one dash is not a tunnel
    assert len(tracks) == 2


def test_a_signalling_panels_name_is_not_the_place():
    """'Three Bridges' over '"T"' and 'Panel 6' on another station's page names the panel, not Three Bridges."""
    from rstools.trackmap.pdfmap import page_rank
    from rstools.trackmap.scene import anchor_of
    lines = [Track("running", [(0.0, 200.0 + 20 * i), (800.0, 200.0 + 20 * i)]) for i in range(5)]
    panel = MapPage(7, 842, 595, "Sussex 7", lines, [Label("Three Bridges", 500, 400, 12), Label('"T"', 500, 414, 12),
                                                      Label("Panel 6", 500, 428, 12), Label("SELHURST", 300, 100, 12)])
    own = MapPage(19, 842, 595, "Sussex 19", lines, [Label("THREE BRIDGES", 340, 47, 12)])
    assert panel.panels[0] and not panel.panels[3]
    assert anchor_of(panel, "Three Bridges") is None and anchor_of(own, "Three Bridges") == (340, 47)
    assert page_rank(panel, "Three Bridges") > 1 and page_rank(own, "Three Bridges") == 0
    assert anchor_of(panel, "Selhurst") == (300, 100)


def test_a_line_drawn_twice_is_known_by_the_copy_the_page_names():
    from rstools.trackmap.running import TrackGraph
    page = MapPage(0, 700, 300, "Twice", [Track("running", [(0.0, 100.0), (600.0, 100.0)]),     # the band
                                          Track("running", [(0.0, 100.0), (600.0, 100.0)])],    # the line on it
                   [Label("DOWN SLOW", 300, 94, 6)])
    g = TrackGraph(page)
    i, j = g._ids[(0, 200)], g._ids[(1200, 200)]
    assert g.names[g.edge_line[g._pair[(i, j)]]] == ("Down", "Slow")


def test_a_depot_named_after_its_town_is_not_the_station():
    """Kent 10: 'Gillingham' over '(Carriage Servicing Depot)' is the depot; the station is GILLINGHAM by its
    platforms."""
    from rstools.trackmap.scene import anchor_of, own_platforms
    lines = [Track("running", [(0.0, 150.0 + 20 * i), (800.0, 150.0 + 20 * i)]) for i in range(5)]
    labels = [Label("GILLINGHAM", 245, 97, 9), Label("Plat 3", 267, 140, 5), Label("Plat 1", 261, 184, 5),
              Label("Gillingham", 419, 533, 11), Label("Servicing Depot)", 448, 547, 11)]
    page = MapPage(16, 842, 595, "Kent 10", lines, labels)
    assert anchor_of(page, "Gillingham (Kent)") == (245, 97)
    assert ("3", "") in own_platforms(page.labels, (245, 97))


def test_a_names_row_may_put_one_road_of_a_station_on_a_platform(tmp_path, monkeypatch):
    """Reigate's road DPL (Down Passenger Loop) is platform 2: the built-in row 'REIGATE DPL' -> 'Plat 2'."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap.mapnames import map_label, road_platform
    from rstools.trackmap.scene import match_roads
    assert road_platform("REIGATE", "Reigate", "DPL") == "2" and road_platform("REIGATE", "Reigate", "1") == ""
    assert map_label("REIGATE", "Reigate", "DPL") == "Plat 2" and map_label("REIGATE", "Reigate", "1") == ""
    assert map_label("HORSTLS", "Horsham Thameslink Sidings") == "FIELD"
    lines = [Track("running", [(0.0, 200.0), (800.0, 200.0)]), Track("running", [(0.0, 240.0), (800.0, 240.0)])]
    page = MapPage(0, 842, 595, "Sussex 63", lines, [Label("REIGATE", 300, 120, 12), Label("Plat 1", 300, 194, 5),
                                                     Label("Plat 2", 300, 246, 5)])
    roads = match_roads(page, [("REIGATE", "DPL")], {"REIGATE": "Reigate"}, "Reigate", tiplocs=["REIGATE"])
    assert roads[("REIGATE", "DPL")].pts[0][1] == 240.0


def test_numbered_roads_of_a_line_named_alone_are_on_that_line():
    """'Letchworth Arrival / Departure Road', drawn as one running line, is roads 1 and 2 of Letchworth A/D Line."""
    from rstools.trackmap.scene import match_roads
    lines = [Track("running", [(100.0, 125.0), (700.0, 125.0)]), Track("running", [(100.0, 300.0), (700.0, 300.0)])]
    page = MapPage(77, 842, 595, "", lines, [Label("LETCHWORTH", 400, 30, 12),
                                             Label("3800 < Letchworth Arrival / Departure Road >", 538, 118, 5)])
    keys = [("LTCEADL", "1"), ("LTCEADL", "2")]
    roads = match_roads(page, keys, {"LTCEADL": "Letchworth A/D Line"}, "Letchworth", tiplocs=["LTCEADL"])
    assert set(roads) <= set(keys) and roads and all(r.pts[0][1] == 125.0 for r in roads.values())


def test_a_tunnel_between_lines_drawn_as_bands_joins_them():
    """Clayton Tunnel (Sussex 23): the lines either side are bands, whose outline leaves a 1.3 pt stub across each
    line's first point; the tunnel's dashes between them join the two all the same."""
    from rstools.trackmap.pdfmap import _join_tunnels
    tracks = [{"kind": "running", "pts": [(65.7, 310.5), (65.7, 311.8), (358.4, 310.6)]},
              {"kind": "running", "pts": [(446.1, 310.5), (446.1, 311.8), (587.3, 310.5)]}]
    dashes = [[(366.7, 311.0), (372.2, 311.0)], [(377.7, 311.0), (383.9, 311.0)], [(390.5, 311.0), (397.4, 311.0)]]
    _join_tunnels(tracks, dashes)
    assert len(tracks) == 3 and {tracks[2]["pts"][0][0], tracks[2]["pts"][-1][0]} == {358.4, 446.1}
