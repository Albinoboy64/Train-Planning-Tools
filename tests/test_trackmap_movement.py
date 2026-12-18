"""Trains on their way on the track maps: the line BPLAN says a leg most likely runs on (rstools.network.bplan), a
following train held back behind the one ahead rather than drawn over it (rstools.trackmap.spacing), and a train
standing at a stop on the page drawn there (rstools.trackmap.follow). Synthetic data only."""
from compression import zstd
import json
from types import SimpleNamespace

from rstools.network import bplan
from rstools.trackmap import follow, spacing
from rstools.trackmap.running import Running

GEOGRAPHY = "\n".join([
    "PIF\t1\tCENTRE\tNR",
    "LOC\tA\tAAA\tAlpha\t01-01-1995 00:00:00\t\t530000\t150000\tO\t3\t00001\tN\t ",
    "LOC\tA\tBBB\tBeta\t01-01-1995 00:00:00\t\t531000\t150000\tO\t3\t00002\tN\t ",
    "LOC\tA\tCCC\tGamma\t01-01-1995 00:00:00\t\t532000\t150000\tO\t3\t00003\tN\t ",
    "LOC\tA\tFAR\tFaraway\t01-01-1995 00:00:00\t\t100000\t900000\tO\t3\t00004\tN\t ",
    "TLD\tA\t377\t     \t100\t \tClass 377 EMU\tEMU\t377\t100",
    "TLD\tA\t66\t1500 \t60\t \tClass 66 freight\tD\t1500\t60",
    "NWK\tA\tAAA\tBBB\tFL \t\t01-01-1995 00:00:00\t\tD\tD\t01000\tN\tN\tN\t3\tN\t \t0\t",
    "NWK\tA\tAAA\tBBB\tSL \t\t01-01-1995 00:00:00\t\tD\tD\t01000\tN\tN\tN\t3\tN\t \t0\t",
    "NWK\tA\tAAA\tBBB\tBUS\t\t01-01-1995 00:00:00\t\tD\tD\t01000\tN\tN\tN\t3\tN\t \t0\t",
    "NWK\tA\tBBB\tCCC\tFL \t\t01-01-1995 00:00:00\t\tD\tD\t01000\tN\tN\tN\t3\tN\t \t0\t",
    "NWK\tA\tBBB\tCCC\tSL \t\t01-01-1995 00:00:00\t\tD\tD\t01000\tN\tN\tN\t3\tN\t \t0\t",
    "NWK\tA\tAAA\tFAR\tML \t\t01-01-1995 00:00:00\t\tD\tD\t01000\tN\tN\tN\t3\tN\t \t0\t",
    "NWK\tA\tCCC\tAAA\tUL \t\t01-01-1995 00:00:00\t31-12-2000 00:00:00\tU\tU\t01000\tN\tN\tN\t3\tN\t \t0\t",
    "TLK\tA\tAAA\tBBB\tFL \t377\t     \t100\t \t-1\t-1\t01-01-1995 00:00:00\t\t+02'00\t",
    "TLK\tA\tAAA\tBBB\tSL \t377\t     \t100\t \t-1\t-1\t01-01-1995 00:00:00\t\t+03'00\t",
    "TLK\tA\tAAA\tBBB\tFL \t377\t     \t100\t \t0\t0\t01-01-1995 00:00:00\t\t+03'00\t",
    "TLK\tA\tAAA\tBBB\tFL \t66\t1500 \t60\t \t-1\t-1\t01-01-1995 00:00:00\t\t+05'00\t",
    "TLK\tA\tBBB\tCCC\tFL \t377\t     \t100\t \t-1\t-1\t01-01-1995 00:00:00\t\t+02'00\t",
    "TLK\tA\tBBB\tCCC\tSL \t377\t     \t100\t \t-1\t-1\t01-01-1995 00:00:00\t\t+02'00\t",
])


def _lines(tmp_path):
    src = tmp_path / "Geography_test.txt"
    src.write_text(GEOGRAPHY, encoding="latin-1")
    data = bplan.from_geography(str(src))
    out = tmp_path / "bplan.json.zst"
    bplan.write(data, str(out))
    return data, bplan.load(str(out))


