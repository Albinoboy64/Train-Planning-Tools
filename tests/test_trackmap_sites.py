"""Track map places the maps name in ways the reader missed: a name the PDF broke off mid-word ('UP CARR' + 'IAGE
SIDING'), sidings drawn in other shades of green on a page with few lines, and the other rounds' open places.
Synthetic pages only."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.trackmap.pdfmap import Label, MapPage, Track  # noqa: E402


def _run(text, x0, y=10.0, w=3.0, h=5.0):
    chars = list(text)
    boxes, x = [], x0
    for c in chars:
        if c != " ":
            boxes.append((x, y, x + w, y + h))
        x += w
    return chars, boxes


def test_a_name_the_pdf_broke_off_mid_word_is_one_label():
    from rstools.trackmap.pdfmap import _rejoin_words
    runs = [_run("UP CARR ", 0.0), _run("2", 400.0, y=30.0), _run("IAGE SIDING", 21.5)]
    assert ["".join(c).strip() for c, _b in _rejoin_words(runs)] == ["UP CARRIAGE SIDING", "2"]
    # never a name and the signal written next to it, two numbers, or a word on another line or size
    for second in (_run("AD2047", 21.5), _run("12", 21.5), _run("IDGE", 21.5, y=20.0), _run("IDGE", 21.5, h=9.0),
                   _run("IDGE", 30.0)):
        assert len(_rejoin_words([_run("JUBILEE", 0.0), second])) == 2
    assert len(_rejoin_words([_run("TONBR", 0.0), _run("IDGE", 15.5)])) == 1
    assert len(_rejoin_words([_run("1137", 0.0), _run("2509", 12.5)])) == 2


def _few_lines_page(path, siding=True):
    """A page in the Sussex book's style with only five lines in KINDS' grey, and a siding in another green."""
    from reportlab.lib.colors import Color
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(path, pagesize=(842, 595))
    c.setLineWidth(1.5)
    c.setStrokeColor(Color(90 / 255, 92 / 255, 93 / 255))
    for i in range(5):
        c.line(60, 595 - 300 - 20 * i, 780, 595 - 300 - 20 * i)
    if siding:
        c.setLineWidth(1.0)
        c.setStrokeColor(Color(73 / 255, 183 / 255, 73 / 255))
        c.line(260, 595 - 250, 390, 595 - 250)
    c.setStrokeColor(Color(150 / 255, 60 / 255, 150 / 255))      # a purple frame round a strip of the page
    c.rect(40, 595 - 420, 760, 150, fill=0, stroke=1)
    c.rect(500, 595 - 240, 100, 8, fill=0, stroke=1)               # and a platform
    c.showPage()
    c.save()


def test_a_thin_line_books_page_with_few_lines_keeps_its_sidings(tmp_path):
    """Dorking (Sussex 37): a page of a book drawn in thin lines, with few lines in KINDS' colours, keeps the
    siding drawn in another shade of green once the book is known to be drawn so; a page alone is read as before."""
    import pytest
    pytest.importorskip("reportlab")
    pytest.importorskip("pypdfium2")
    from rstools.trackmap.pdfmap import SHADED, THIN, read_page_layout
    path = str(tmp_path / "few.pdf")
    _few_lines_page(path)
    alone = read_page_layout(path, 0)
    assert alone[SHADED] and not alone[THIN]
    assert not any(t["kind"] == "siding" for t in alone["tracks"])
    book = read_page_layout(path, 0, None, True)
    assert [t["pts"][0][1] for t in book["tracks"] if t["kind"] == "siding"] == [pytest.approx(250, abs=0.5)]
    plats = [t["pts"] for t in book["tracks"] if t["kind"] == "platform"]
    assert plats and all(max(p[1] for p in q) - min(p[1] for p in q) < 10 for q in plats)        # not the frame


def test_only_a_book_drawn_mostly_in_thin_lines_reads_its_other_pages_again():
    from rstools.trackmap.pdfmap import SHADED, THIN, _thin_style

    def page(i, thin, shaded=False, tracks=True):
        return {"index": i, "tracks": [{"kind": "running"}] if tracks else [], THIN: thin, SHADED: shaded}
    asked = []

    def again(indexes):
        asked.append(list(indexes))
        return [{"index": i, "tracks": ["again"]} for i in indexes]
    got = _thin_style([page(0, True), page(1, True), page(2, False, True), page(3, False, tracks=False)], again)
    assert asked == [[2]] and got[2]["tracks"] == ["again"] and all(THIN not in p and SHADED not in p for p in got)
    asked.clear()
    got = _thin_style([page(0, True), page(1, False, True), page(2, False, True)], again)    # a strip book: as read
    assert asked == [] and [p["tracks"] for p in got] == [[{"kind": "running"}]] * 3


def test_another_stations_page_never_names_a_siding_by_generic_or_another_places_words():
    """Brighton Down Siding 1 is not Sussex 27's '1 DOWN', St. Albans Centre Sidings not the LNW book's
    'Princess Royal Distribution Centre', Letchworth C.S.D not 'Station Siding' - on pages not naming the place.
    Where the page names the place, and for a label with the whole name, it is found as before."""
    from rstools.trackmap.scene import label_for
    labels = [Label("1 DOWN", 730, 128, 4.5), Label("([PRDC] Princess Royal Distribution Centre)", 462, 524, 5),
              Label("ECM1 3902 Station Siding", 120, 238, 3)]
    assert label_for(("BRGHTTY", "1N"), "Brighton Down Siding", "Brighton", labels) is None
    assert label_for(("STALBCS", ""), "St. Albans Centre Sidings", "St. Albans", labels) is None
    assert label_for(("LTCEMUS", ""), "Letchworth C.S.D", "Letchworth Garden City", labels) is None
    whole = [Label("CENTRE SIDINGS", 300, 300, 5)]
    assert label_for(("STALBCS", ""), "St. Albans Centre Sidings", "St. Albans", whole) is whole[0]
    named = [Label("ST. ALBANS", 300, 200, 9), Label("Distribution Centre", 320, 260, 5)]
    assert label_for(("STALBCS", ""), "St. Albans Centre Sidings", "St. Albans", named, (300, 200)) is named[1]


def test_dorkings_down_siding_is_the_siding_under_its_exit_signal(tmp_path, monkeypatch):
    """Dorking Down Siding: the one siding at Dorking, unnamed on Sussex 37; the built-in row ties it to its exit
    signal CBK27, which stands on it (the platform line beside it is not the siding)."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap.mapnames import map_label
    from rstools.trackmap.scene import match_roads
    assert map_label("DORKDSG", "Dorking Down Siding") == "CBK27"
    tracks = [Track("siding", [(266.0, 320.0), (390.0, 320.0)]), Track("running", [(256.0, 340.0), (440.0, 358.0)]),
              Track("running", [(69.0, 360.0), (440.0, 358.0)])]
    page = MapPage(43, 842, 595, "Sussex 37", tracks, [Label("DORKING", 331, 281, 9), Label("CBK27", 361, 309, 4.5),
                                                       Label("Platform 3", 325, 346, 4.4)])
    roads = match_roads(page, [("DORKDSG", "")], {"DORKDSG": "Dorking Down Siding"}, "Dorking", tiplocs=["DORKING"])
    road = roads[("DORKDSG", "")]
    assert {p[1] for p in road.pts} == {320.0} and not road.signal