def test_bplan_keeps_the_lines_and_running_times_of_the_area(tmp_path):
    """Lines between timing points inside the area (not a bus link, a place outside it or a link that has ended);
    each line's running times for electric units by start and stop (not freight's)."""
    data, lines = _lines(tmp_path)
    assert data["lines"] == {"AAA BBB": ["FL", "SL"], "BBB CCC": ["FL", "SL"]}
    assert set(data["times"]["AAA BBB FL"]) == {"377"}
    assert lines.running_time("AAA", "BBB", "FL", "377", False, False) == 120
    assert lines.running_time("AAA", "BBB", "FL", "377", True, True) == 180
    assert lines.running_time("AAA", "BBB", "SL", "999", False, False) == 180     # another unit's where none
    assert lines.running_time("AAA", "BBB", "SL", "377", True, True) is None
    with zstd.open(tmp_path / "bplan.json.zst", "rt", encoding="utf-8") as fh:
        assert "Open Government Licence" in json.load(fh)["source"]
    assert not bplan.load(str(tmp_path / "missing.json.gz"))


def test_a_marketplace_file_is_read_packed_and_its_records_ending_later_are_in_force(tmp_path, monkeypatch):
    """The Rail Data Marketplace sends BPLAN packed (.gz) and ends each record that changes at the next timetable on
    that change's eve: such a record is in force in the file's own period; one ended before it is not. The unpacked
    text is held to BPLAN_MAX_BYTES."""
    import gzip
    import pytest
    from rstools import limits
    pif = "PIF\t1\tCENTRE\tNR\t13-12-2026 00:00:00\t15-05-2027 23:59:59\tI\tD\t11-12-2026 19:00:47\t1"
    text = (pif + "\n" + GEOGRAPHY.replace("\tFL \t\t01-01-1995 00:00:00\t\tD", "\tFL \t\t01-01-1995 00:00:00"
                                           "\t15-05-2027 23:59:59\tD"))
    src = tmp_path / "PIF20261211581211054.txt.gz"
    with gzip.open(src, "wt", encoding="latin-1") as fh:
        fh.write(text)
    data = bplan.from_geography(str(src))
    assert data["lines"] == {"AAA BBB": ["FL", "SL"], "BBB CCC": ["FL", "SL"]}     # (CCC AAA ended in 2000)
    assert bplan.in_force("", "") and not bplan.in_force("15-05-2027 23:59:59", "")
    assert bplan.in_force("15-05-2027 23:59:59", "20261213") and not bplan.in_force("12-12-2026 23:59:59", "20261213")
    most = src.stat().st_size + 10                                  # (the packed file fits, its text does not)
    assert len(text) > most
    monkeypatch.setattr(limits, "get", lambda name: most if name == "BPLAN_MAX_BYTES" else 10**12)
    with pytest.raises(OSError, match="unpacks to more than"):
        bplan.from_geography(str(src))


def test_a_rebuild_keeps_the_links_a_new_file_leaves_out():
    """A link or running time the shipped file has and the new file lacks altogether stays (the December 2026 file
    leaves out lines still in use); one the new file has is taken from it."""
    old = {"lines": {"A B": ["FL"], "B C": ["SL"]}, "times": {"A B FL": {"377": [1, 2, 3, 4]}}}
    new = {"lines": {"B C": ["FL", "SL"]}, "times": {}}
    got, kept_lines, kept_times = bplan.keep_missing(new, old)
    assert got["lines"] == {"A B": ["FL"], "B C": ["FL", "SL"]} and got["times"] == old["times"]
    assert (kept_lines, kept_times) == (1, 1)
    assert bplan.keep_missing(new, {}) == (new, 0, 0)


def test_a_rebuild_keeps_a_timing_point_bplan_has_moved_away_from_tps():
    """A timing point moved more than MOVED_FAR since the shipped file takes the new place only where TPS agrees with
    it (BPLAN of December 2026 put Derby R.T.C. 99 km north); with no TPS place it keeps the old one and is listed."""
    from rstools.network import places
    P = places.Place
    old = {"FIX": P("Fixed", 100000, 100000, "1"), "BAD": P("Bad", 200000, 200000, "2"),
           "ODD": P("Odd", 300000, 300000, "3"), "NEAR": P("Near", 400000, 400000, "4")}
    new = {"FIX": P("Fixed", 106000, 100000, "1"), "BAD": P("Bad", 200000, 299000, "2"),
           "ODD": P("Odd", 305000, 300000, "3"), "NEAR": P("Near", 400500, 400000, "4"), "NEW": P("New", 1, 1, "5")}
    tps_at = {"FIX": (106001.0, 100000.0), "BAD": (200100.0, 200000.0)}
    got, unsure = places.steady(new, old, tps_at)
    assert got["FIX"] == new["FIX"] and got["NEAR"] == new["NEAR"] and got["NEW"] == new["NEW"]
    assert got["BAD"] == old["BAD"] and got["ODD"] == old["ODD"] and unsure == ["ODD"]