def test_a_platform_named_on_two_lines_is_one_label_and_found_below_a_strips_heading():
    """Bowes Park (LNE book): 'Platform' over '2' and '1' over 'Platform' inside the island, the station named at the
    top of its strip 380 pt above: platforms 2 and 1, each on its own line; another station's platforms off to the
    side are not Bowes Park's."""
    from rstools.trackmap.pdfmap import _stacked_platforms
    from rstools.trackmap.scene import own_platforms

    def lab(text, x, y):
        return {"text": text, "x": x, "y": y, "size": 4.4}
    got = _stacked_platforms([lab("Bowes Park", 615, 21), lab("Platform", 627.1, 417.1), lab("2", 627.0, 423.8),
                              lab("1", 627.3, 455.1), lab("Platform", 628.4, 461.8), lab("2", 200, 300)])
    assert [g["text"] for g in got] == ["Bowes Park", "Platform 2", "Platform 1", "2"]
    assert [g["y"] for g in got[1:3]] == [420.5, 458.5]
    assert [g["text"] for g in _stacked_platforms([lab("Platform", 100, 100), lab("2", 100, 120)])] == ["Platform", "2"]
    labels = [Label(g["text"], g["x"], g["y"], 4.4) for g in got] + [Label("Platform 3", 190, 240, 4.4)]
    mine = own_platforms(labels, (614.9, 40.1))
    assert set(mine) == {("2", ""), ("1", "")} and mine[("2", "")].y == 420.5
    near = own_platforms(labels + [Label("Platform 1", 600, 120, 4.4)], (614.9, 40.1))
    assert set(near) == {("1", "")} and near[("1", "")].y == 120          # one in reach: as before


def test_long_level_red_lines_away_from_the_lines_are_roads():
    """Roads drawn in pale red (Ramsgate's carriage shed roads, Southampton's Up Goods Loop): sidings. A red line
    along a running line (its second drawing), across most of the page (a frame), slanting (a crossover) or closed
    (a box) stays as it is; a red platform box beside a road is never pulled open by the ends joined."""
    from rstools.trackmap.pdfmap import _red_roads, _snap_ends
    tracks = [{"kind": "running", "pts": [(50.0, 300.0), (790.0, 300.0)]},
              {"kind": "points", "pts": [(90.0, 224.0), (243.0, 224.0)]},                  # the loop
              {"kind": "points", "pts": [(300.0, 300.5), (500.0, 300.5)]},                 # along the line
              {"kind": "points", "pts": [(20.0, 500.0), (800.0, 500.0)]},                  # a frame
              {"kind": "points", "pts": [(243.0, 224.0), (300.0, 300.0)]},                 # a crossover (short)
              {"kind": "points", "pts": [(400.0, 100.0), (520.0, 160.0)]},                 # slanting
              {"kind": "points", "pts": [(600.0, 200.0), (720.0, 200.0), (720.0, 210.0), (600.0, 210.0),
                                         (600.0, 200.0)]}]                                 # a red box
    _red_roads(tracks, 842.0)
    assert [t["kind"] for t in tracks] == ["running", "siding", "points", "points", "points", "points", "points"]
    box = [(300.0, 226.5), (360.0, 226.5), (360.0, 236.0), (300.0, 236.0), (300.0, 226.5)]
    tracks = [{"kind": "siding", "pts": [(90.0, 224.0), (400.0, 224.0)]}, {"kind": "points", "pts": list(box)}]
    _snap_ends(tracks)
    assert tracks[1]["pts"] == box