def test_the_line_a_leg_most_likely_runs_on(tmp_path):
    """The only line; else the one whose running time fits the plan's time best; a leg it cannot tell keeps to the
    kind of line of the leg beside it; a VPT's own line code is kept, and the guess is marked as one."""
    _data, lines = _lines(tmp_path)
    assert lines.line_for("AAA", "BBB", 125, "377", False, False) == "FL"
    assert lines.line_for("AAA", "BBB", 180, "377", False, False) == "SL"
    assert lines.line_for("AAA", "BBB", 60, "377", False, False) == ""            # faster than either: no fit
    assert lines.line_for("BBB", "CCC", 120, "377", False, False) == ""           # the same either way

    def pt(loc, t, line=""):
        return SimpleNamespace(loc=loc, arr=t, dep=t, stops=False, line=line, line_guess=False)
    pts = [pt("AAA", 0), pt("BBB", 185), pt("CCC", 305)]
    assert bplan.guess_lines(pts, ["377/4"], lines) == 2
    assert [p.line for p in pts] == ["SL", "SL", ""] and pts[0].line_guess and pts[1].line_guess
    given = [pt("AAA", 0, "FL"), pt("BBB", 185), pt("CCC", 305)]
    bplan.guess_lines(given, ["377"], lines)
    assert given[0].line == "FL" and not given[0].line_guess


def test_each_days_copy_of_a_train_gets_its_own_guessed_lines(tmp_path, monkeypatch):
    """One rule for the track maps and the Timetable Planning Rules checks (bplan.with_lines): the guesses go on
    the route's own copies of its points, never on the points each day's copy of the train shares."""
    from rstools.timetable import tprcheck
    from rstools.trackmap import running
    _data, lines = _lines(tmp_path)

    def pt(loc, t, line=""):
        return SimpleNamespace(loc=loc, arr=t, dep=t, stops=False, line=line, line_guess=False)
    shared = [pt("AAA", 0), pt("BBB", 185), pt("CCC", 305)]
    monday = SimpleNamespace(points=shared, fleets=["377/4"], operator="", lined=False)
    saturday = SimpleNamespace(points=shared, fleets=["377/4"], operator="", lined=False)
    bplan.with_lines(monday, lines)
    assert [p.line for p in monday.points] == ["SL", "SL", ""] and [p.line for p in shared] == ["", "", ""]
    bplan.with_lines(saturday, lines)
    assert [p.line for p in saturday.points] == ["SL", "SL", ""] and saturday.points is not monday.points
    other = SimpleNamespace(points=list(shared), fleets=["377/4"], operator="XC", lined=False)
    bplan.with_lines(other, lines)
    assert [p.line for p in other.points] == ["", "", ""]                  # (another operator's: as it is)
    called = []
    monkeypatch.setattr(bplan, "with_lines", lambda r, lines=None: called.append(r))
    running.with_lines(monday)
    tprcheck._lines_of(saturday)
    assert called == [monday, saturday]


def _run(front_x, length=10.0, upto=None):
    way = [(0.0, 0.0), (100.0, 0.0)]
    upto = front_x if upto is None else upto
    body = [(max(0.0, front_x - length), 0.0), (front_x, 0.0)]
    return Running((front_x, 0.0), body, True, "A", "B", way, upto)


def test_a_following_train_is_held_back_behind_the_one_ahead():
    """Two trains the plan puts at one spot: the second is drawn behind the first along its own way, clear of it;
    one standing, or on a track alongside, is left where it is."""
    ahead, behind = _run(50.0), _run(49.0)
    out = spacing.separate([ahead, behind])
    assert out[0] is ahead
    assert out[1].front[0] <= ahead.body[0][0] - spacing.CLEAR + 1e-6 and out[1].way == behind.way
    side = Running((49.0, 6.0), [(39.0, 6.0), (49.0, 6.0)], True, "A", "B")
    assert spacing.separate([ahead, side])[1] is side
    still = Running((49.0, 0.0), [(39.0, 0.0), (49.0, 0.0)], False, "A", "A")
    assert spacing.separate([ahead, still])[1] is still
    tagged = spacing.separate([(ahead, "run"), (behind, "other")])
    assert tagged[1][1] == "other" and tagged[1][0].front[0] < 49.0
    assert spacing.held_back([(0.0, 0.0), (10.0, 0.0)], 4.0) == [(0.0, 0.0), (6.0, 0.0)]
    assert spacing.held_back([(0.0, 0.0), (10.0, 0.0)], 40.0) is None


def test_a_train_standing_at_another_stop_on_the_page_is_drawn():
    """Its units are drawn only at the place chosen, so a GTR train standing at any other stop on the page is drawn
    by follow.runs (it vanished while it stood); one whose units are drawn is not drawn twice."""
    route = SimpleNamespace(train="1A00XX", headcode="1A00", operator="", fleets=[], units=[])
    standing = Running((5.0, 5.0), [(5.0, 5.0), (5.0, 5.0)], False, "Beta", "Beta")
    got = follow.runs(None, None, False, False, True, False, lambda r, linger: standing,
                      lambda train: False, "#111111", "#222222", others=[route])
    assert len(got) == 1 and got[0][2] == ["1A00", "at Beta"]
    drawn = follow.runs(None, None, False, False, True, False, lambda r, linger: standing,
                        lambda train: True, "#111111", "#222222", others=[route])
    assert drawn == []


def test_signals_points_and_crossings_named_on_a_page():
    """A page's signal numbers (not a platform's or a line of route's code), points numbers beside a crossover and
    level crossings, each on the track it is written beside; a signal found by a train describer's berth number."""
    from rstools.trackmap import signs
    from rstools.trackmap.pdfmap import Label, MapPage, Track
    assert [signs.kind_of(t) for t in ("TVS1069", "VS283", "TL2537BR", "SO280", "P 10", "6044", "364A",
                                        "Ashurst LC", "BRIGHTON", "VTB1")] == [
        "signal", "signal", "signal", None, None, "points", "points", "crossing", None, None]
    line = Track("running", [(0.0, 100.0), (400.0, 100.0)])
    cross = Track("points", [(100.0, 100.0), (140.0, 140.0)])
    other = Track("running", [(0.0, 140.0), (400.0, 140.0)])
    labels = [Label("TVS1069", 50, 92, 5), Label("6044", 125, 118, 5), Label("6050", 300, 120, 5),
              Label("TVS9999", 50, 300, 5), Label("Ashurst LC", 350, 95, 5), Label("P 2", 60, 135, 5)]
    page = MapPage(1, 842, 595, "Test 1", [line, cross, other], labels)
    got = {(s.kind, s.text): s.on for s in signs.signs_of(page)}
    assert set(got) == {("signal", "TVS1069"), ("points", "6044"), ("crossing", "Ashurst LC")}
    assert got[("signal", "TVS1069")] == (50.0, 100.0)
    assert signs.signs_of(page) is signs.signs_of(page)


def test_a_platform_named_beside_another_label_of_its_station_is_found():
    """Crystal Palace (Sussex 43): 'Plat 1' is written nearer the CRYSTAL PALACE beside the line than the title the
    station is found by, and the train was put on the nearest line to the title (an out-of-use platform)."""
    from rstools.trackmap.pdfmap import Label, MapPage, Track
    from rstools.trackmap.running import Places, TrackGraph
    top, low = Track("running", [(0.0, 180.0), (500.0, 180.0)]), Track("running", [(0.0, 300.0), (500.0, 300.0)])
    labels = [Label("CRYSTAL PALACE", 260, 130, 12), Label("Platform 6", 260, 170, 5),
              Label("CRYSTAL PALACE", 120, 310, 6), Label("Plat 1", 150, 292, 5)]
    page = MapPage(49, 842, 595, "Sussex 43", [top, low], labels)
    places = Places(page, TrackGraph(page), {}, {"CRYSTLP": "Crystal Palace"})
    assert places.where("CRYSTLP", "Crystal Palace", "1")[1] == 300.0
    assert places.where("CRYSTLP", "Crystal Palace", "6")[1] == 180.0