def test_a_names_row_may_put_a_location_at_a_station(tmp_path, monkeypatch):
    """'Southampton Up Goods Loop' (a town with several stations): the built-in row 'Up Goods Loop @ Southampton
    Central' puts it at Southampton Central, found there by the label Up Goods Loop."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap.mapnames import map_label, map_place
    from rstools.trackmap.occupancy import parent_of, place_locations
    from rstools.trackmap.scene import match_roads
    locs = {"SOTON": "Southampton Central", "SOTPKWY": "Southampton Airport Parkway",
            "SOTOUGL": "Southampton Up Goods Loop", "SOTODGL": "Southampton Down Goods Lp"}
    assert map_place("SOTOUGL", "Southampton Up Goods Loop") == "Southampton Central"
    assert map_label("SOTOUGL", "Southampton Up Goods Loop") == "Up Goods Loop"
    assert map_place("SOTON", "Southampton Central") == ""
    assert parent_of(locs, "Southampton Up Goods Loop") == "Southampton Central"
    assert parent_of(locs, "Southampton Airport Parkway") == "Southampton Airport Parkway"
    assert place_locations(locs, "Southampton Central") == ["SOTODGL", "SOTON", "SOTOUGL"]
    tracks = [Track("siding", [(90.0, 224.0), (243.0, 224.0)]), Track("running", [(50.0, 245.0), (800.0, 245.0)]),
              Track("siding", [(48.0, 327.0), (244.0, 328.0)]), Track("running", [(50.0, 307.0), (800.0, 307.0)])]
    page = MapPage(31, 842, 595, "Wessex 30", tracks, [Label("SOUTHAMPTON CENTRAL", 470, 201, 9),
                                                       Label("Up Goods Loop", 173, 218, 4.5),
                                                       Label("Down Loop", 171, 322, 4.4)])
    keys = [("SOTOUGL", ""), ("SOTODGL", "")]
    roads = match_roads(page, keys, locs, "Southampton Central", tiplocs=["SOTON", "SOTOUGL", "SOTODGL"])
    assert roads[("SOTOUGL", "")].pts[0][1] == 224.0 and roads[("SOTODGL", "")].pts[0][1] in (327.0, 328.0)


def test_brightons_down_sidings_are_the_down_main_sidings_and_1n_1s_their_two_ends(tmp_path, monkeypatch):
    """Brighton Down Siding (Thameslink Top Yard) is the Down Main Sidings No. 1 and No. 2 (Sussex 24): roads 1N and
    1S are the north and south ends of No. 1 (the north end to the left, as the book draws London), and share its
    track; road 2 is No. 2. Bowes Park R.R.L. is its reversing siding."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap.mapnames import map_label
    from rstools.trackmap.scene import match_roads
    assert map_label("BRGHTTY", "Brighton Down Siding", "1S") == "No 1 Siding"
    assert map_label("BOWERRL", "Bowes Park R.R.L.") == "Reversing Siding"
    tracks = [Track("siding", [(504.0, 178.0), (675.0, 178.0)]), Track("siding", [(551.0, 160.0), (779.0, 160.0)]),
              Track("running", [(66.0, 197.0), (779.0, 197.0)])]
    page = MapPage(30, 842, 595, "Sussex 24", tracks, [Label("No 1 Siding", 627, 174, 4.5),
                                                       Label("No 2 Siding", 630, 156, 4.5)])
    keys = [("BRGHTTY", "1N"), ("BRGHTTY", "1S"), ("BRGHTTY", "2")]
    roads = match_roads(page, keys, {"BRGHTTY": "Brighton Down Siding"}, "Brighton", tiplocs=["BRGHTN"])
    north, south, two = (roads[k] for k in keys)
    assert north.track is south.track is tracks[0] and two.track is tracks[1]
    from rstools.trackmap.scene import _along

    def middle(r):
        return _along(r.pts, sum(r.extent) / 2)[0]
    assert middle(north) < 589.5 < middle(south)                           # each its own half, north to the left
    assert abs(north.extent[1] - north.extent[0] - 85.5) < 0.01 and two.extent == (0.0, 0.0)


def test_cricklewood_d_is_the_depot_exit_road_named_on_its_line(tmp_path, monkeypatch):
    """Cricklewood road D (line DER) is the Depot Exit Road, which the EM book names on the line itself: that line,
    not a siding just below its name."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap.mapnames import map_label
    from rstools.trackmap.scene import match_roads
    assert map_label("CRKLWD", "Cricklewood", "D") == "Depot Exit Road"
    assert map_label("CRKLWD", "Cricklewood", "1") == ""
    tracks = [Track("running", [(49.0, 385.0), (194.0, 385.0)]), Track("siding", [(110.0, 413.0), (166.0, 413.0)]),
              Track("running", [(42.0, 358.0), (800.0, 358.0)])]
    page = MapPage(13, 842, 595, "Page 14", tracks, [Label("Cricklewood Station", 80, 21, 4.4),
                                                     Label("Platform 1", 105, 364, 4.4),
                                                     Label("Depot Exit Road", 131, 385.1, 4.4)])
    roads = match_roads(page, [("CRKLWD", "D"), ("CRKLWD", "1")], {"CRKLWD": "Cricklewood"}, "Cricklewood",
                        tiplocs=["CRKLWD"])
    assert roads[("CRKLWD", "D")].track is tracks[0] and roads[("CRKLWD", "1")].track is tracks[2]


def test_victorias_carriage_holding_sidings_are_shown_with_victoria(tmp_path, monkeypatch):
    """Victoria C.H.S. (the London Victoria carriage holding sidings, Pugshole) is a place of its own by its name;
    the built-in row 'NO.# SIDING @ London Victoria' puts it with Victoria, so empty trains between the platforms
    and the sidings are drawn on Victoria's page (not from the station's name across the page)."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap.mapnames import map_label, map_place
    from rstools.trackmap.occupancy import place_locations
    locs = {"VICTRIE": "London Victoria", "VICTRIC": "London Victoria (C)", "VICTCS": "Victoria C.H.S."}
    assert map_place("VICTCS", "Victoria C.H.S.") == "London Victoria"
    assert map_label("VICTCS", "Victoria C.H.S.", "S2") == "NO.2 SIDING"
    assert place_locations(locs, "London Victoria") == ["VICTCS", "VICTRIC", "VICTRIE"]


def test_the_em_books_dash_dot_lines_are_running_lines_and_dashed_ones_sidings():
    """The EM book draws some slow lines in black dash-dot (Bedford North); the Anglia book draws sidings in black
    dashes (Cambridge). Dash-dot (four or more parts to the dashes) is a running line, plain dashes a siding."""
    from rstools.trackmap.pdfmap import _thick_kind
    assert _thick_kind((0, 0, 2), 2.0, 400.0, dashed=True, dash_dot=True) == "running"
    assert _thick_kind((0, 0, 2), 2.0, 400.0, dashed=True) == "siding"


def test_a_platform_label_with_its_number_written_larger_is_one_label():
    """Lewisham (Kent 23): 'PLATFORM' (2.6 pt) over a larger '4' (3.8 pt) inside the platform box."""
    from rstools.trackmap.pdfmap import _stacked_platforms
    got = _stacked_platforms([{"text": "PLATFORM", "x": 636.4, "y": 91.3, "size": 2.6},
                              {"text": "4", "x": 635.1, "y": 95.7, "size": 3.8}])
    assert [g["text"] for g in got] == ["PLATFORM 4"]


def test_a_road_number_inside_a_longer_label_is_read():
    """'220yds (Electrified) NO.1 SIDING 8 CARS' (one label, as the PDF writes it): road 1 of the sidings."""
    from rstools.trackmap.scene import _map_numbers
    roads = [Track("siding", [(494.0, 397.0), (738.0, 397.0)]), Track("siding", [(494.0, 414.0), (738.0, 414.0)])]
    page = MapPage(7, 842, 595, "Kent 1", roads, [Label("220yds (Electrified) NO.1 SIDING 8 CARS", 600, 393, 4.4),
                                                  Label("220yds (Electrified) NO.2 SIDING 8 CARS", 600, 410, 4.4)])
    assert _map_numbers(page, roads) == {1: 0, 2: 1}


def test_bedford_north_sidings_are_found_on_the_next_page_by_their_own_label(tmp_path, monkeypatch):
    """Bedford North Sidings is the EMU Stabling Siding off platform 1's north end, on the EM book's next page,
    which names Bedford only in 'Bedford North Junction': a page not naming the place counts for a location whose
    Map names label (with a word of its own) it writes as such - only for that location."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap.engine import choose_pages
    from rstools.trackmap.mapnames import map_label
    assert map_label("BEDFDNS", "Bedford North Sidings") == "EMU Stabling Siding"
    lines = [Track("running", [(40.0, 200.0 + 30 * i), (800.0, 200.0 + 30 * i)]) for i in range(4)]
    station = MapPage(31, 842, 595, "", lines, [Label("Bedford (Midland) Station", 692, 21, 5.6),
                                                Label("Platform 1", 708, 294, 4.4)])
    station.codes["BEDFDM"] = (692.0, 33.0)
    north = MapPage(32, 842, 595, "", [Track("running", [(53.0, 242.0), (110.0, 244.0)])] + lines[1:],
                    [Label("Bedford North Junction", 294, 21, 4.4), Label("EMU Stabling Siding", 85, 256, 4.4)])
    keys = [("BEDFDM", "1"), ("BEDFDNS", "")]
    names = {"BEDFDM": "Bedford", "BEDFDNS": "Bedford North Sidings"}
    picks = choose_pages({"EM": [station, north]}, "Bedford", keys, names, ["BEDFDM", "BEDFDNS"], {})
    found = {c.page.index: c.found for c in picks}
    assert found.get(32) == frozenset({("BEDFDNS", "")})


def test_a_depots_names_row_puts_its_badge_at_the_label_the_row_gives(tmp_path, monkeypatch):
    """Three Bridges Tilgate Sidings is a depot-like place (units counted, not drawn road by road); its badge was
    put by 'Three Bridges Depot' (another place) - now by the label its Map names row gives, TILGATE SIDINGS."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap.scene import match_roads
    lines = [Track("running", [(0.0, 200.0 + 20 * i), (800.0, 200.0 + 20 * i)]) for i in range(3)]
    page = MapPage(25, 842, 595, "Sussex 19", lines, [Label("THREE BRIDGES", 300, 100, 9),
                                                      Label("Three Bridges Depot", 632, 308, 6),
                                                      Label("TILGATE SIDINGS", 648, 374, 4.5)])
    roads = match_roads(page, [("THBDTGS", "S3")], {"THBDTGS": "Three BridgesTilgate Sdgs"}, "Three Bridges",
                        tiplocs=["THBDGS"], depots={"THBDTGS": ""})    # (its own name, run together)
    assert roads[("THBDTGS", "S3")].depot and roads[("THBDTGS", "S3")].pts[0] == (648, 374)