def test_a_depot_train_runs_on_its_own_road_and_a_signal_point_at_its_signal():
    """Selhurst depot (Sussex 44): the XML's road YD1 of 'Selhurst Depot Yard Roads' is the page's NO.1 YARD ROAD,
    ARR of 'Selhurst Depot Selhurst Ex' its ARRIVAL ROAD; 'Tulse Hill Sig VC165' is at signal VC165, and a signal
    the page writes by its number alone is found by it near its station."""
    from rstools.trackmap.pdfmap import Label, MapPage, Track
    from rstools.trackmap.running import Places, TrackGraph, signal_plate
    from rstools.trackmap.scene import Road
    yd1, yd2 = Track("siding", [(0.0, 200.0), (500.0, 200.0)]), Track("siding", [(0.0, 230.0), (500.0, 230.0)])
    arr, main = Track("running", [(0.0, 150.0), (500.0, 150.0)]), Track("running", [(0.0, 100.0), (800.0, 100.0)])
    labels = [Label("SELHURST DEPOT", 300, 260, 8), Label("NO.1 YARD ROAD", 100, 197, 4),
              Label("NO.2 YARD ROAD", 100, 227, 4), Label("ARRIVAL ROAD", 200, 147, 4),
              Label("TULSE HILL", 650, 80, 9), Label("VC165", 700, 95, 4), Label("167", 600, 95, 4)]
    page = MapPage(43, 842, 595, "Sussex 44", [yd1, yd2, arr, main], labels)
    depot = {("SLHDYRD", "YD1"): Road(("SLHDYRD", "YD1"), "Selhurst", [(300.0, 260.0)], depot=True)}
    places = Places(page, TrackGraph(page), depot, {"SLHDSRX": "Selhurst", "TULSEH": "Tulse Hill"})
    assert places.where("SLHDYRD", "Selhurst Depot Yard Roads", "YD1")[1] == 200.0
    assert places.where("SLHDSRX", "Selhurst Depot Selhurst Ex", "ARR")[1] == 150.0
    assert signal_plate("Tulse Hill Sig VC165") == "VC165" and signal_plate("Signal Box Jn") is None
    assert places.where("TULS165", "Tulse Hill Sig VC165") == (700.0, 100.0)
    assert places.where("TULS167", "Tulse Hill Sig VC167") == (600.0, 100.0)


def test_a_loop_a_far_junction_line_a_crossover_short_of_its_line_and_a_train_back_on_another_line():
    """The last legs drawn straight across a page: Southampton's 'Down Goods Lp' is the page's 'Down Loop' (Wessex
    30), entered by a crossover drawn 3 pt short of it; Factory Jn's name is over 100 pt from the Atlantic lines its
    trains take (Kent 3); and 5J99, out through West Norwood Jn and back off the page, comes back on the other line
    (Sussex 86)."""
    from rstools.trackmap.pdfmap import Label, MapPage, Track
    from rstools.trackmap.running import Places, TrackGraph, loop_way
    fast = Track("running", [(0.0, 100.0), (800.0, 100.0)])
    loop = Track("siding", [(0.0, 120.0), (500.0, 120.0)])
    cross = Track("points", [(450.0, 100.0), (420.0, 117.0)])          # ends 3 pt above the loop
    far = Track("running", [(0.0, 230.0), (800.0, 230.0)])             # 130 pt below the junction's name
    labels = [Label("SOUTHAMPTON CENTRAL", 500, 60, 9), Label("Down Loop", 200, 117, 4), Label("Up Loop", 200, 97, 4),
              Label("Pouparts Jn", 700, 100, 4)]
    page = MapPage(30, 842, 595, "Wessex 30", [fast, loop, cross, far], labels)
    graph = TrackGraph(page)
    places = Places(page, graph, {}, {"SOTODGL": "Southampton Central"})
    assert loop_way("Southampton Down Goods Lp") == "down" and loop_way("Loop Road Jn") is None
    at = places.where("SOTODGL", "Southampton Down Goods Lp")
    assert at == (200.0, 120.0) and places.options("SOTODGL", "Southampton Down Goods Lp") == [at]
    assert graph.joins((600.0, 100.0), at, forward=True)                # along the fast and over the crossover
    assert (700.0, 230.0) in places.options("PPRTJN", "Pouparts Jn")      # a line further off, tried last

    pt = lambda loc, name, plat="": SimpleNamespace(loc=loc, name=name, plat=plat)      # noqa: E731
    pts = [pt("WNORWOD", "West Norwood", "1"), pt("WNORWDJ", "West Norwood Junction"), pt("OFFPAGE", "Gipsy Hill"),
           pt("WNORWDJ", "West Norwood Junction"), pt("WNORWOD", "West Norwood", "2")]
    lower, upper = [(500.0, 230.0)], [(500.0, 100.0)]
    jn = [(100.0, 230.0), (100.0, 100.0)]
    assert places._chain(pts, [lower, jn, [], jn, upper], [0, 1, 3, 4]) == [0, 0, 1, 0]