def test_st_albans_centre_sidings_and_letchworths_emu_sidings_have_rows(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap.mapnames import map_label
    assert map_label("STALBCS", "St. Albans Centre Sidings") == "Centre Siding"
    assert map_label("LTCEMUS", "Letchworth C.S.D") == "EMU Sidings"


def _fine_dots_page(path):
    """A strip-book page (LNE) with two thick running lines and, above them, sidings drawn as fine 0.5 pt red lines
    of round dots 5 pt apart (Letchworth EMU Sidings) and a short dotted tick."""
    from reportlab.lib.colors import Color
    from reportlab.pdfgen import canvas
    c = canvas.Canvas(path, pagesize=(842, 595))
    c.setStrokeColor(Color(1, 0.85, 0))
    c.setLineWidth(2.5)
    for y in (300, 330):
        c.line(60, 595 - y, 780, 595 - y)
    red = Color(238 / 255, 29 / 255, 35 / 255)
    c.setStrokeColor(red)
    c.setLineWidth(0.5)
    c.setDash([0.5, 0.5])
    for i in range(4):                                  # four roads, one dotted line each (shorter than a long
        c.line(300, 595 - (200 + 5 * i), 380, 595 - (200 + 5 * i))         # red road, _red_roads)
    c.line(600, 595 - 160, 600, 595 - 177)              # a 17 pt tick by a point machine: not a siding
    c.showPage()
    c.save()


def test_fine_red_dotted_lines_are_sidings_one_road_each(tmp_path):
    """Letchworth EMU Sidings (LNE book): each road a 0.5 pt red line of round dots (dash = gap = width), 5 pt from
    the next. Each is its own siding (not the other rail of one); a short dotted tick is not."""
    import pytest
    pytest.importorskip("reportlab")
    pytest.importorskip("pypdfium2")
    from rstools.trackmap.pdfmap import read_page_layout
    path = str(tmp_path / "dots.pdf")
    _fine_dots_page(path)
    page = read_page_layout(path, 0)
    sidings = sorted(round(t["pts"][0][1]) for t in page["tracks"] if t["kind"] == "siding")
    assert sidings == [200, 205, 210, 215]
    assert any(t["kind"] == "points" and round(t["pts"][0][0]) == 600 for t in page["tracks"])     # (the tick)


def test_a_short_red_line_with_a_roads_name_along_it_is_a_road():
    """Stewarts Lane's BERTHING SIDING No. 1 and No. 2 (Kent 3) are pale red lines of about 75 pt, each with its
    name written just above it: sidings, though shorter than RED_ROAD. A short red line with no such name, or
    another kind of name ('732A', a signal), stays points."""
    from rstools.trackmap.pdfmap import _red_roads
    tracks = [{"kind": "running", "pts": [(50.0, 300.0), (790.0, 300.0)]},
              {"kind": "points", "pts": [(309.0, 132.0), (386.0, 134.0)]},                 # No. 1
              {"kind": "points", "pts": [(315.0, 121.0), (385.0, 121.0)]},                 # No. 2
              {"kind": "points", "pts": [(500.0, 121.0), (575.0, 121.0)]},                 # named by a signal only
              {"kind": "points", "pts": [(600.0, 160.0), (675.0, 160.0)]},                 # no name
              {"kind": "points", "pts": [(700.0, 121.0), (730.0, 121.0)]}]                 # named, but 30 pt
    labels = [{"text": "BERTHING SIDING No. 1", "x": 363.0, "y": 131.1, "size": 4.5},
              {"text": "BERTHING SIDING No. 2", "x": 362.8, "y": 117.3, "size": 4.5},
              {"text": "732A", "x": 530.0, "y": 118.0, "size": 4.5},
              {"text": "UP SIDING", "x": 715.0, "y": 118.0, "size": 4.5}]
    _red_roads(tracks, 842.0, labels)
    assert [t["kind"] for t in tracks] == ["running", "siding", "siding", "points", "points", "points"]


def test_a_place_no_page_names_is_found_by_the_label_its_names_row_gives(tmp_path, monkeypatch):
    """Stewarts Lane Berthing Sid (STWTBS): no page names the place (Kent 3 names Stewarts Lane only in its lines'
    names), so the page writing its Map names label exactly (BERTHING SIDING No. 1 / No. 2) is its page."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap.engine import choose_pages
    from rstools.trackmap.mapnames import map_label
    assert map_label("STWTBS", "Stewarts Lane Berthing Sid", "S2") == "BERTHING SIDING No. 2"
    lines = [Track("running", [(40.0, 200.0 + 30 * i), (800.0, 200.0 + 30 * i)]) for i in range(4)]
    sidings = [Track("siding", [(309.0, 132.0), (386.0, 134.0)]), Track("siding", [(315.0, 121.0), (385.0, 121.0)])]
    other = MapPage(8, 842, 595, "", lines, [Label("Battersea Park", 400, 21, 5.6)])
    kent3 = MapPage(9, 842, 595, "", lines + sidings,
                    [Label("DOWN STEWARTS LANE", 317, 152, 4.5), Label("BERTHING SIDING No. 2", 362.8, 117.3, 4.5),
                     Label("BERTHING SIDING No. 1", 363, 131.1, 4.5)])
    keys = [("STWTBS", "S1"), ("STWTBS", "S2")]
    names = {"STWTBS": "Stewarts Lane Berthing Sid"}
    picks = choose_pages({"Kent": [other, kent3]}, "Stewarts Lane Berthing Sid", keys, names, ["STWTBS"], {})
    assert picks and picks[0].page.index == 9 and picks[0].found == frozenset(keys)


def test_two_locations_roads_along_one_drawn_line_each_take_their_own_stretch(tmp_path, monkeypatch):
    """Streatham Hill (Sussex 85): Up Siding West's NO. 2 SIDING is the head shunt of the line the map numbers NO.1
    of the Up Sidings (Streatham Hill Shed) past the fan's ladder, and the XML uses both at once. Shed S1 is that
    line (its number written on it, though Up Siding West's label is nearer), Up Siding W S1 and S2 are NO. 1 and
    NO. 2 SIDING, and S2 and Shed S1 each take their own side of the point halfway between their labels."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap.scene import match_roads
    tracks = [Track("running", [(40.0, 250.0), (800.0, 250.0)]),
              Track("siding", [(235.0, 277.0), (596.0, 276.0)]),               # NO. 1 SIDING
              Track("siding", [(279.0, 295.0), (549.0, 295.0)])]               # NO. 2 SIDING / Up Sidings NO.1
    tracks += [Track("siding", [(330.0 + 20 * i, 295.0 + 22 * i), (549.0, 295.0 + 22 * i)]) for i in range(1, 4)]
    labels = [Label("Streatham Hill", 396, 240, 6), Label("NO. 1 SIDING", 262, 272, 4.5),
              Label("NO. 2 SIDING", 262, 299, 4.5), Label("NO.1 12 CARS", 450, 292, 4.5)]
    labels += [Label(f"NO.{i + 1} 12 CARS", 450, 292 + 22 * i, 4.5) for i in range(1, 4)]
    labels.append(Label("Up Sidings", 401, 380, 6))
    page = MapPage(91, 842, 595, "", tracks, labels)
    keys = [("STRHSH", f"S{i}") for i in range(1, 5)] + [("STRHUSW", "S1"), ("STRHUSW", "S2")]
    names = {"STRHSH": "Streatham Hill Shed", "STRHUSW": "Streatham Hill Up Siding W"}
    used = {"STRHSH": ["S1", "S2", "S3", "S4"], "STRHUSW": ["S1", "S2"]}
    roads = match_roads(page, keys, names, "Streatham Hill", tiplocs=["STRHILL", "STRHSH", "STRHUSW"], used=used)
    assert set(roads) == set(keys)
    assert roads[("STRHUSW", "S1")].track is tracks[1]
    shed1, west2 = roads[("STRHSH", "S1")], roads[("STRHUSW", "S2")]
    assert shed1.track is tracks[2] and west2.track is tracks[2]
    assert [roads[("STRHSH", f"S{i}")].track for i in (2, 3, 4)] == tracks[3:6]

    def xs(r):
        lo, hi = r.extent
        from rstools.trackmap.scene import _along
        return sorted((_along(r.pts, lo)[0], _along(r.pts, hi)[0]))
    w_lo, w_hi = xs(west2)
    s_lo, s_hi = xs(shed1)
    assert w_lo < w_hi <= s_lo + 0.5 < s_hi and w_lo == 279.0 and s_hi == 549.0


def test_one_siding_given_with_no_road_and_as_sdg_is_one_road():
    """Epsom Down Siding is in the XML with no road and as 'SDG': both the DOWN SIDING, not one of them pushed onto
    the Up Siding's line; the Up Siding is then found on its own line."""
    from rstools.trackmap.scene import match_roads
    tracks = [Track("running", [(25.0, 215.0), (800.0, 215.0)]),
              Track("siding", [(186.0, 185.0), (287.0, 185.0)]),
              Track("siding", [(192.0, 246.0), (332.0, 246.0)])]
    page = MapPage(41, 842, 595, "", tracks, [Label("EPSOM", 400, 100, 8), Label("UP SIDING", 196, 173, 4.5),
                                              Label("DOWN SIDING (16 CARS)", 273, 252, 5.7)])
    keys = [("EPSMDS", ""), ("EPSMDS", "SDG"), ("EPSMUS", "SDG")]
    names = {"EPSMDS": "Epsom Down Siding", "EPSMUS": "Epsom Up Siding"}
    roads = match_roads(page, keys, names, "Epsom", tiplocs=["EPSM", "EPSMDS", "EPSMUS"])
    assert roads[("EPSMDS", "")].track is tracks[2] and roads[("EPSMDS", "SDG")].track is tracks[2]
    assert roads[("EPSMUS", "SDG")].track is tracks[1]


def test_an_islands_platforms_run_together_or_staggered_are_two_labels_at_their_own_heights():
    """'P 1P 2' (Beckenham Junction, Kent 5): an island's two platforms written with no space between, the second
    3.6 pt higher - two labels, each at its own height (P 2 the track above). Parts written level together keep the
    old rule (the first the track above); parts written along a slant or up the page (Sussex 66, 91) too."""
    from rstools.trackmap.pdfmap import _ISLAND, _part_heights
    two = _ISLAND.match("P 1P 2")
    assert two and (two.group(1), two.group(2)) == ("P 1", "P 2")
    assert _ISLAND.match("Plat 2Plat 3") and _ISLAND.match("P11P12") and not _ISLAND.match("P 1")
    # PDF boxes (x0, y0, x1, y1), y up the page, for the characters other than spaces
    raised = [(358.5, 284.0, 361.8, 288.3), (364.2, 284.0, 365.8, 288.4),
              (368.2, 287.6, 371.5, 291.9), (373.5, 287.6, 376.3, 291.9)]
    low, high = _part_heights(two, raised)
    assert high > low + 3                                       # P 2 higher up the page
    level = [(x, 284.0, x + 3, 288.3) for x in (358.5, 364.2, 368.2, 373.5)]
    assert _part_heights(two, level) is None
    slant = [(358.5 + 4 * i, 284.0 + 4 * i, 361.5 + 4 * i, 288.3 + 4 * i) for i in range(4)]
    assert _part_heights(two, slant) is None
    assert _part_heights(two, raised[:3]) is None               # characters not told apart


def test_a_names_row_may_put_a_location_with_no_platform_on_one(tmp_path, monkeypatch):
    """Beckenham Junction (C) has no platform in the XML: Southern's trains from Crystal Palace terminate in the
    platform 1 bay (the Up Bay), which its built-in row 'Plat 1' says; it is drawn there."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap.mapnames import road_platform
    from rstools.trackmap.scene import match_roads
    assert road_platform("BCKNMJC", "Beckenham Junction (C)", "") == "1"
    assert road_platform("BCKNMJC", "Beckenham Junction (C)", "3") == ""
    tracks = [Track("running", [(40.0, 270.0), (800.0, 270.0)]), Track("running", [(40.0, 282.0), (800.0, 282.0)]),
              Track("running", [(100.0, 306.0), (731.0, 306.0)])]                 # the Up Bay
    page = MapPage(93, 842, 595, "", tracks, [Label("BECKENHAM JUNCTION", 698, 171, 8), Label("Plat 2", 726, 293),
                                              Label("Plat 1", 724, 300), Label("UP BAY", 699, 312)])
    roads = match_roads(page, [("BCKNMJC", "")], {"BCKNMJC": "Beckenham Junction (C)"}, "Beckenham Junction (C)",
                        tiplocs=["BCKNMJC"])
    assert roads[("BCKNMJC", "")].track is tracks[2] and roads[("BCKNMJC", "")].platform


def test_a_row_of_at_station_alone_puts_a_location_on_that_stations_own_platforms(tmp_path, monkeypatch):
    """'Ashford International ASHF' (ASHFKY): the CRS code after the name kept the station from being found. Its
    built-in row '@ Ashford International' (no label of its own) makes it that station, on its own platforms."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap.mapnames import map_label, map_place
    from rstools.trackmap.scene import match_roads
    assert map_place("ASHFKY", "Ashford International ASHF") == "Ashford International"
    assert map_label("ASHFKY", "Ashford International ASHF", "1") == ""
    assert map_place("SOTOUGL", "Southampton Up Goods Loop") == "Southampton Central"     # (as before)
    assert map_label("SOTOUGL", "Southampton Up Goods Loop") == "Up Goods Loop"
    tracks = [Track("running", [(40.0, 387.0), (800.0, 387.0)]), Track("running", [(660.0, 404.0), (778.0, 404.0)])]
    page = MapPage(39, 842, 595, "", tracks, [Label("ASHFORD INTERNATIONAL", 712, 438, 9), Label("Plat 2", 759, 393),
                                              Label("Plat 1", 742, 397)])
    roads = match_roads(page, [("ASHFKY", "1")], {"ASHFKY": "Ashford International ASHF"}, "Ashford International",
                        tiplocs=["ASHFKY"])
    assert roads[("ASHFKY", "1")].label == "Plat 1" and roads[("ASHFKY", "1")].track is tracks[1]


def test_newhaven_marine_and_st_leonards_railway_engineering_have_rows(tmp_path, monkeypatch):
    """Newhaven Marine (Old Stn): the siding through the old Marine platform ('Marine Plat OOU', Sussex 73) where ECS
    from Newhaven Harbour reverse; St. Leonards Rly Eng Ltd: the Railway Engineering inspection shed (Kent 48)."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap.mapnames import map_label
    assert map_label("NEWHVNM", "Newhaven Marine (Old Stn)") == "Marine Plat OOU"
    assert map_label("STLNDEM", "St. Leonards Rly Eng Ltd") == "Railway Engineering"


def test_of_several_pages_writing_a_rows_label_the_one_naming_the_place_is_its_page(tmp_path, monkeypatch):
    """Coldham Lane Down Goods Lo (CLDHDGL): its row's label DOWN GOODS LOOP is written on many pages; the page that
    also writes Coldham Lane ('Coldhams Lane', the Cambridge Sidings page) is its page, whichever comes first."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap.engine import choose_pages
    lines = [Track("running", [(40.0, 130.0), (800.0, 130.0)]), Track("running", [(40.0, 176.0), (800.0, 176.0)]),
             Track("running", [(90.0, 85.0), (480.0, 85.0)]), Track("running", [(40.0, 300.0), (800.0, 300.0)])]
    elsewhere = MapPage(28, 842, 595, "", lines, [Label("DOWN GOODS LOOP", 327, 94, 4.4), Label("Ely", 400, 30, 8)])
    cambridge = MapPage(47, 842, 595, "", lines, [Label("DOWN GOODS LOOP", 327, 94, 4.4),
                                                  Label("Coldhams Lane Jn", 528, 198, 4.4)])
    picks = choose_pages({"Anglia": [elsewhere, cambridge]}, "Coldham Lane Down Goods Lo", [("CLDHDGL", "")],
                         {"CLDHDGL": "Coldham Lane Down Goods Lo"}, ["CLDHDGL"], {})
    assert picks[0].page.index == 47 and picks[0].found == frozenset({("CLDHDGL", "")})
    assert all(c.page.index != 28 for c in picks)


def test_a_junction_with_no_platform_is_at_its_name_not_a_nearby_stations_platforms():
    """Highbury Vale Jn (Kent 73): trains reverse there from Finsbury Park. A junction has no platforms; the
    platforms near its name are another station's (Plat 2, 7, 8), so it is placed by its name on the nearest line."""
    from rstools.trackmap.scene import match_roads
    tracks = [Track("running", [(391.0, 158.0), (424.0, 158.0)]), Track("running", [(60.0, 201.0), (800.0, 201.0)]),
              Track("running", [(60.0, 245.0), (800.0, 245.0)]), Track("running", [(60.0, 254.0), (800.0, 254.0)])]
    labels = [Label("Highbury Vale Jn", 425, 140, 6), Label("Plat 8", 365, 198), Label("Plat 7", 365, 248),
              Label("Plat 2", 365, 257)]
    page = MapPage(79, 842, 595, "", tracks, labels)
    roads = match_roads(page, [("HGHIBVJ", "")], {"HGHIBVJ": "Highbury Vale Jn"}, "Highbury Vale Jn",
                        tiplocs=["HGHIBVJ"])
    assert roads[("HGHIBVJ", "")].track is tracks[0]


def test_a_dotted_line_drawn_as_one_shape_of_small_dots_is_a_siding():
    """The WCML book draws sidings (Bedford's Jowett Sidings, Willesden's carriage sidings) as one filled shape made
    of small square dots in a row: the line through them. Longer bars (its dashed crossovers and goods lines),
    letters, or dots turning sharply are not."""
    from rstools.trackmap.pdfmap import _dash_bars

    def dot(x, y, d=1.5):
        return [(x, y), (x + d, y), (x + d, y + d), (x, y + d), (x, y)]
    row = [dot(100 + 2.7 * i, 200) for i in range(10)]
    line = _dash_bars(row + [[(130.0, 200.0)]])                  # (an empty sub-path between dots is passed over)
    assert line is not None and len(line) == 10
    assert abs(min(x for x, _y in line) - 100.75) < 0.3 and abs(max(x for x, _y in line) - 125.05) < 0.3
    assert _dash_bars([dot(100 + 9 * i, 200, 6) for i in range(5)]) is None            # dashes, not dots
    assert _dash_bars(row[:2]) is None                                                    # too few
    bent = [dot(100 + 2.7 * i, 200) for i in range(5)] + [dot(110.8 - 2.7 * i, 202.5) for i in range(5)]
    assert _dash_bars(bent) is None                                                       # doubling back


def test_a_roads_name_written_a_word_a_line_is_one_label():
    """'Run' / 'Round' / 'Siding' (Bedford St Johns, LNW book), 'Cripple' / 'Siding', 'Wandsworth' / 'Road': one
    label. Words side by side, or another size, are left as they are."""
    from rstools.trackmap.pdfmap import _stacked_roads
    labels = [{"text": "Run", "x": 764.7, "y": 149.6, "size": 3.8}, {"text": "Round", "x": 764.7, "y": 156.7,
                                                                      "size": 4.1},
              {"text": "Siding", "x": 764.7, "y": 164.4, "size": 4.1}, {"text": "Up", "x": 600, "y": 150, "size": 4},
              {"text": "Road", "x": 640, "y": 150, "size": 4}, {"text": "HEADING", "x": 300, "y": 90, "size": 9},
              {"text": "Loop", "x": 300, "y": 99, "size": 4}]
    got = sorted(lb["text"] for lb in _stacked_roads(labels))
    assert got == ["HEADING", "Loop", "Road", "Run Round Siding", "Up"]


def test_a_location_whose_rows_label_has_no_track_beside_it_is_marked_at_the_label(tmp_path, monkeypatch):
    """Bedford Jowett Run Round: its row's label 'Run Round Siding' is on the LNW book's Bedford page, but the line
    it names is drawn in a way the page's reading leaves out: a marker at the label (counted like a depot's
    units), rather than nothing. A label with no row, or a platform, is not marked."""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "appdata"))
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    from rstools.trackmap.mapnames import map_label
    from rstools.trackmap.scene import match_roads
    assert map_label("BEDFJRR", "Bedford Jowett Run Round") == "Run Round Siding"
    assert map_label("BEDFDJS", "Bedford Jowett Sdgs") == "Jowett Sidings"
    page = MapPage(72, 842, 595, "", [Track("running", [(40.0, 400.0), (800.0, 400.0)])],
                   [Label("Bedford St. Johns", 700, 50, 8), Label("Run Round Siding", 764.7, 156.9, 4.1),
                    Label("Other Siding", 300, 150, 4.1)])
    roads = match_roads(page, [("BEDFJRR", ""), ("OTHRSDG", "")],
                        {"BEDFJRR": "Bedford Jowett Run Round", "OTHRSDG": "Bedford Other Siding"}, "Bedford",
                        tiplocs=["BEDFJRR", "OTHRSDG"])
    assert set(roads) == {("BEDFJRR", "")}
    assert roads[("BEDFJRR", "")].depot and roads[("BEDFJRR", "")].pts == [(764.7, 156.9)]


def test_a_short_band_piece_in_the_wessex_books_colours_is_part_of_a_curve():
    """Portsmouth Harbour's platform 5 curves on to its main line in short blue filled pieces (Wessex 52): each a
    piece of the line, as its two farthest points. Longer bands, thick shapes, or other colours are not."""
    from rstools.trackmap.pdfmap import _band_piece
    piece = [(286.0, 535.0), (290.0, 535.0), (290.0, 536.0), (286.0, 536.0)]
    got = _band_piece((0, 120, 190), piece)
    assert got is not None and {tuple(p) for p in got} in ({(286.0, 535.0), (290.0, 536.0)},
                                                             {(286.0, 536.0), (290.0, 535.0)})
    assert _band_piece((118, 118, 118), piece) is not None
    assert _band_piece((0, 0, 255), piece) is not None          # (Ewell East's curve, Wessex 78)
    assert _band_piece((153, 153, 153), piece) is not None      # (Fareham's Up Portsmouth, Wessex 53)
    assert _band_piece((255, 0, 0), piece) is None                                       # not a band colour
    assert _band_piece((0, 120, 190), [(0.0, 0.0), (40.0, 0.0), (40.0, 1.0), (0.0, 1.0)]) is None    # a band
    assert _band_piece((0, 120, 190), [(0.0, 0.0), (6.0, 0.0), (6.0, 6.0), (0.0, 6.0)]) is None      # a block