def test_which_place_a_right_click_is_on_and_its_live_pages():
    from rstools.trackmap import placemenu
    lbs = [SimpleNamespace(text="BRIGHTON", x=100, y=100), SimpleNamespace(text="Hove", x=300, y=100)]
    assert placemenu.place_at(lbs, (110, 105), ["Brighton", "Hove"]) == "Brighton"
    assert placemenu.place_at(lbs, (200, 300), ["Brighton", "Hove"]) is None
    route = SimpleNamespace(points=[SimpleNamespace(loc="BRGHTN", name="Brighton")])
    assert placemenu.tiploc_of([route], "brighton") == "BRGHTN" and placemenu.tiploc_of([route], "Hove") == ""
    links = dict(placemenu.live_links("brghtn"))
    assert links["Realtime Trains"].endswith("gb-nr:BRGHTN") and links["OpenTrainTimes"].endswith("/BRGHTN")
    assert [s for s, _u in placemenu.live_links("")] == ["Traksy"]


def test_a_signs_hover_card_and_the_sign_under_the_pointer():
    from rstools.trackmap import signs
    a = signs.Sign("signal", "TVS1069", (50.0, 92.0), (50.0, 100.0))
    b = signs.Sign("crossing", "Ashurst LC", (350.0, 95.0), (350.0, 100.0))
    assert signs.card(a, ("Up", "Fast")) == [("Signal TVS1069", "title"), ("On the Up Fast", "")]
    assert signs.card(b) == [("Ashurst LC", "title")]
    assert signs.sign_near([a, b], (52.0, 101.0), 5.0) is a and signs.sign_near([a, b], (200.0, 100.0), 5.0) is None


def test_a_trains_seats_and_those_on_a_stretch_each_hour():
    from rstools.mapdata import seats
    info = SimpleNamespace(first=20, standard=200, standing=100)
    fleet = {"377/4": info}
    pt = lambda loc, t: SimpleNamespace(loc=loc, name=loc.title(), time=t, first=t)      # noqa: E731
    up = SimpleNamespace(train="1A00XX", unit_fleets=["377/4", "377/4"], fleets=["377/4"], runs=lambda d: True,
                         points=[pt("AAA", 7 * 3600), pt("BBB", 7 * 3600 + 600)])
    down = SimpleNamespace(train="1B00XX", unit_fleets=["999"], fleets=["999"], runs=lambda d: True,
                           points=[pt("BBB", 8 * 3600), pt("AAA", 8 * 3600 + 600)])
    s = seats.train_seats(up, fleet)
    assert (s.seats, s.standing, s.units, s.unknown) == (440, 200, 2, [])
    assert seats.train_seats(down, fleet).unknown == ["999"]
    names = {"AAA": "Alpha", "BBB": "Beta"}
    rows = seats.passing([up, down], "AAA", "BBB", names, fleet)
    assert [(r.way, r.train) for r in rows] == [("Alpha to Beta", "1A00XX"), ("Beta to Alpha", "1B00XX")]
    assert seats.passing([up, down], "AAA", "BBB", names, fleet, 7 * 3600, 8 * 3600)[0].train == "1A00XX"
    hours = seats.by_hour(rows)
    assert [(h.way, h.hour, h.seats, h.unknown) for h in hours] == [("Alpha to Beta", 7, 440, 0),
                                                                      ("Beta to Alpha", 8, 0, 1)]
    assert seats.line_seats([up, down], {"AAA": 1, "BBB": 1}, fleet) == {("AAA", "BBB"): 440}
    secs = seats.sections("Alpha", "Beta", 0, 86399, rows, lambda t: f"{t // 3600:02d}{t % 3600 // 60:02d}")
    assert secs[0].rows[0][:4] == ["Alpha to Beta", "07:00", 1, 440] and len(secs[1].rows) == 2


def test_seat_bands():
    from rstools.mapdata.seats import seat_band
    assert [seat_band(n) for n in (0, 5000, 5001, 15001, 30001)] == [0, 0, 1, 2, 3]