def test_a_name_written_under_a_control_centre_is_a_workstation_not_the_station():
    """Sussex 6 writes 'TBROC' over 'SUTTON' (the Three Bridges ROC's Sutton workstation area): not Sutton station,
    so Sutton is never placed on Streatham Common's platforms there. A station name with nothing so above it is."""
    from rstools.trackmap.scene import anchor_of
    labels = [Label("TBROC", 656, 495, 9), Label("SUTTON", 656, 507, 9), Label("Plat 1", 600, 300)]
    page = MapPage(12, 842, 595, "", [Track("running", [(40.0, 300.0), (800.0, 300.0)])], labels)
    assert anchor_of(page, "Sutton (Surrey)", ["SUTTON"]) is None
    page = MapPage(40, 842, 595, "", [Track("running", [(40.0, 300.0), (800.0, 300.0)])],
                   [Label("SUTTON", 656, 507, 9)])
    assert anchor_of(page, "Sutton (Surrey)", ["SUTTON"]) == (656, 507)


def test_a_name_inside_another_names_brackets_is_not_that_place():
    """Sussex 44 writes 'Norwood Jn' over '(Dn Crystal Palace)', read as '... (Dn' and 'Crystal Palace)': that is not
    Crystal Palace station, so Crystal Palace is not put on Norwood Junction's platforms."""
    from rstools.trackmap.scene import anchor_of
    page = MapPage(50, 842, 595, "", [Track("running", [(40.0, 300.0), (800.0, 300.0)])],
                   [Label("Norwood Jn", 202, 22, 9.5), Label("Crystal Palace)", 202.8, 33.5, 9.5)])
    assert anchor_of(page, "Crystal Palace", ["CRYSTLP"]) is None
    page = MapPage(50, 842, 595, "", page.tracks, page.labels + [Label("CRYSTAL PALACE", 400, 40, 9)])
    assert anchor_of(page, "Crystal Palace", ["CRYSTLP"]) == (400, 40)
