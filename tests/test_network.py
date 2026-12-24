"""The network view's rules (rstools.network): station places from a NaPTAN file, every timing point placed (a
station, a point named after one, one between its neighbours, a depot past the end of the line), the lines between
them, where each train is at a moment, the card, Find and the station list's guards. Synthetic data only."""
from compression import zstd
import json
import math

import pytest

from rstools.network import model, stations
from rstools.trackmap.route import Point, Route

STATIONS = {"AAA": ("Alpha", 500000.0, 100000.0), "BBB": ("Beta", 510000.0, 100000.0),
            "CCC": ("Gamma", 520000.0, 100000.0)}


def _route(train, points, days=(0, 1, 2, 3, 4), units=("BI1",), fleets=("377/4",)):
    return Route(train, train, "LTP", set(days), [Point(*p) for p in points], list(units), list(fleets))


def _routes():
    h = 3600
    one = _route("1A01XX", [("AAA", "Alpha", None, 8 * h), ("JNC", "Middle Jn", 8 * h + 300, 8 * h + 300, "", False),
                            ("BBB", "Beta", 8 * h + 600, 8 * h + 660), ("BBBSID", "Beta Sidings", 8 * h + 700, None)])
    two = _route("1A02XX", [("DEP", "Lovers Walk T&RSMD", None, 9 * h), ("AAA", "Alpha", 9 * h + 120, 9 * h + 180),
                            ("BBB", "Beta", 9 * h + 780, 9 * h + 800), ("CCC", "Gamma", 9 * h + 1400, None)])
    return [one, two]


def test_every_point_is_placed_and_the_lines_join_the_points_trains_run_between():
    net = model.build(_routes(), STATIONS)
    a, b = net.places["AAA"], net.places["BBB"]
    assert b[0] - a[0] == pytest.approx(100) and a[1] == b[1]                # 10 km east, in units of 100 m
    assert net.places["BBBSID"] == b                                         # named after its station
    assert net.places["JNC"][0] == pytest.approx(a[0] + 50)                  # half way by time
    depot = net.places["DEP"]
    assert depot[0] < a[0] and depot[1] == pytest.approx(a[1])               # past the end of the line, beyond Alpha
    assert net.unplaced == [] and net.stations["AAA"] and not net.stations.get("JNC")
    assert ("AAA", "JNC") in net.lines and ("BBB", "CCC") in net.lines and net.stops["BBB"] == 2


def test_where_each_train_is_at_a_moment():
    net = model.build(_routes(), STATIONS)
    h = 3600
    assert model.trains_at(net, 7 * h) == []
    mid = model.trains_at(net, 8 * h + 150)                                 # half way from Alpha to the junction
    assert len(mid) == 1 and mid[0].x == pytest.approx(net.places["AAA"][0] + 25) and not mid[0].standing
    assert mid[0].heading == pytest.approx(0.0)                              # heading east
    stand = model.trains_at(net, 8 * h + 630)
    assert stand[0].standing and (stand[0].x, stand[0].y) == net.places["BBB"]
    assert model.trains_at(net, 8 * h + 150, day=5) == []                    # not on a Saturday
    west = model.trains_at(net, 9 * h + 60)[0]
    assert math.cos(west.heading) > 0.99                                     # out of the depot towards Alpha


def test_the_card_find_and_picking_by_the_pointer():
    net = model.build(_routes(), STATIONS)
    h = 3600

    def clock(t):
        return f"{int(t) // 3600:02d}:{int(t) % 3600 // 60:02d}"
    spot = model.trains_at(net, 8 * h + 630)[0]
    rows = model.card(net, spot, 8 * h + 630, clock)
    assert rows[0] == ("1A01 Alpha to Beta Sidings", "title")
    assert "At Beta: leaves 08:11" in [t for t, _k in rows] and "377/4 BI1" in [t for t, _k in rows]
    assert model.find(net, "1a01", 8 * h + 630, None)[0] == "train"
    assert model.find(net, "1A02", 8 * h, None) == ("route", 1)
    assert model.find(net, "gam", 8 * h, None) == ("place", "CCC")
    assert model.find(net, "1Z99", 8 * h, None)[0] == "" and model.find(net, "nowhere", 0, None)[0] == ""
    assert model.train_at([spot], (spot.x + 1, spot.y), 2) is spot and model.train_at([spot], (0, 0), 2) is None
    assert model.place_at(net, net.places["CCC"], 3) == "CCC"
    assert model.colour_of(net.routes[0], "#000000") == "#3A8A2E"            # a 377: Southern's green


def test_station_places_from_a_naptan_file_and_the_shipped_list(tmp_path):
    csv_path = tmp_path / "naptan.csv"
    csv_path.write_text("ATCOCode,CommonName,Easting,Northing,StopType,Status\n"
                        "9100BRGHTN,Brighton Rail Station,531000,104900,RLY,active\n"
                        "9100OLDSTN,Old Rail Station,1,2,RLY,inactive\n"
                        "9100ZZTYALS1,Odd,1,2,RLY,active\n"
                        "9100HOVE,Hove\x07 Rail Station,529000,105000,RLY,active\n", encoding="utf-8")
    found = stations.from_naptan(str(csv_path))
    assert found == {"BRGHTN": ("Brighton", 531000.0, 104900.0), "HOVE": ("Hove", 529000.0, 105000.0)}
    out = tmp_path / "stations.json.zst"
    stations.write(found, str(out))
    assert stations.load(str(out)) == found
    with zstd.open(out, "rt", encoding="utf-8") as fh:
        assert "Open Government Licence" in json.load(fh)["source"]
    bad = tmp_path / "bad.json.gz"
    bad.write_bytes(b"not zstd")
    assert stations.load(str(bad)) == {}
    shipped = stations.load()
    assert len(shipped) > 2000 and shipped["BRGHTN"][0] == "Brighton"


def test_junctions_named_after_a_station_are_not_put_at_it_and_sidings_find_their_station():
    """Littlehampton Junction is between its neighbours, not at Littlehampton; 'Victoria C.H.S.' is at London
    Victoria (C); 'Bognor Middle Road' at the one Bognor station; 'Ore Up Siding' at Ore though no train of the
    plan calls there; a short move to sidings with one placed point at that point."""
    h = 3600
    st = {"LTLHMPT": ("Littlehampton", 503000.0, 102000.0), "ARUNDEL": ("Arundel", 501000.0, 106000.0),
          "VICTRIC": ("London Victoria", 528900.0, 179000.0), "BOGNORR": ("Bognor Regis", 493400.0, 99000.0),
          "ORE": ("Ore", 583500.0, 111000.0), "HASTING": ("Hastings", 581000.0, 109500.0)}
    routes = [
        _route("1L01XX", [("ARUNDEL", "Arundel", None, 8 * h), ("LTLHMJN", "Littlehampton Junction", 8 * h + 120,
                          8 * h + 120, "", False), ("LTLHMPT", "Littlehampton", 8 * h + 240, None)]),
        _route("5V01XX", [("VICTRIC", "London Victoria (C)", None, 9 * h), ("VICTCS", "Victoria C.H.S.", 9 * h + 300,
                          None)]),
        _route("5B01XX", [("BOGNORR", "Bognor Regis", None, 9 * h), ("BOGNMR", "Bognor Middle Road", 9 * h + 200,
                          None)]),
        _route("5O01XX", [("HASTING", "Hastings", None, 9 * h), ("OREESDG", "Ore Up Siding", 9 * h + 400, None)]),
        _route("5Z01XX", [("HASTING", "Hastings", None, 10 * h), ("HSTGSDG", "St Leonards Up Carriage Sdgs",
                          10 * h + 200, None)]),
    ]
    net = model.build(routes, st)
    jn, town, arun = net.places["LTLHMJN"], net.places["LTLHMPT"], net.places["ARUNDEL"]
    assert jn != town and min(arun[0], town[0]) <= jn[0] <= max(arun[0], town[0])
    assert net.places["VICTCS"] == net.places["VICTRIC"] and net.places["BOGNMR"] == net.places["BOGNORR"]
    assert net.places["OREESDG"] == (5835.0, pytest.approx((179000.0 - 111000.0) / 100))
    assert net.places["HSTGSDG"] == net.places["HASTING"] and net.unplaced == []


def test_plans_shown_together_keep_each_train_once_and_other_operators_their_colour():
    a, b = _routes()
    theirs = _route("1X01XX", [("AAA", "Alpha", None, 3600), ("BBB", "Beta", 4000, None)])
    theirs.operator = "XC"
    together = model.merged([a, b], [b, a], [theirs])
    assert together == [a, b, theirs]
    assert model.colour_of(theirs, "#000000", {"XC": "#AA0000"}) == "#AA0000"
    assert model.colour_of(theirs, "#000000") == "#8A8A8A"


def test_a_signal_named_after_a_station_stays_near_it_but_not_one_named_after_a_line_or_a_common_word():
    """'Three Bridges Signal T288' is kept within 2.5 km of Three Bridges whatever the timings say; 'Shepreth
    Branch Jn' is named after a line, not Shepreth station; 'North Pole Signal' is not put at a 'North ...'
    station."""
    h = 3600
    st = {"THBDGS": ("Three Bridges", 528000.0, 137000.0), "HYWRDSH": ("Haywards Heath", 533000.0, 124000.0),
          "SHPRTH": ("Shepreth", 539190.0, 248150.0), "CAMBSTH": ("Cambridge South", 545856.0, 255027.0),
          "FOXTON": ("Foxton", 540885.0, 248760.0), "NDULWCH": ("North Dulwich", 533000.0, 174500.0),
          "SHPDSB": ("Shepherd's Bush", 523500.0, 180000.0), "KENOLYM": ("Kensington (Olympia)", 524500.0, 179000.0)}
    routes = [
        _route("1T01XX", [("THBDGS", "Three Bridges", None, 8 * h), ("THBD288", "Three Bridges Signal T288",
                          8 * h + 500, 8 * h + 500, "", False), ("HYWRDSH", "Haywards Heath", 8 * h + 600, None)]),
        _route("2C01XX", [("FOXTON", "Foxton", None, 9 * h), ("SHPRTBJ", "Shepreth Branch Jn", 9 * h + 330,
                          9 * h + 330, "", False), ("CAMBSTH", "Cambridge South", 9 * h + 420, None)]),
        _route("2C02XX", [("SHPRTH", "Shepreth", None, 10 * h), ("FOXTON", "Foxton", 10 * h + 120, None)]),
        _route("5N01XX", [("SHPDSB", "Shepherd's Bush", None, 11 * h), ("NPLE813", "North Pole Signal VC813",
                          11 * h + 60, 11 * h + 60, "", False), ("KENOLYM", "Kensington (Olympia)", 11 * h + 120,
                                                                  None)]),
        _route("2D01XX", [("NDULWCH", "North Dulwich", None, 12 * h), ("SHPDSB", "Shepherd's Bush", 12 * h + 900,
                                                                       None)]),
    ]
    net = model.build(routes, st)

    def km(a, b):
        return math.hypot(net.places[a][0] - net.places[b][0], net.places[a][1] - net.places[b][1]) / 10
    assert km("THBD288", "THBDGS") <= 2.5 + 1e-6
    assert km("SHPRTBJ", "CAMBSTH") < km("SHPRTBJ", "SHPRTH")              # between Foxton and Cambridge South
    assert km("NPLE813", "SHPDSB") < 2 and km("NPLE813", "NDULWCH") > 5


def test_edge_cases_found_in_the_4_2_audit(tmp_path):
    h = 3600
    st = dict(STATIONS, CLJ=("Clapham Junction", 530000.0, 100000.0), LRB=("London Road", 540000.0, 100000.0),
              LRG=("London Road", 400000.0, 200000.0))
    # a depot whose nearest placed point is at the same place as the next ('Alpha Platform 3', then Alpha) is still
    # put past the end of the line, not on the station
    dep = _route("5A01XX", [("DEP", "Somewhere Depot", None, 8 * h),
                            ("AP3", "Alpha Platform 3", 8 * h + 60, 8 * h + 90),
                            ("AAA", "Alpha", 8 * h + 120, 8 * h + 150), ("BBB", "Beta", 8 * h + 600, None)])
    # sidings at a station whose name says Junction are at that station; a name two far-apart stations share
    # (not called at by the plan) finds neither
    yard = _route("5A02XX", [("CCC", "Gamma", None, 9 * h), ("CLJ", "Clapham Junction", 9 * h + 300, 9 * h + 360),
                             ("CLJYD", "Clapham Junction Yard", 9 * h + 420, None)])
    road = _route("5A03XX", [("AAA", "Alpha", None, 10 * h), ("LRSDG", "London Road Sidings", 10 * h + 300, None)])
    net = model.build([dep, yard, road], st)
    assert net.places["DEP"][0] < net.places["AAA"][0] - 1
    assert net.places["CLJYD"] == net.places["CLJ"]
    assert net.places["LRSDG"] == net.places["AAA"]                         # by its one placed neighbour
    # Find: punctuation only finds nothing; a full train ID finds the train
    assert model.find(net, "-", 9 * h, None)[0] == ""
    assert model.find(net, "5A02XX", 9 * h + 100, None)[0] == "train"
    # the card's arrival reads in the past once the train has arrived
    spot = model.Spot(1, 0, 0, 0, True)
    assert any(text.startswith("Arrived at") for text, _k in model.card(net, spot, 9 * h + 500))
    # the station list: a file unpacking past the limit, or with NaN places, gives no stations or leaves them out
    from rstools import limits
    big = tmp_path / "big.json.gz"
    with zstd.open(big, "wt", encoding="utf-8") as fh:
        fh.write('{"stations": {"AAA": ["Alpha", 1, 2]}, "pad": "' + " " * 2000 + '"}')
    nan = tmp_path / "nan.json.gz"
    with zstd.open(nan, "wt", encoding="utf-8") as fh:
        fh.write('{"stations": {"AAA": ["Alpha", NaN, 2], "BBB": ["Beta", 3, 4]}}')
    limits.use({"STATIONS_MAX_BYTES": 1000})
    try:
        assert stations.load(str(big)) == {}
    finally:
        limits.reload()
    assert stations.load(str(nan)) == {"BBB": ("Beta", 3.0, 4.0)}



# ------------------------------------------------------------------------------------------------ the real railway
def test_the_grid_formulas_match_the_ordnance_surveys_worked_example():
    from rstools.network import grid
    lat, lon = 52 + 39 / 60 + 27.2531 / 3600, 1 + 43 / 60 + 4.5177 / 3600       # the OS guide's example (Airy 1830)
    east, north = grid.to_grid(lat, lon, grid.BNG)
    assert east == pytest.approx(651409.903, abs=0.01) and north == pytest.approx(313177.270, abs=0.01)
    assert grid.from_grid(east, north, grid.BNG) == pytest.approx((lat, lon), abs=1e-7)
    e, n = grid.utm30_to_bng(*grid.to_grid(51.500729, -0.124625, grid.UTM30N))  # Big Ben, from WGS84
    assert abs(e - 530268) < 10 and abs(n - 179640) < 10
    for bad in ((math.nan, 100000.0), (500000.0, math.inf), (500000.0, math.nan)):
        with pytest.raises(ValueError):                                 # (never a loop without end)
            grid.from_grid(*bad, grid.BNG)


def _rails():
    """A made-up railway in grid metres: Alpha (500000, 100000) to Beta (510000, 100000) bowing 3 km north, a branch
    leaving that line at (505000, 103000) north to Delta (505000, 110000), and Beta on to Gamma straight."""
    return {"nodes": [[500000, 100000], [505000, 103000], [510000, 100000], [520000, 100000], [505000, 110000]],
            "edges": [[0, 1, [502500, 102500]], [1, 2, [507500, 102500]], [2, 3, []], [1, 4, [505000, 106000]]]}


def test_the_track_file_is_read_with_its_guards(tmp_path):
    from rstools.network import tracks
    good = tmp_path / "t.json.gz"
    tracks.write(_rails(), str(good))
    assert tracks.load(str(good)) == _rails()
    for name, data in (("nan", '{"nodes": [[1, NaN]], "edges": []}'),
                       ("index", '{"nodes": [[1, 2]], "edges": [[0, 5, []]]}'),
                       ("odd", '{"nodes": [[1, 2], [3, 4]], "edges": [[0, 1, [7]]]}'),
                       ("list", '[1, 2]')):
        p = tmp_path / f"{name}.json.gz"
        with zstd.open(p, "wt", encoding="utf-8") as fh:
            fh.write(data)
        assert tracks.load(str(p)) == {"nodes": [], "edges": []}, name
    assert tracks.load(str(tmp_path / "missing.json.gz")) == {"nodes": [], "edges": []}
    shipped = tracks.load()
    assert len(shipped["nodes"]) > 5000 and len(shipped["edges"]) > 5000         # GTR's area and round it


def test_the_way_along_the_rails_follows_them_and_is_refused_when_far_round():
    from rstools.network import paths
    rail = paths.Railway(_rails(), lambda e, n: (e / 100, (120000 - n) / 100))
    alpha, beta, delta = (5000.0, 200.0), (5100.0, 200.0), (5050.0, 100.0)
    way = rail.way(alpha, beta)
    assert way is not None and way[0] == alpha and way[-1] == beta
    assert paths.length(way) > 110 and min(y for _x, y in way) < 175           # round the bow, not straight across
    branch = rail.way(alpha, delta)
    assert branch is not None and any(abs(x - 5050) < 1 and abs(y - 170) < 1 for x, y in branch)   # by the junction
    assert rail.way(alpha, (5000.0, 300.0)) is None                             # 10 km from any line: off the railway
    assert paths.along(way, 0.5) == pytest.approx((5050.0, 170.0), abs=3)       # half way: the junction at the top


def test_the_network_on_rails_places_a_junction_where_ways_part_and_moves_trains_along_them():
    h = 3600
    st = dict(STATIONS, DDD=("Delta", 505000.0, 110000.0))
    one = _route("1A01XX", [("AAA", "Alpha", None, 8 * h), ("JN", "Bow Jn", 8 * h + 290, 8 * h + 290, "", False),
                            ("BBB", "Beta", 8 * h + 600, None)])
    two = _route("1A02XX", [("AAA", "Alpha", None, 9 * h), ("JN", "Bow Jn", 9 * h + 200, 9 * h + 200, "", False),
                            ("DDD", "Delta", 9 * h + 600, None)])
    net = model.build([one, two], st, tracks=_rails())
    north = max(n for _nm, _e, n in st.values())
    junction = (505000 / 100, (north - 103000) / 100)
    assert net.places["JN"] == pytest.approx(junction, abs=0.5)              # where the ways part, to 50 m
    shape = net.shapes[("AAA", "JN")]
    assert len(shape) > 2 and min(y for _x, y in shape) <= junction[1] + 0.5   # along the bow
    mid = model.trains_at(net, 8 * h + 145)[0]                                # half way to the junction, by time
    assert mid.y < net.places["AAA"][1] - 5                                   # up on the bow, not on the chord
    assert model.trail(net, 0, 8 * h + 145, 60) and model.route_way(net, 0)[0] == net.places["AAA"]
    assert net.traffic[("AAA", "JN")] == 2 and model.line_width(2, 2) > model.line_width(1, 2)
    flat = model.build([one, two], st, tracks={})                             # no rails: straight lines, as before
    assert flat.shapes[("AAA", "JN")] == [flat.places["AAA"], flat.places["JN"]]


def test_a_point_placed_by_timings_is_kept_where_a_gtr_train_can_be_in_its_time():
    """No GTR train runs above 100 mph (90 mph south of the Thames): a point a train reaches a minute after passing
    a station is no further from it than that allows, given half-minute timings, however the timings share out."""
    per = model._per_second(model.THAMES - 1)                 # south of the Thames: 90 mph
    one_minute = (60 + model.ROUNDING) * per                  # how far a train gets in a minute (and a half-minute)
    assert one_minute == pytest.approx(145 / 3.6 * 90 / 100, rel=1e-6)
    assert model._within_speed(0.9, 100.0, 60, 600, model.THAMES - 1) == pytest.approx(one_minute / 100)
    assert model._within_speed(0.3, 100.0, 60, 600, model.THAMES - 1) == 0.3     # already within reach
    a, b = (0.0, 0.0), (100.0, 0.0)
    near, far = (30.0, 0.0), (80.0, 0.0)
    assert model._fitting([near, far], [(a, one_minute, b, 999.0), (a, 999.0, b, 999.0)]) == [near]


def test_mileages_in_network_rails_terms_and_a_places_details(tmp_path):
    """Network Rail's miles.yards (21.0683 is 21 miles 683 yards) as miles and chains; a place's ELR and mileage
    found on a route's line; and the Details rows of a place: mileage, trains, platforms, next places."""
    from rstools.network import mileage
    assert mileage.miles_of(21.0683) == pytest.approx(21 + 683 / 1760)
    assert mileage.miles_chains(26 + 47 * 22 / 1760) == "26m 47ch" and mileage.miles_chains(-0.004) == "0m 00ch"
    lines = [("AAA1", [(500000, 100000, 0.0), (510000, 100000, 10000 / 1609.344)])]
    path = tmp_path / "m.json.gz"
    mileage.write(lines, str(path))
    assert mileage.load(str(path))[0][0] == "AAA1"
    found = mileage.Mileages(mileage.load(str(path))).at(505000, 100050)
    assert found[0][0] == "AAA1" and mileage.miles_chains(found[0][1]) == "3m 09ch"     # 5 km in
    assert mileage.Mileages(lines).at(505000, 101000) == []                          # 1 km off the line
    net = model.build(_routes(), STATIONS)
    rows = dict(model.place_details(net, "BBB", mileage.Mileages(lines)))
    assert rows["Place"] == "Beta" and rows["Kind"] == "Station"
    assert rows["Route and mileage"] == "AAA1 6m 17ch"                                # Beta, 10 km along
    assert rows["Trains on this day"] == "2 trains: 2 calls, 0 passes"
    assert "Next place" in rows and "km" in rows["Next place"]
    junction = dict(model.place_details(net, "JNC", mileage.Mileages([])))
    assert junction["Kind"].startswith("Junction") and "Route and mileage" not in junction


def test_a_places_details_count_a_train_from_the_day_before_once():
    """UXM-4: the network also holds the day before's trains still running after midnight, as copies on the day's
    clock (rstools.trackmap.route.still_running: their times before midnight negative). A place's Details counted
    such a train's calls twice, its own day's and the copy's, and gave yesterday evening's time as the first."""
    from dataclasses import replace

    from rstools.trackmap.engine import clock_day
    h, day = 3600, 86400
    early = _route("1A01XX", [("AAA", "Alpha", None, 8 * h), ("BBB", "Beta", 8 * h + 600, 8 * h + 660),
                              ("CCC", "Gamma", 8 * h + 1400, None)], days=range(7))
    late = _route("1A99XX", [("AAA", "Alpha", None, 23 * h + 1800), ("BBB", "Beta", 23 * h + 3000, 23 * h + 3120),
                             ("CCC", "Gamma", 24 * h + 1200, None)], days=range(7))
    carried = replace(late, days={2}, points=[replace(p, arr=None if p.arr is None else p.arr - day,
                                                      dep=None if p.dep is None else p.dep - day)
                                              for p in late.points])
    assert model.from_the_day_before(carried) and not model.from_the_day_before(late)
    plain = model.build([early, late], STATIONS)
    net = model.build([early, late, carried], STATIONS)
    for tip in ("AAA", "BBB", "CCC"):
        rows, alone = dict(model.place_details(net, tip, clock=clock_day)), dict(model.place_details(
            plain, tip, clock=clock_day))
        assert rows["Trains on this day"] == "2 trains: 2 calls, 0 passes", tip
        for heading in ("Trains on this day", "First and last", "Busiest hour", "Service groups"):
            assert rows[heading] == alone[heading], (tip, heading)
    beta = dict(model.place_details(net, "BBB", clock=clock_day))
    assert beta["First and last"] == "08:11 and 23:52"
    assert dict(model.place_details(net, "CCC", clock=clock_day))["First and last"] == "08:23 and 00:20 +1"
    assert len(model.trains_at(net, 600)) == 1                  # (the copy is still drawn on its way after midnight)
    # 5.0.32: the lines' widths, their busiest hours and the seats on a stretch counted the copy as well
    from rstools.mapdata import seats
    assert net.traffic == plain.traffic and set(net.lines) == set(plain.lines)
    assert model.busiest_hours(net) == model.busiest_hours(plain) and set(model.busiest_hours(net).values()) == {1}
    for a, b in (("AAA", "BBB"), ("BBB", "CCC"), ("AAA", "CCC")):
        assert [(h.hour, h.trains) for h in seats.by_hour(seats.passing(net.routes, a, b, {}, None))] == \
            [(8, 1), (23, 1)], (a, b)
    assert seats.line_seats([carried], net.places, None) == {}


def test_mileages_between_a_routes_ends_are_taken_from_its_posts():
    """The mileage along a route's line is taken from its mileposts, not spread evenly between its ends; a post
    out of step with the rest is left out; posts on a route measured in kilometres are read as kilometres."""
    from rstools.network import mileage
    assert mileage.post_miles(10.0, "K") == pytest.approx(10 / 1.609344)            # (High Speed 1's TRL)
    assert mileage.post_miles(21.0683, "M") == pytest.approx(21 + 683 / 1760)
    run = [0.0, 1000.0, 1500.0, 2000.0, 3000.0]
    even = mileage.mileage_along(run, 0.0, 3.0, [])
    assert even == pytest.approx([0.0, 1.0, 1.5, 2.0, 3.0])
    posts = [(1000.0, 0.5), (2000.0, 2.5), (1500.0, 9.0)]                          # (the last out of step)
    assert mileage.mileage_along(run, 0.0, 3.0, posts) == pytest.approx([0.0, 0.5, 1.5, 2.5, 3.0])
    falling = mileage.mileage_along(run, 3.0, 0.0, [(1000.0, 2.5)])
    assert falling == pytest.approx([3.0, 2.5, 2.5 - 0.5 * 2.5 / 2, 2.5 - 2.5 / 2, 0.0])
    wrong_end = mileage.mileage_along([0.0, 1609.344, 3218.688], 0.0, 50.0, [(1609.344, 1.0)])
    assert wrong_end == pytest.approx([0.0, 1.0, 50.0])                            # (an end is kept where in step)
    stray = mileage.mileage_along([0.0, 1609.344, 3218.688], 9.0, 2.5, [(1609.344, 8.0), (3218.688, 7.0)])
    assert stray == pytest.approx([9.0, 8.0, 7.0])                                 # (the far end out of step)


def test_every_track_and_the_railways_details_when_zoomed_in(tmp_path):
    """Every track of the shipped graph near the network, in its units; the points, track ends, mileposts and
    OpenStreetMap's signals, crossings and platforms in view, by zoom (none below POINTS_FROM, mileposts and
    signals' numbers from POSTS_FROM)."""
    net = model.build(_routes(), STATIONS)
    graph = {"nodes": [[500000, 100000], [510000, 100000], [900000, 900000], [900100, 900000]],
             "edges": [[0, 1, [505000, 100000]], [2, 3, []]]}
    x0, y0, x1, y1 = net.box
    lines = model.tracks_in(net, (x0 - 50, y0 - 50, x1 + 50, y1 + 50), graph, [])
    assert len(lines) == 1 and len(lines[0]) == 3                       # (the far one is left out)
    model._TRACK_INDEX.clear()
    e, n = model.grid_of(net, lines[0][1])
    assert (round(e), round(n)) == (505000, 100000)
    x, y = lines[0][1]
    infra = {"points": [[505000, 100000, 3]], "ends": [[505600, 100000]], "posts": [[505100, 100000, "AAA1", 3.25]]}
    osm = {"signals": [[505200, 100000, "T123"]], "crossings": [[505300, 100000, "Beta LC"]],
           "platforms": [[[505400, 100010, 505500, 100010], "1"]], "tunnels": [], "bridges": []}
    box = (x - 20, y - 20, x + 20, y + 20)
    model._DETAIL.clear()
    assert model.detail_in(net, box, model.POINTS_FROM - 1, infra, osm) == model.Detail()
    near = model.detail_in(net, box, model.POINTS_FROM, infra, osm)
    assert [lk for _p, lk in near.points] == [3] and near.posts == [] and near.signals[0][1] == ""
    close = model.detail_in(net, box, model.POSTS_FROM, infra, osm)
    assert close.posts[0][1:] == ("AAA1", 3.25) and close.signals[0][1] == "T123"
    assert close.crossings[0][1] == "Beta LC" and close.platforms[0][1] == "1" and len(close.ends) == 1
    far = model.detail_in(net, (x + 500, y + 500, x + 600, y + 600), model.POSTS_FROM, infra, osm)
    assert far == model.Detail()
    # with the tracks given, what is not near one (a tram stop, a closed line's milepost) is left out
    off = {"signals": [[505200, 100400, "TRAM1"]], "crossings": [], "tunnels": [], "bridges": [],
           "platforms": [[[505400, 100010, 505500, 100010], "1"], [[505400, 100300, 505500, 100300], "Tram"]]}
    posts = dict(infra, posts=[[505100, 100000, "AAA1", 3.25], [505100, 100200, "OLD1", 1.0]])
    model._DETAIL.clear()
    kept = model.detail_in(net, box, model.POSTS_FROM, posts, off, graph)
    assert [p[1] for p in kept.posts] == ["AAA1"] and [p[1] for p in kept.platforms] == ["1"]
    assert kept.signals == [] and len(kept.points) == 1
    model._DETAIL.clear()


def test_the_railways_details_files(tmp_path):
    """Network Rail's points, ends and posts and OpenStreetMap's details are shipped as small files read safely
    (nothing when missing or damaged); an OpenStreetMap block is read field by field (protocol buffers)."""
    from rstools.network import infra, osm
    data = {"points": [[1, 2, 3]], "ends": [[4, 5]], "posts": [[6, 7, "AAA", 1.5]]}
    path = str(tmp_path / "infra.json.zst")
    infra.write(data, path)
    assert infra.load(path) == data and infra.load(str(tmp_path / "none.json.gz"))["points"] == []
    o = {k: [] for k in osm.KINDS}
    o["signals"] = [[1, 2, "T1"]]
    path = str(tmp_path / "osm.json.zst")
    osm.write(o, path)
    assert osm.load(path)["signals"] == [[1, 2, "T1"]]
    (tmp_path / "bad.json.gz").write_bytes(b"not zstd")
    assert osm.load(str(tmp_path / "bad.json.gz")) == {k: [] for k in osm.KINDS}
    # a message: field 1 varint 150, field 2 bytes 'hi', field 3 packed zigzag deltas 1, 1, -1 (= 1, 2, 1)
    msg = bytes([0x08, 0x96, 0x01, 0x12, 0x02]) + b"hi" + bytes([0x1A, 0x03, 0x02, 0x02, 0x01])
    got = list(osm._fields(msg))
    assert got[0] == (1, 0, 150) and got[1][2] == b"hi" and osm._deltas(got[2][2]) == [1, 2, 1]
    assert osm._way_kinds({"railway": "platform"}) == ["platforms"]
    assert osm._way_kinds({"railway": "platform", "naptan:AtcoCode": "9400ZZLUMGT2"}) == []    # (Underground's)
    assert osm._way_kinds({"railway": "platform", "naptan:AtcoCode": "9400ZZLUX", "train": "yes"}) == ["platforms"]
    assert osm._way_kinds({"railway": "rail", "tunnel": "yes"}) == ["tunnels"]
    assert osm._way_kinds({"railway": "rail", "bridge": "viaduct"}) == ["bridges"]
    assert osm._way_kinds({"railway": "rail"}) == []                    # (the tracks are Network Rail's only)
    assert osm._way_kinds({"railway": "rail", "electrified": "rail"}) == ["electric"]
    assert osm._way_kinds({"railway": "tram"}) == [] and osm._way_kinds({"railway": "light_rail"}) == []
    assert osm._way_kinds({"railway": "rail", "usage": "tourism"}) == []
    assert osm._way_kinds({"railway": "platform", "tram": "yes"}) == []
    assert osm._way_kinds({"railway": "platform", "subway": "yes", "train": "yes"}) == ["platforms"]


def test_damaged_rows_of_the_details_files_are_left_out(tmp_path):
    from rstools.network import infra, osm
    data = {"points": [[1, 2, 3], [1, 2], [1, "x", 3], [1, 2, 3.5]], "ends": [[4, 5], [4, float("nan")], 7],
            "posts": [[6, 7, "AAA", 1.5], [6, 7, 8, 1.5]]}
    path = str(tmp_path / "infra.json.zst")
    infra.write(data, path)
    assert infra.load(path) == {"points": [[1, 2, 3]], "ends": [[4, 5]], "posts": [[6, 7, "AAA", 1.5]]}
    o = {k: [] for k in osm.KINDS}
    o["signals"] = [[1, 2, "T1"], [1, 2], [True, 2, "T2"]]
    o["platforms"] = [[[1, 2, 3, 4], "1"], [[1, 2, 3], "2"], [[1, 2, 3, 4]], [5, "3"]]
    o["electric"] = [[[1, 2, 3, 4], "o", 25000], [[1, 2, 3, 4], "o", "25000"]]
    path = str(tmp_path / "osm.json.zst")
    osm.write(o, path)
    got = osm.load(path)
    assert got["signals"] == [[1, 2, "T1"]] and got["platforms"] == [[[1, 2, 3, 4], "1"]]
    assert got["electric"] == [[[1, 2, 3, 4], "o", 25000]]


def _pb_varint(v: int) -> bytes:
    out = b""
    while True:
        out += bytes([(v & 0x7F) | (0x80 if v > 0x7F else 0)])
        v >>= 7
        if not v:
            return out


def _pbf_block(body: bytes, kind: str = "OSMData", said=None, size=None, packed=None) -> bytes:
    import struct
    import zlib
    data = zlib.compress(body) if packed is None else packed
    blob = (b"\x10" + _pb_varint(len(body) if said is None else said)
            + b"\x1a" + _pb_varint(len(data)) + data)
    header = b"\x0a" + _pb_varint(len(kind)) + kind.encode() + b"\x18" + _pb_varint(len(blob) if size is None
                                                                                     else size)
    return struct.pack(">I", len(header)) + header + blob


def test_an_openstreetmap_file_is_read_block_by_block_within_its_limits(tmp_path):
    import struct
    import zlib

    from rstools import limits
    from rstools.network import osm

    def blocks(raw: bytes):
        p = tmp_path / "t.osm.pbf"
        p.write_bytes(raw)
        return list(osm._blocks(str(p)))
    good = _pbf_block(b"\x0a\x00railway")
    assert blocks(_pbf_block(b"head", "OSMHeader") + good) == [b"\x0a\x00railway"]
    for raw, why in [(good[:-3], "cut short"), (good + b"\x00\x00", "cut short"),
                     (struct.pack(">I", 70000) + b"\x00" * 70000, "header is too large"),
                     (_pbf_block(b"x", said=5), "another size"),
                     (_pbf_block(b"x" * 10, packed=b"not zlib"), "damaged"),
                     (struct.pack(">I", 2) + b"\x0a\x05", "header is damaged")]:
        with pytest.raises(ValueError, match=why):
            blocks(raw)
    limits.use({"PBF_BLOB_MAX_BYTES": 1000})
    try:
        with pytest.raises(ValueError, match="larger than"):
            blocks(_pbf_block(b"", size=5000))
        with pytest.raises(ValueError, match="unpacks to more than"):
            blocks(_pbf_block(b"\x00" * 5000, packed=zlib.compress(b"\x00" * 5000)))
    finally:
        limits.reload()


def test_the_lines_coloured_by_trains_in_their_busiest_hour():
    net = model.build(_routes(), STATIONS)
    hours = model.busiest_hours(net)
    assert hours and all(v >= 1 for v in hours.values())
    assert [model.tph_band(n) for n in (1, 2, 3, 4, 5, 8, 9)] == [0, 0, 1, 1, 2, 2, 3]


def test_section4_possessions_on_the_network():
    """A possession checked (CheckResult.placed) drawn along a train's way between its ends; amber while in force,
    red while a train clashes, grey otherwise, the week round."""
    from types import SimpleNamespace as NS
    from rstools.mapdata import possessions as P
    net = model.build(_routes(), STATIONS)
    route = net.routes[0]
    tips = [p.loc for p in route.points if p.loc in net.places]
    a, b = tips[0], tips[-1]
    poss = NS(number="110.3", section="Alpha - Gamma", windows=[NS(start=60, end=120)])
    result = NS(placed=[(poss, [(a,), (b,)]), (NS(number="9", section="Nowhere", windows=[]), [("XXX",), ("YYY",)])],
                clashes=[NS(possession=poss, minutes=(90, 95), train="1A00XX")])
    bands = P.bands(result, net)
    assert len(bands) == 1 and bands[0].label == "110.3 Alpha - Gamma" and len(bands[0].path) >= 2
    band = bands[0]
    assert [P.state_at(band, m) for m in (30, 70, 92, 119, 120)] == [P.OFF, P.ON, P.CLASH, P.ON, P.OFF]
    assert P.state_at(band, 92 + P.WEEK) == P.CLASH                    # (the week round)


def test_section4_possessions_placed_from_the_rule_set_alone():
    """With no plan (Live, or no Attune XML), the rule set's possessions for a date are placed by their ends' names:
    'L/End' and 'Jn' taken off, a longer name found from its start, and of two places of one name the one nearest
    the other end; a section's possessions share one band; one place alone, or ends far apart, are left out."""
    from datetime import date
    from types import SimpleNamespace as NS
    from rstools.livefeed import position
    from rstools.mapdata import possessions as P
    net = model.railway_only()
    find = P.end_finder(net)
    assert find("Colchester L/End") == {"CLCHSTR"} and "ASHFKY" in find("Ashford")
    assert {"GLNGHMK", "GLHM"} <= find("Gillingham") and find("Nowhere At All Jn") == set()

    def poss(number, a, b, start, end=None, when=(date(2026, 12, 13), date(2027, 2, 14))):
        ends = (a, b) if b else (a,)
        return NS(number=number, section=f"{a} and {b}", ends=ends, windows=[NS(start=start, end=end or start + 60)],
                  periods=[NS(start=when[0], end=when[1])])
    rows = [poss("1", "Gillingham", "Rainham (Kent)", 60), poss("1", "Gillingham", "Rainham (Kent)", 1500),
            poss("2", "Colchester L/End", "Marks Tey", 60), poss("3", "Liverpool Street Station", "", 60),
            poss("4", "Brighton", "Inverness", 60), poss("5", "Colchester", "Witham", 60,
                                                         when=(date(2027, 5, 1), date(2027, 6, 1)))]
    statement = NS(possessions=rows)
    today = P.in_force_on(statement, date(2026, 12, 14))
    assert [p.number for p in today] == ["1", "1", "2", "3", "4"]
    assert P.in_force_on(statement, date(2026, 12, 11)) == []
    assert P.next_start(statement, date(2026, 12, 11)) == date(2026, 12, 13)
    place = position.place_finder(net)
    bands, lost = P.rule_bands(today, net, place, lambda a, b: [a, b], find)
    assert [b.label for b in bands] == ["1 Gillingham and Rainham (Kent)", "2 Colchester L/End and Marks Tey"]
    assert bands[0].windows == [(60, 120), (1500, 1560)] and lost == 1     # (Brighton - Inverness: far apart)
    assert bands[0].path[0] == place("GLNGHMK")                         # (Kent's Gillingham: by Rainham)
    assert P.state_at(bands[0], 1510) == P.ON and P.state_at(bands[0], 200) == P.OFF


def test_other_tools_results_marked_on_the_network():
    """Side by side items that say where they are are marked at their places (by TIPLOC or name) in the worst state
    there; units stabled overnight are counted where their last train ends; a unit's day is its trains in order,
    and the one it is on at a time."""
    from rstools.sidebyside.model import ADDED, CHANGED, ISSUE, SAME, SideItem
    from rstools.mapdata import marks
    net = model.build(_routes(), STATIONS)
    assert marks.place_of(net, "bbb") == "BBB" and marks.place_of(net, "Gamma") == "CCC"
    assert marks.place_of(net, "Nowhere") is None and marks.place_of(net, "") is None
    items = [SideItem("a", "Beta", "1A01", CHANGED, "Platform changed", where=("Beta",)),
             SideItem("b", "Beta", "1A02", ISSUE, "Too long", where=("BBB",)),
             SideItem("c", "Gamma", "2B01", ADDED, "Added", where=("CCC", "Gamma")),
             SideItem("d", "Alpha", "2B02", SAME, "No change", where=("AAA",)),
             SideItem("e", "Elsewhere", "2B03", CHANGED, "Moved", where=("Nowhere",)),
             SideItem("f", "None", "2B04", CHANGED, "No place given")]
    got, lost = marks.live_marks(items, net)
    assert [(m.tip, m.state, m.count) for m in got] == [("BBB", ISSUE, 2), ("CCC", ADDED, 1)] and lost == 1
    assert got[0].colour == marks.COLOURS[ISSUE]
    card = got[0].card("Beta")
    assert card[0] == ("Beta", "title") and card[1][0] == "1A01: Platform changed"
    many = marks.Mark("BBB", CHANGED, 9, [f"line {n}" for n in range(9)]).card("Beta")
    assert many[-1][0] == "... and 3 more"
    stabled = marks.stabling(net, 0)
    assert [(m.tip, m.count) for m in stabled] == [("CCC", 1)] and stabled[0].lines == ["1 unit here overnight",
                                                                                         "377/4 BI1"]
    assert marks.stabling(net, 6) == []                                     # (no train runs on Sunday)
    day = marks.unit_day(net, "BI1", 0)
    assert day == [0, 1] and marks.unit_day(net, "XX9") == []
    assert marks.on_now(net, day, 8 * 3600 + 100) == 0 and marks.on_now(net, day, 8.5 * 3600) == 0
    assert marks.on_now(net, day, 9 * 3600 + 200) == 1 and marks.on_now(net, day, 3600) == 0


def _gp(kind: int, body: bytes) -> bytes:
    """A GeoPackage geometry: the 'GP' header (no envelope) and little-endian WKB."""
    import struct
    return b"GP\x00\x01" + struct.pack("<i", 27700) + struct.pack("<BI", 1, kind) + body


def _ring(points) -> bytes:
    import struct
    return struct.pack("<I", len(points)) + b"".join(struct.pack("<dd", x, y) for x, y in points)


def test_the_background_map_made_from_os_open_zoomstack(tmp_path):
    """The background's layers are read from an OS Open Zoomstack GeoPackage: areas (with their holes) and lines
    simplified, small islands left out, names kept by kind; stored small and read back in metres."""
    import sqlite3
    import struct

    from rstools.network import basemap
    path = tmp_path / "zoomstack.gpkg"
    db = sqlite3.connect(str(path))
    big = [(500000, 100000), (510000, 100000), (510000, 110000), (500000, 110000), (500000, 100000)]
    lake = [(502000, 102000), (503000, 102000), (503000, 103000), (502000, 103000), (502000, 102000)]
    islet = [(520000, 100000), (520100, 100000), (520100, 100100), (520000, 100000)]
    for table in ("land", "urban_areas", "surfacewater", "national_parks", "waterlines", "roads_national"):
        db.execute(f'CREATE TABLE "{table}" (id INTEGER, geom BLOB, type TEXT)')
    db.execute('CREATE TABLE "names" (id INTEGER, geom BLOB, type TEXT, name1 TEXT)')
    db.execute("INSERT INTO land VALUES (1, ?, NULL)", (_gp(3, struct.pack("<I", 2) + _ring(big) + _ring(lake)),))
    db.execute("INSERT INTO land VALUES (2, ?, NULL)", (_gp(3, struct.pack("<I", 1) + _ring(islet)),))
    road = [(500000, 105000), (505000, 105010), (510000, 105000)]
    db.execute("INSERT INTO roads_national VALUES (1, ?, 'Motorway')", (_gp(2, _ring(road)),))
    db.execute("INSERT INTO roads_national VALUES (2, ?, 'Primary')", (_gp(2, _ring(road)),))
    db.execute("INSERT INTO names VALUES (1, ?, 'City', 'Testchester')", (_gp(1, struct.pack("<dd", 505000, 105000)),))
    db.execute("INSERT INTO names VALUES (2, ?, 'Hamlet', 'Nowhere')", (_gp(1, struct.pack("<dd", 505000, 105000)),))
    db.commit()
    db.close()
    data = basemap.from_gpkg(str(path))
    assert len(data["land"]) == 1 and len(data["land"][0]) == 2              # (the islet left out; the lake a hole)
    assert len(data["motorways"]) == 1 and len(data["primary"]) == 1 and data["urban"] == []
    assert data["names"] == [[505000, 105000, basemap.NAMES.index("City"), "Testchester"]]
    out = str(tmp_path / "basemap.json.zst")
    basemap.write(data, out)
    got = basemap.load(out)
    assert basemap.load(out, keep=False) == got and basemap.load(out, keep=False) is not got   # (read afresh)
    assert got["land"][0][0][:4] == big[:4] and len(got["motorways"][0][0]) == 2   # (simplified: a straight road)
    assert got["names"] == [(505000, 105000, 1, "Testchester")]
    assert basemap.unpack(basemap._pack([(1234, 5678), (1234, 5678), (1300, 5700)])) == [(1230, 5680), (1300, 5700)]
    assert basemap.load(str(tmp_path / "missing.json.gz")) == {}
    assert len(basemap.load()["names"]) > 10000                       # (the shipped background: all of GB)


def test_every_routes_detail_from_network_rails_timetable(tmp_path, monkeypatch):
    """The day's national timetable: each place's trains (calls, operators, platforms, busiest hour, next
    departures), each stretch's busiest hour, any train found by headcode and its whole planned way."""
    import datetime as dt

    from rstools.livefeed import schedule
    from rstools.mapdata import national
    h = 3600

    def plan(uid, head, op, start, plat="1"):
        return schedule.Plan(uid, head, op, "OO", "EMU", [
            schedule.Call("AAA", None, start, None, plat, "", True),
            schedule.Call("JNC", None, None, start + 300),
            schedule.Call("BBB", start + 600, None, None, "2", "", True)])
    plans = [plan("U1", "1A01", "SN", 8 * h), plan("U2", "1A02", "SN", 8 * h + 900),
             plan("U3", "2B01", "SE", 9 * h, plat="3"), plan("U4", "1A01", "SN", 18 * h)]
    nat = national.National(plans)
    assert nat.calls("AAA") == 4 and nat.calls("JNC") == 0
    assert nat.busiest() == {("AAA", "JNC"): 2, ("BBB", "JNC"): 2}
    assert nat.find("1a01", 18 * h + 60).uid == "U4" and nat.find("9Z99", 0) is None
    hhmm = lambda s: f"{s // 3600:02d}:{s % 3600 // 60:02d}"
    rows = dict(nat.place_rows("AAA", 8 * h + 600, {"BBB": "Beta"}.get, hhmm))
    assert rows["Network Rail's timetable"] == "4 calls and 0 passes today, all operators"
    assert rows["Operators"] == "Southern 3, Southeastern 1" and rows["Busiest hour"].startswith("08:00 to 09:00")
    assert rows["Platforms"] == "1 (3), 3 (1)" and rows["Next 08:15"].startswith("1A02 to Beta, platform 1")
    assert nat.place_rows("ZZZ", 0) == [("Network Rail's timetable", "No train is timed here today.")]
    places = {"AAA": (0.0, 0.0), "JNC": (5.0, 0.0), "BBB": (10.0, 0.0)}
    way = national.plan_way(plans[0], places.get, lambda a, b: [places[a], places[b]])
    assert way == [(0.0, 0.0), (5.0, 0.0), (10.0, 0.0)]
    monkeypatch.setattr(schedule, "store_dir", lambda: str(tmp_path))
    assert national.load_today(dt.date(2026, 12, 7)) is None
    schedule.save_day(plans, dt.date(2026, 12, 7))
    got = national.load_today(dt.date(2026, 12, 7))
    assert got is not None and len(got.plans) == 4



def test_timing_points_placed_wrongly_are_left_out():
    """A timing point no train could reach from its neighbours in the timetable at a sensible speed (BPLAN puts a
    few in the wrong place) is left out of every route's stretches, and of Live's places."""
    from rstools.livefeed import position, schedule
    from rstools.mapdata import national
    spots = {"AAA": (0.0, 0.0), "BBB": (2000.0, 0.0), "CCC": (4000.0, 0.0), "WRONG": (300000.0, 500000.0)}
    plans = [schedule.Plan(f"U{i}", "1A01", "SN", "", "", [schedule.Call(t, None, 3600 * 8 + 60 * j, None)
                                                         for j, t in enumerate(("AAA", "WRONG", "BBB", "CCC"))])
             for i in range(3)]
    assert national.doubtful(plans, spots.get) == {"WRONG"}
    nat = national.National(plans)
    nat_bad = national.doubtful(plans, spots.get)
    assert nat_bad == {"WRONG"}
    net = model.Network()
    net.north = 1000000.0
    net.places = {"AAA": (0.0, 0.0)}
    place = position.place_finder(net, {"WRONG", "AAA"})
    assert place("WRONG") is None and place("AAA") == (0.0, 0.0)          # (the plan's own place always counts)
    assert nat.find("1A01", 8 * 3600) is not None


def test_each_unit_is_paired_with_its_own_fleet():
    """A train's fleets are each fleet once (Route.fleets): its units are paired with their own fleets
    (Route.unit_fleets), never zipped with that list, on the card, the stabling marks and the seats."""
    from rstools.mapdata import marks, seats
    from rstools.trackmap.route import formation_text, unit_fleets
    h = 3600
    pts = [("AAA", "Alpha", None, 8 * h), ("CCC", "Gamma", 8 * h + 900, None)]
    three = _route("1A01XX", pts, units=("U1", "U2", "U3"), fleets=("377/4",))
    mixed = _route("1A02XX", pts, units=("U1", "B1"), fleets=("387/1", "377/4"))
    mixed.unit_fleets = ["377/4", "387/1"]
    gap = _route("1A03XX", pts, units=("U1", "B1"), fleets=("387/1", "377/4"))
    gap.unit_fleets = ["377/4", ""]
    assert unit_fleets(three) == ["377/4"] * 3 and unit_fleets(mixed) == ["377/4", "387/1"]
    assert unit_fleets(gap) == ["377/4", ""] and unit_fleets(_route("1A04XX", pts, units=("U1", "B1"),
                                                                    fleets=("387/1", "377/4"))) == ["", ""]
    assert formation_text(mixed) == "377/4 U1 + 387/1 B1"
    assert formation_text(_route("1A04XX", pts, units=("U1", "B1"), fleets=("387/1", "377/4"))) == \
        "U1 + B1 (387/1, 377/4)"
    net = model.build([mixed], STATIONS)
    assert "377/4 U1 + 387/1 B1" in [text for text, _k in model.card(net, model.Spot(0, 0, 0, 0, True), 8 * h)]
    assert sorted(line for m in marks.stabling(net) for line in m.lines[1:]) == ["377/4 U1", "387/1 B1"]

    class Fleet:
        def get(self, cls):
            from rstools.statspack.fleet import FleetInfo
            return {"377/4": FleetInfo("377/4", "SN", "EMU", 4, 20, 200, 100, None, None, None, None)}.get(cls)
    got = seats.train_seats(three, Fleet())
    assert (got.units, got.seats, got.standing, got.unknown) == (3, 660, 300, [])
    got = seats.train_seats(gap, Fleet())
    assert (got.units, got.seats, got.unknown) == (1, 220, [seats.NOT_KNOWN])


def test_a_graph_freed_never_lends_its_lines_to_one_made_at_its_address():
    """The railway's lines, track index and zoomed-out lines are kept by the object's id: an entry whose object is not
    the one asked about (its id used again after it was freed) is made again, and only a few railways are kept."""
    first, second = _rails(), _rails()
    second["nodes"][4] = [505000, 120000]
    net = model.build(_routes(), STATIONS)
    stale = model._railway(first, net.north)
    with model._RAILWAY_LOCK:
        model._RAILWAYS[(id(second), net.north)] = model._RAILWAYS.pop((id(first), net.north))
    assert model._railway(second, net.north) is not stale            # (made for the graph asked about)
    for k in range(model.RAILWAYS_KEPT + 3):
        model._railway(_rails(), net.north + k)
    assert len(model._RAILWAYS) <= model.RAILWAYS_KEPT
    cells, lines, _faint = model._track_index(net, first, None)
    model._TRACK_INDEX[(id(second), id(None), net.north)] = model._TRACK_INDEX.pop((id(first), id(None), net.north))
    assert model._track_index(net, second, None)[1] != lines          # (Delta moved north: not the first's)
    ref = {"lines": [([500000, 100000, 510000, 100000], False)], "joins": []}
    other = {"lines": [([500000, 200000, 510000, 200000], False)], "joins": []}
    drawn = model.overview_lines(net, ref)
    model._OVERVIEW[(id(other), net.north)] = model._OVERVIEW.pop((id(ref), net.north))
    assert model.overview_lines(net, other) != drawn
    model._RAILWAYS.clear()
    model._TRACK_INDEX.clear()
    model._OVERVIEW.clear()


def test_the_shipped_network_layers_have_a_limit_of_their_own(tmp_path):
    """Each shipped network layer is unpacked within NETWORK_DATA_MAX_BYTES (TPS alone is ~13 MB), not the station
    list's limit."""
    from rstools import limits
    from rstools.network import bplan, infra, mileage, osm, places, tps, tracks
    files = {}
    for name, mod, data in (("infra", infra, {"points": [[1, 2, 3]], "ends": [], "posts": []}),
                            ("tracks", tracks, _rails())):
        files[name] = (mod, str(tmp_path / f"{name}.json.gz"))
        mod.write(data, files[name][1])
    limits.use({"STATIONS_MAX_BYTES": 10})
    try:
        assert infra.load(files["infra"][1])["points"] == [[1, 2, 3]] and tracks.load(files["tracks"][1]) == _rails()
    finally:
        limits.reload()
    for mod in (infra, tracks):
        mod._CACHE.clear()
    limits.use({"NETWORK_DATA_MAX_BYTES": 10})
    try:
        assert infra.load(files["infra"][1])["points"] == [] and tracks.load(files["tracks"][1])["nodes"] == []
    finally:
        limits.reload()
        for mod in (infra, tracks):
            mod._CACHE.clear()
    import inspect
    for mod in (bplan, infra, mileage, osm, places, tps, tracks):
        assert "NETWORK_DATA_MAX_BYTES" in inspect.getsource(mod.load if mod is not tps else tps.load_model)


def test_timing_points_far_apart_on_a_rural_line_are_not_taken_for_wrong():
    """Highland and main-line timing points 30 to 45 km apart, timed at 90 to 180 km/h, are placed rightly (4.35.1:
    judged by distance alone, stations such as Elgin, Alnmouth and Diss were left out, and with them other
    operators' live trains); one 300 km off, timed 15 minutes away, is not."""
    from rstools.livefeed import schedule
    from rstools.mapdata import national
    spots = {"FORRES": (0.0, 0.0), "ELGIN": (30000.0, 0.0), "KEITH": (60000.0, 0.0), "HUNTLY": (105000.0, 0.0),
             "FAR": (105000.0, 300000.0)}
    def plan(uid, stops, mins):
        return schedule.Plan(uid, "1H01", "SR", "", "", [schedule.Call(t, 8 * 3600 + 60 * m, 8 * 3600 + 60 * m, None)
                                                          for t, m in zip(stops, mins, strict=True)])
    plans = [plan("A", ("FORRES", "ELGIN", "KEITH", "HUNTLY"), (0, 12, 32, 47)),
             plan("B", ("FORRES", "ELGIN", "KEITH", "HUNTLY"), (0, 10, 25, 40)),
             plan("C", ("KEITH", "FAR", "HUNTLY"), (0, 15, 30))]
    assert national.doubtful(plans, spots.get) == {"FAR"}


def test_release_lets_go_of_the_larger_data_and_it_is_read_again_when_needed(monkeypatch):
    import rstools.network as network_data
    from rstools.network import model, overlays
    monkeypatch.setitem(model._DETAIL, 0, ("kept", []))
    monkeypatch.setitem(overlays._LAYERS, ("x", 1.0), None)
    assert network_data.release() >= 2
    assert not model._DETAIL and not overlays._LAYERS
    assert network_data.release() == 0                        # nothing left to let go


def test_mileages_are_stored_in_steps_and_read_back_the_same(tmp_path):
    from compression import zstd
    import json

    from rstools.network import mileage
    lines = [("BTH1", [(530000, 180000, 0.0), (530120, 180400, 0.2591), (531000, 181000, 1.0057)]),
             ("XYZ", [(400000, 100000, 12.5), (399000, 100500, 11.8125)])]
    out = tmp_path / "mileage.json.zst"
    mileage.write(lines, str(out))
    data = json.loads(zstd.decompress(out.read_bytes()))
    assert data["packed"] == 1 and data["lines"][0][2] == [0, 2591, 7466]
    assert mileage.load(str(out)) == lines
    old = tmp_path / "old.json.gz"                            # (a file from before 4.35.9: points as they are)
    old.write_bytes(zstd.compress(json.dumps({"lines": [["XYZ", [c for p in lines[1][1] for c in p]]]}).encode()))
    assert mileage.load(str(old)) == lines[1:]


def test_track_links_mapped_twice_are_kept_once_and_simplified_finely():
    """Two of Network Rail's links with the same line (either way round, under different asset numbers) make one
    edge; a branch still joins the main line at the very point; a bend 3 m off the straight is kept."""
    from rstools.network import tracks
    main = [(500000.0, 100000.0), (500500.0, 100003.0), (501000.0, 100000.0)]
    branch = [(500500.0, 100003.0), (500500.0, 100500.0)]
    graph = tracks.pieces_of([main, list(reversed(main)), branch, list(main)], tol=2.0)
    assert len(graph["edges"]) == 3                                     # (main in two at the branch, the branch)
    assert sorted(graph["nodes"]) == [[500000, 100000], [500500, 100003], [500500, 100500], [501000, 100000]]
    bend = [(500000.0, 100000.0), (500500.0, 100003.0), (501000.0, 100000.0), (501500.0, 100000.0)]
    assert tracks.pieces_of([bend], tol=8.0)["edges"] == [[0, 1, []]]   # (8 m: the 3 m bend smoothed away)
    assert tracks.pieces_of([bend], tol=2.0)["edges"] == [[0, 1, [500500, 100003]]]
    assert tracks.SIMPLIFY < 4.5                                        # (finer than the space between two tracks)
    loop = [(500000.0, 100000.0), (500100.0, 100004.0), (500200.0, 100000.0)]       # (a loop's other track: kept)
    near = [(500000.0, 100000.0), (500100.0, 100001.0), (500200.0, 100000.0)]       # (the same track, 1 m off)
    straight = [(500000.0, 100000.0), (500200.0, 100000.0)]
    assert len(tracks.pieces_of([straight, loop, near], tol=0.5)["edges"]) == 2


def test_the_track_file_is_stored_compactly_and_older_files_still_read(tmp_path):
    from rstools.network import tracks
    path = tmp_path / "t.json.gz"
    tracks.write(_rails(), str(path))
    data = json.loads(zstd.decompress(path.read_bytes()))
    assert data["compact"] == 1 and data["nodes"][:4] == [500000, 100000, 5000, 3000]
    assert data["ends"][:4] == [0, 1, 0, 1] and data["mids"][0] == [2500, 2500]
    old = tmp_path / "old.json.gz"                            # (a file from before 4.35.23: nodes as they are)
    old.write_bytes(zstd.compress(json.dumps({"packed": 1, "nodes": _rails()["nodes"],
                                              "edges": [[0, 1, [502500, 102500]]]}).encode()))
    assert tracks.load(str(old))["edges"] == [[0, 1, [502500, 102500]]]
    for name, bad in (("index", dict(data, ends=[0, 99] + data["ends"][2:])),
                      ("count", dict(data, mids=data["mids"][:-1])), ("text", dict(data, mids=["x"] * 4))):
        p = tmp_path / f"{name}.json.gz"
        p.write_bytes(zstd.compress(json.dumps(bad).encode()))
        assert tracks.load(str(p)) == {"nodes": [], "edges": []}, name


def _box(e0, n0, e1, n1):
    return [e0, n0, e1, n0, e1, n1, e0, n1, e0, n0]


def test_platforms_are_lined_up_with_the_tracks_drawn():
    """An island OpenStreetMap draws 3 m off, so that Network Rail's track runs through it, is put between its two
    tracks, each edge 1.6 m from its track; a side platform the track runs through is moved clear, its width kept;
    a platform with no track near, or one already lined up, is left as it is."""
    from rstools.network import platfit
    graph = {"nodes": [[500000, 100000], [500400, 100000], [500000, 100008], [500400, 100008],
                       [600000, 100000], [600400, 100000]], "edges": [[0, 1, []], [2, 3, []], [4, 5, []]]}
    tracks = platfit.Tracks(graph)

    def across(flat):
        ns = flat[1::2]
        return min(ns), max(ns)
    island = platfit.fit(_box(500100, 100003, 500300, 100009), tracks)    # (the upper track runs through it)
    assert island is not None and across(island) == (100002, 100006)     # (1.6 m from each, in whole metres)
    side = platfit.fit(_box(600100, 99998, 600300, 100003), tracks)
    assert side is not None
    lo, hi = across(side)
    assert (lo, hi) in ((100002, 100007), (99993, 99998)) and hi - lo == 5
    assert platfit.fit(_box(550100, 100003, 550300, 100009), tracks) is None
    rows, moved = platfit.fit_all([[island, "1;2"], [side, "1"]], graph)
    assert moved == 0 and rows == [[island, "1;2"], [side, "1"]]


def test_moorgates_platforms_9_and_10_are_between_their_tracks():
    """OpenStreetMap has both about 10 m east of the tracks: as shipped, an island between the two, and tidying the
    data again leaves them there."""
    import math

    from rstools.network import osm, platfit, tracks
    rows = [r for r in osm.load()["platforms"] if r[1] in ("9", "10") and 532700 < r[0][0] < 532850
            and 181650 < r[0][1] < 181850]
    assert sorted(r[1] for r in rows) == ["10", "9"]
    graph = tracks.load()
    near = []
    for a, b, mid in graph["edges"]:
        pts = [graph["nodes"][a][:2], *zip(mid[::2], mid[1::2]), graph["nodes"][b][:2]]
        near += [(p, q) for p, q in zip(pts, pts[1:]) if abs(p[0] - 532775) < 400 and abs(p[1] - 181760) < 400]

    def sides(flat):
        """Metres from the platform's middle to the nearest track west of it and east of it."""
        n = len(flat) // 4 * 2
        x, y = (flat[n - 2] + flat[n]) / 2, (flat[n - 1] + flat[n + 1]) / 2
        at = [p[0] + (q[0] - p[0]) * (y - p[1]) / (q[1] - p[1]) - x for p, q in near
              if min(p[1], q[1]) <= y <= max(p[1], q[1]) and p[1] != q[1]]
        return min((-d for d in at if d < 0), default=math.inf), min((d for d in at if d > 0), default=math.inf)
    for flat, ref in rows:
        west, east = sides(flat)
        assert (west if ref == "9" else east) < 3.0 and max(west, east) < 15, ref
    assert platfit.fit_all([list(r) for r in rows], graph)[1] == 0


def test_tunnels_and_bridges_are_drawn_on_the_tracks_they_run_along():
    """A tunnel OpenStreetMap maps 15 m off Network Rail's double track (drawn as it was, a third line beside them) is
    redrawn along both tracks for its own length; a bridge mapped 1 m off the upper track, away from the lower, takes
    in that track only; one far from every track is left out; and a second run changes nothing."""
    from rstools.network import onrails
    graph = {"nodes": [[500000, 100000], [501000, 100000], [500000, 100004], [501000, 100004]],
             "edges": [[0, 1, []], [2, 3, []]]}
    tunnel = [[500200, 100017, 500500, 100019, 500600, 100017], "Hill Tunnel"]
    bridge = [[500800, 100005, 500850, 100005], "River Bridge"]
    stray = [[500200, 100200, 500600, 100200], "Far Tunnel"]
    got = onrails.along([tunnel, bridge, stray], graph)
    assert {name for _flat, name in got} == {"Hill Tunnel", "River Bridge"}
    tunnels = sorted((f[1], f[0], f[-2]) for f, name in got if name == "Hill Tunnel")
    assert [n for n, _a, _b in tunnels] == [100000, 100004]               # (on each track, not beside them)
    assert all(abs(a - 500200) <= 1.5 and abs(b - 500600) <= 1.5 for _n, a, b in tunnels)
    bridges = [f for f, name in got if name == "River Bridge"]
    assert len(bridges) == 1 and set(bridges[0][1::2]) == {100004}
    assert onrails.along(got, graph) == got
    signals = [[500300, 100015, "T12"], [500400, 100000, "T14"], [500500, 100090, "T16"]]
    placed = onrails.onto(signals, graph, 30.0)
    assert placed == [[500300, 100004, "T12"], [500400, 100000, "T14"], [500500, 100090, "T16"]]
    assert onrails.onto(placed, graph, 30.0) == placed


def test_openstreetmap_details_kept_to_the_railway():
    """Signals mapped twice are one (the numbered one kept); signals and level crossings far from every track (a
    heritage line, a siding only OpenStreetMap has) are left out, those near a shipped track kept; a pipeline bundle's
    track is not a railway; a third rail said to carry 25 kV, or a voltage of 0, is not given."""
    from rstools.network import osm
    graph = {"nodes": [[500000, 100000], [501000, 100000]], "edges": [[0, 1, []]]}
    data = {k: [] for k in osm.KINDS}
    data["signals"] = [[500100, 100005, ""], [500101, 100006, "T12"], [500300, 100004, "T14"],
                       [600500, 100010, "S1"], [500500, 100200, "H3"]]
    data["crossings"] = [[500700, 100020, "Near LC"], [550000, 100000, "Heritage LC"], [600900, 99990, "Yard LC"]]
    got = osm.on_tracks(data, graph)
    assert sorted(r[2] for r in got["signals"]) == ["T12", "T14"]
    assert sorted(r[2] for r in got["crossings"]) == ["Near LC"]
    assert data["signals"][0][2] == ""                                   # (the input left as it was)
    data["platforms"] = [[[500100, 100006, 500300, 100006], "1"], [[500100, 100500, 500300, 100500], "Heritage"]]
    data["tunnels"] = [[[500100, 100000, 500900, 100000], "Main"], [[500900, 100000, 501900, 100400], "Metro"],
                       [[600100, 100000, 600400, 100000], "Siding"]]
    data["bridges"] = [[[500200, 100300, 500300, 100300], "Tram"]]
    got = osm.on_tracks(data, graph)
    assert [r[1] for r in got["platforms"]] == ["1"]                     # (a platform away from every track: none)
    assert [r[1] for r in got["tunnels"]] == ["Main"] and got["bridges"] == []   # (mostly away: none)
    near = osm.near_tracks(graph, 30.0)
    assert near(500500, 100025) and not near(500500, 100080)
    bundle = {"railway": "rail", "usage": "industrial", "service": "yard", "name": "Subsea 7 Bundle Track",
              "note": "Pipeline building"}
    assert osm._way_kinds(bundle) == []
    assert osm._way_kinds({"railway": "rail", "usage": "industrial", "name": "Grain Terminal", "bridge": "yes"}) == [
        "bridges"]
    assert osm._volts({"electrified": "rail", "voltage": "25000"}) == 0
    assert osm._volts({"electrified": "rail", "voltage": "750"}) == 750
    assert osm._volts({"electrified": "contact_line", "voltage": "25000;1500"}) == 25000
    assert osm._volts({"electrified": "contact_line", "voltage": "0"}) == 0
    assert osm._volts({"electrified": "contact_line", "voltage": "lots"}) == 0
    assert osm._volts({"electrified": "contact_line", "voltage": "60000"}) == 0


def test_mileposts_of_closed_lines_are_left_out(tmp_path, monkeypatch):
    """A milepost more than POST_NEAR metres from every shipped track (a closed line's) is left out of the details
    file; one beside a track, the points and the track ends are kept."""
    import sqlite3
    import struct

    from rstools.network import grid, infra
    monkeypatch.setattr(grid, "utm30_to_bng", lambda e, n: (e, n))        # (the test's places are already grid)
    path = tmp_path / "model.gpkg"
    db = sqlite3.connect(str(path))
    db.execute("CREATE TABLE VectorNodes (CONNECTED_ INTEGER, geom BLOB)")
    db.execute("CREATE TABLE Waymarks (ELR TEXT, M_SYSTEM TEXT, WAYMARK_VA REAL, geom BLOB)")
    db.execute("INSERT INTO VectorNodes VALUES (3, ?)", (_gp(1, struct.pack("<dd", 500500, 100000)),))
    db.execute("INSERT INTO VectorNodes VALUES (1, ?)", (_gp(1, struct.pack("<dd", 501000, 100000)),))
    db.execute("INSERT INTO Waymarks VALUES ('AAA', 'M', 1.044, ?)", (_gp(1, struct.pack("<dd", 500200, 100010)),))
    db.execute("INSERT INTO Waymarks VALUES ('OLD', 'M', 2.0, ?)", (_gp(1, struct.pack("<dd", 500200, 100300)),))
    db.commit()
    db.close()
    graph = {"nodes": [[500000, 100000], [501000, 100000]], "edges": [[0, 1, []]]}
    got = infra.from_gpkg(str(path), graph)
    assert [p[2] for p in got["posts"]] == ["AAA"] and got["points"] == [[500500, 100000, 3]]
    assert got["ends"] == [[501000, 100000]]
    assert [p[2] for p in infra.from_gpkg(str(path))["posts"]] == ["AAA", "OLD"]    # (no tracks given: all kept)


def test_the_details_sorted_in_a_helper_process_are_the_same_as_sorted_here(monkeypatch):
    from rstools.network import model
    net = model.Network()
    net.places = {"_": (0.0, 0.0)}
    net.north = 1300000.0
    model._DETAIL.clear()
    model.detail_in(net, (0.0, 0.0, 0.0, 0.0), model.POINTS_FROM)
    here = model._DETAIL[0][1]
    model._DETAIL.clear()
    model.make_detail(net, apart=True)
    assert model.detail_made(net)
    norm = lambda cells: sorted((k, sorted(map(repr, v))) for k, v in cells.items())
    assert norm(model._DETAIL[0][1]) == norm(here)
    (cx, cy) = next(iter(here))                                         # (one cell with details, and around it)
    box = ((cx - 1) * 20.0, (cy - 1) * 20.0, (cx + 2) * 20.0, (cy + 2) * 20.0)
    assert model.detail_in(net, box, model.POSTS_FROM) == model._in_box(here, box, model.POSTS_FROM, model.Detail())
    model._DETAIL.clear()


def test_crowded_detail_labels_are_written_only_where_clear():
    from rstools.network import model
    labels = [(100.0, 100.0, "T273", 8.0), (104.0, 102.0, "T275", 8.0), (100.0, 140.0, "BTH1 4m 20ch", 8.0),
              (300.0, 100.0, "T301", 8.0)]
    assert model.labels_apart(labels) == [0, 2, 3]                     # the second sat on the first
    assert model.labels_apart(labels, taken=[(290.0, 90.0, 340.0, 104.0)]) == [0, 2]   # (clear of a name too)


def test_a_geopackage_in_a_folder_with_a_hash_is_opened_read_only(tmp_path):
    """'file:{path}' cut the name at a '#', so SQLite made an empty file and said it had no tables (audit 4)."""
    import sqlite3

    from rstools.network.gpkg import open_gpkg
    folder = tmp_path / "maps #2"
    folder.mkdir()
    made = sqlite3.connect(folder / "model.gpkg")
    made.execute("CREATE TABLE t (x)")
    made.execute("INSERT INTO t VALUES (7)")
    made.commit()
    made.close()
    db = open_gpkg(str(folder / "model.gpkg"))
    try:
        assert db.execute("SELECT x FROM t").fetchall() == [(7,)]
        with pytest.raises(sqlite3.OperationalError):
            db.execute("INSERT INTO t VALUES (8)")                   # read-only
    finally:
        db.close()
    with pytest.raises(OSError):
        open_gpkg(str(folder / "missing.gpkg"))
    assert sorted(p.name for p in folder.iterdir()) == ["model.gpkg"]   # nothing made beside it


def _wkb(kind: int, body: bytes, order: int = 1) -> bytes:
    import struct
    return struct.pack("<B", order) + struct.pack("<I" if order else ">I", kind) + body


def test_one_geopackage_reader_gives_each_builder_the_shapes_it_read_before():
    """Audit 4: tracks, mileage, infra and basemap each decoded GeoPackage geometries their own way; one reader
    (rstools.network.gpkg) now gives each the same: points, lines and areas, multi-part geometries and collections
    as their parts, Z and M left out, any envelope and either byte order; a line reader for lines only and a point
    reader for points only."""
    import struct

    from rstools.network import gpkg
    line = _ring([(1.0, 2.0), (3.0, 4.0)])
    assert gpkg.shapes(_gp(2, line)) == [("line", [[(1.0, 2.0), (3.0, 4.0)]])]
    z = struct.pack("<I", 2) + struct.pack("<ddd", 1, 2, 9) + struct.pack("<ddd", 3, 4, 9)        # LineString Z
    zm = struct.pack("<I", 1) + struct.pack("<dddd", 5, 6, 9, 9)                                   # ... ZM
    multi = _gp(1005, struct.pack("<I", 2) + _wkb(1002, z) + _wkb(1002, z))
    assert gpkg.lines(multi) == [[(1.0, 2.0), (3.0, 4.0)]] * 2
    assert gpkg.lines(_gp(3002, zm)) == [[(5.0, 6.0)]]
    big = struct.pack(">I", 1) + struct.pack(">dd", 7, 8)                                         # big-endian
    enveloped = b"GP\x00" + bytes([2 << 1 | 1]) + struct.pack("<i", 27700) + bytes(48) + _wkb(2, big, 0)
    assert gpkg.lines(enveloped) == [[(7.0, 8.0)]]
    square = [(0.0, 0.0), (4.0, 0.0), (4.0, 4.0), (0.0, 0.0)]
    hole = [(1.0, 1.0), (2.0, 1.0), (2.0, 2.0), (1.0, 1.0)]
    area = _gp(6, struct.pack("<I", 1) + _wkb(3, struct.pack("<I", 2) + _ring(square) + _ring(hole)))
    assert gpkg.shapes(area) == [("area", [square, hole])] and gpkg.lines(area) == [] and gpkg.point(area) is None
    mixed = _gp(7, struct.pack("<I", 2) + _wkb(1, struct.pack("<dd", 9, 9)) + _wkb(2, line))
    assert [k for k, _r in gpkg.shapes(mixed)] == ["point", "line"] and gpkg.lines(mixed) == []
    assert gpkg.point(_gp(1, struct.pack("<dd", 5, 6))) == (5.0, 6.0) and gpkg.point(_gp(2, line)) is None
    assert gpkg.point(_gp(1001, struct.pack("<ddd", 5, 6, 7))) == (5.0, 6.0)
    for nothing in (None, b"", b"not a geometry", _gp(4, struct.pack("<I", 0))):     # (a multipoint is not read)
        assert gpkg.shapes(nothing) == [] and gpkg.point(nothing) is None and gpkg.lines(nothing) == []


@pytest.mark.parametrize("blob", [
    b"GP\x00\x01", _gp(2, b"\x05\x00\x00\x00" + bytes(16)), _gp(2, b"\xff\xff\xff\x7f"), _gp(1, bytes(8)),
    _gp(5, b"\xff\xff\xff\x7f"), _gp(3, b"\x01\x00\x00\x00\x09\x00\x00\x00"), b"GP\x00\x01" + bytes(4) + b"\x01",
    _gp(7, b"\x01\x00\x00\x00" + (b"\x01\x07\x00\x00\x00\x01\x00\x00\x00" * 40)),
])
def test_a_damaged_geopackage_geometry_is_refused_before_it_is_unpacked(blob):
    """A header or count running past the geometry's end (a count of two thousand million points is refused, not
    made room for) and collections nested too deep raise ValueError, not a struct error or a hang."""
    from rstools.network import gpkg
    with pytest.raises(ValueError):
        gpkg.shapes(blob)


def test_the_geopackage_builders_close_the_file_when_a_geometry_is_damaged(tmp_path, monkeypatch):
    """tracks.read_links and basemap.from_gpkg closed their GeoPackage only when every row read well (audit 4): a
    damaged geometry now leaves it closed, so the file can be removed. A good one still reads, Z dropped."""
    import os
    import sqlite3
    import struct

    from rstools.network import basemap, grid, tracks
    monkeypatch.setattr(grid, "utm30_to_bng", lambda e, n: (e, n))
    path = tmp_path / "model.gpkg"
    db = sqlite3.connect(str(path))
    db.execute("CREATE TABLE NetworkLinks (fid INTEGER, ASSETID TEXT, geom BLOB)")
    z = struct.pack("<I", 2) + struct.pack("<ddd", 500000, 100000, 9) + struct.pack("<ddd", 500100, 100000, 9)
    db.execute("INSERT INTO NetworkLinks VALUES (1, 'A', ?)", (_gp(1005, struct.pack("<I", 1) + _wkb(1002, z)),))
    db.commit()
    db.close()
    assert tracks.read_links(str(path)) == [[(500000.0, 100000.0), (500100.0, 100000.0)]]
    db = sqlite3.connect(str(path))
    db.execute("INSERT INTO NetworkLinks VALUES (2, 'B', ?)", (_gp(2, b"\xff\xff\xff\x7f"),))
    for table in ("land", "urban_areas", "surfacewater", "national_parks", "waterlines", "roads_national"):
        db.execute(f'CREATE TABLE "{table}" (id INTEGER, geom BLOB, type TEXT)')
    db.execute('CREATE TABLE "names" (id INTEGER, geom BLOB, type TEXT, name1 TEXT)')
    db.execute("INSERT INTO land VALUES (1, ?, NULL)", (_gp(3, b"\xff\xff\xff\x7f"),))
    db.commit()
    db.close()
    with pytest.raises(ValueError):
        tracks.read_links(str(path))
    with pytest.raises(ValueError):
        basemap.from_gpkg(str(path))
    os.remove(path)                                      # (Windows refuses while a connection holds it open)


@pytest.mark.parametrize("data", [{"places": [1]}, {"places": {"X": 5}}, {"chains": 5}, {"chains": [5]}, [1, 2]])
def test_shipped_data_of_the_wrong_shape_reads_as_empty(tmp_path, data):
    """Valid JSON that is not the list's shape is no list, as an unreadable file is, not an error (audit 4)."""
    from rstools.network import places, tps
    path = str(tmp_path / "x.json.gz")
    with zstd.open(path, "wt", encoding="utf-8") as fh:
        json.dump(data, fh)
    assert places.load(path) == {}
    got = tps.load_model(path)
    assert got.chains == [] or all(c is not None for c in got.chains)


def test_the_three_near_a_track_checks_keep_their_cell_sizes_and_reach(tmp_path):
    """Audit 4: the timing points (BPLAN), the details drawn and OpenStreetMap's layer each kept their own copy of
    the cells a track passes through; now one (osm.near_tracks), with each one's cell size, walk step and reach as
    before: 250 m cells two either side, 25 m cells two either side, 4 m cells as far as asked."""
    from rstools.network import osm, places
    graph = {"nodes": [[500000, 100000], [510000, 100000]], "edges": [[0, 1, [505000, 100000]]]}
    near = osm.near_tracks(graph, 30.0)
    assert near(500500, 100035.99) and not near(500500, 100036) and near(500500, 99968) and not near(500500, 99967.9)
    assert near(499968, 100000) and not near(499967.9, 100000)

    def loc(tip, e, n):
        return f"LOC\tA\t{tip}\t{tip.title()}\t01-01-1995 00:00:00\t\t{e}\t{n}\tT\t1\t\tN\t "
    geo = tmp_path / "Geography_test.txt"
    geo.write_text("\n".join([loc("IN1", 503000, 100749), loc("OUT1", 503000, 100750), loc("IN2", 503000, 99500),
                              loc("OUT2", 503000, 99499), loc("IN3", 499500, 100000), loc("OUT3", 499499, 100000)]),
                   encoding="latin-1")
    assert sorted(places.from_geography(str(geo), graph, {}, {})) == ["IN1", "IN2", "IN3"]

    net = model.build(_routes(), STATIONS)
    x, y = model.tracks_in(net, net.box, graph, [])[0][1]
    infra = {"points": [], "ends": [], "posts": [[505100, 100074, "IN1", 1.0], [505100, 100075, "OUT1", 1.0],
                                                 [505100, 99950, "IN2", 1.0], [505100, 99949, "OUT2", 1.0]]}
    none = {"signals": [], "crossings": [], "platforms": [], "tunnels": [], "bridges": []}
    model._DETAIL.clear()
    kept = model.detail_in(net, (x - 100, y - 100, x + 100, y + 100), model.POSTS_FROM, infra, none, graph)
    assert sorted(p[1] for p in kept.posts) == ["IN1", "IN2"]
    model._DETAIL.clear()


def test_tracks_reviewed_as_gone_are_hidden_and_those_out_of_use_drawn_faint(tmp_path):
    """review.json.zst: a track listed hidden is not drawn (nor kept by the zoomed-out lines), one listed faint is
    drawn and marked faint, whichever way round its ends are listed; a row that no longer matches a track is
    counted as lost."""
    from rstools.network import overview, review
    graph = _rails()
    branch = review.ends_of([505000, 110000], [505000, 103000])           # (listed the other way round)
    gone = review.ends_of([510000, 100000], [520000, 100000])
    data = {"hidden": [gone], "faint": [branch]}
    path = tmp_path / "review.json.zst"
    review.write(data, str(path))
    assert review.load(str(path))["hidden"] == [[float(v) for v in gone]]
    hidden, faint = review.marks(graph, data)
    assert hidden == {2} and faint == {3}
    assert review.lost(graph, data) == 0
    assert review.lost(graph, dict(data, faint=[[1.0, 2.0, 3.0, 4.0]])) == 1
    assert review.marks(graph, {"hidden": [], "faint": []}) == (set(), set())
    kept = [k for k in range(4) if k not in hidden]
    lines = overview.build(dict(graph, edges=[graph["edges"][k] for k in kept]), {kept.index(3)}, [])
    assert {faint for _flat, faint in lines} == {False, True}
    assert all(max(flat[0::2]) <= 510000 + overview.STEP for flat, _f in lines)    # (Beta to Gamma left out)


def test_the_zoomed_out_railway_draws_tracks_side_by_side_as_one_and_joins_short_gaps(tmp_path):
    """overview: two tracks 4 m apart are drawn as one line, a third 200 m away as its own; two ends facing each
    other 50 m apart are joined, ends side by side or pointing away are not; the file is read with its guards."""
    from rstools.network import overview
    graph = {"nodes": [[500000, 100000], [502000, 100000], [500000, 100004], [502000, 100004],
                       [500000, 100200], [502000, 100200], [502050, 100200], [504000, 100200],
                       [600000, 100000], [600500, 100000], [600000, 100030], [600500, 100030]],
             "edges": [[0, 1, []], [2, 3, []], [4, 5, []], [6, 7, []], [8, 9, []], [10, 11, []]]}
    gaps = overview.joins(graph)
    assert gaps == [[502000.0, 100200.0, 502050.0, 100200.0]]            # (5 and 6 face each other; 9 and 11 do not)
    lines = overview.build(graph, set(), gaps)
    norths = sorted({flat[1] for flat, _f in lines if flat[0] < 510000})
    assert norths == [100000, 100200] or norths == [100004, 100200]       # (the pair as one line)
    path = str(tmp_path / "overview.json.zst")
    overview.write({"lines": lines, "joins": gaps}, path)
    got = overview.load(path)
    assert got["joins"] == gaps and len(got["lines"]) == len(lines)
    (tmp_path / "bad.json.gz").write_bytes(b"not zstd")
    assert overview.load(str(tmp_path / "bad.json.gz")) == {"lines": [], "joins": []}


def test_the_shipped_review_and_zoomed_out_railway_match_the_tracks():
    """The shipped list: every track it names is still in tracks.json.zst and the view leaves the hidden ones out;
    the zoomed-out lines are made from the same tracks (so none is beyond the tracks drawn)."""
    from rstools.network import overview, review, tracks
    data, graph = review.load(), tracks.load()
    assert graph.get("edges") and data["hidden"], "the shipped tracks or review list are missing (both are tracked)"
    hidden, faint = review.marks(graph)
    assert len(hidden) >= len(data["hidden"]) and len(faint) >= len(data["faint"])  # (twins share their ends)
    assert review.lost(graph) == 0
    assert len(review.shown(graph)["edges"]) == len(graph["edges"]) - len(hidden)
    got = overview.load()
    assert got["lines"] and any(f for _flat, f in got["lines"]) and got["joins"]


def test_the_overlays_shipped_pieces_are_those_worked_out_now():
    """4.37.25: fitted.json.zst holds the line speeds, electrified lines and curves as working them out from the
    shipped files gives them (to a tenth of a metre), so the overlays show at once. Rebuild it with `python -m
    rstools.network.fitted` after tps, tracks, review or osm change, or bump fitted.VERSION when the way they are
    worked out changes."""
    from rstools.network import fitted, stations
    fitted._KEPT.clear()
    assert fitted._shipped() is not None, "rebuild it: python -m rstools.network.fitted"
    north = max(n for _name, _e, n in stations.load().values())
    for source in fitted.SOURCES:
        got, want = fitted.shipped(source, north), fitted.made(source, north)
        assert got is not None and len(got) == len(want), source
        assert all((a.speeds, a.grade, a.value, a.more) == (b.speeds, b.grade, b.value, b.more)
                   and max(abs(a.x0 - b.x0), abs(a.y0 - b.y0), abs(a.x1 - b.x1), abs(a.y1 - b.y1)) <= 0.0006
                   for a, b in zip(got, want)), source


def test_overlay_pieces_pack_for_any_grid_origin_and_out_of_date_ones_are_not_used(monkeypatch):
    """Pieces are kept in grid metres, so they unpack for a network of another origin; a file made from other
    inputs is never used (the pieces are worked out instead)."""
    from rstools.network import fitted, linespeed, overlays
    from rstools.network.linespeed import Piece
    found = [Piece(1.0, 2.0, 1.5, 2.25, 3, -12, 0, 0), Piece(1.5, 2.25, 1.75, 2.0, 4, 5, 1, 750)]
    cols = fitted.pack(found, 1000.0)
    again = fitted.unpack(cols, 1000.0)
    assert [(*(round(c, 6) for c in p[:4]), *p[4:]) for p in again] == [tuple(p) for p in found]
    moved = fitted.unpack(cols, 1100.0)                      # (100 m further north: every y one unit more)
    assert all(abs(m.y0 - p.y0 - 1.0) < 1e-9 and m.x0 == a.x0 for m, p, a in zip(moved, found, again))
    monkeypatch.setattr(fitted, "fingerprint", lambda: "something else")
    fitted._KEPT.clear()
    monkeypatch.setattr(overlays, "_LAYERS", {})
    monkeypatch.setattr(overlays, "made", lambda source, north: [found[0]])
    try:
        assert fitted.shipped("curves", 1000.0) is None
        assert overlays.layer("curves", 1000.0).pieces == [found[0]]
    finally:
        fitted._KEPT.clear()
    assert linespeed.UNIT == 100.0


def test_the_shipped_list_of_details_off_the_tracks_fits_the_shipped_data(monkeypatch):
    """4.37.23: detail_off.json.zst was made from the shipped tracks, review, infra and osm files (rebuild it with
    `python -m rstools.network.detailoff` after any of them), and with it the first zoom-in keeps exactly the details
    the full check against every track keeps, without that check. A list made from other files is never used."""
    from rstools.network import detailoff, model
    detailoff._KEPT.clear()
    off = detailoff.off_rails()
    assert off is not None, "rebuild it: python -m rstools.network.detailoff"
    made = detailoff.make()
    assert made["off"] == off and made["made_from"] == detailoff.fingerprint()

    def cells():
        net = model.Network()
        net.north, net.places = 1300000.0, {"_": (0.0, 0.0)}
        model._DETAIL.clear()
        model.detail_in(net, (0.0, 0.0, 0.0, 0.0), model.POINTS_FROM)
        return model._DETAIL[0][1]
    with_list = cells()
    monkeypatch.setitem(detailoff._KEPT, "off", None)                 # (as if the list did not fit)
    assert cells() == with_list
    detailoff._KEPT.clear()
    monkeypatch.setattr(detailoff, "fingerprint", lambda folder=detailoff.HERE: "other files")
    assert detailoff.off_rails() is None
    detailoff._KEPT.clear()
    model._DETAIL.clear()


def test_each_signal_is_one_dot_tps_first_then_openstreetmap_coloured_by_live():
    from types import SimpleNamespace
    tps = [((10.0, 10.0), "T273"), ((20.0, 10.0), "T275")]
    osm = [((10.1, 10.05), "273"), ((30.0, 10.0), "")]            # (the first is T273 again, 11 m off)
    live = [SimpleNamespace(x=20.05, y=10.0, off=True), SimpleNamespace(x=50.0, y=50.0, off=False),
            SimpleNamespace(x=30.1, y=10.0, off=False)]
    dots, taken = model.signal_dots(tps, osm, live)
    assert [(p, words) for p, words, _m in dots] == [((10.0, 10.0), "T273"), ((20.0, 10.0), "T275"),
                                                     ((30.0, 10.0), "")]
    assert [m is not None and m.off for _p, _w, m in dots] == [False, True, False] and dots[2][2] is live[2]
    assert taken == {0, 2}                                         # (the Live signal far from any is drawn alone)
    two = [SimpleNamespace(x=10.0, y=10.0, off=True), SimpleNamespace(x=10.01, y=10.0, off=False)]
    dots, taken = model.signal_dots(tps[:1], [], two)              # (one dot takes one Live signal, the nearest)
    assert dots[0][2] is two[0] and taken == {0}


def test_only_whole_mileposts_are_written_until_well_zoomed_in():
    assert model.post_written(12.0, model.POSTS_FROM) and model.post_written(11.9999, model.POSTS_FROM)
    assert not model.post_written(12.25, model.POSTS_FROM) and not model.post_written(12.5, 59.0)
    assert model.post_written(12.25, model.EVERY_POST_FROM)


def test_a_live_signal_takes_the_tps_signal_of_its_own_number_some_way_off():
    # (20 Dec 2026) a Live signal placed at its own signal from its berth could be 60-100 m from TPS's dot for it,
    # so it was drawn as a dot of its own beside a plain one
    from types import SimpleNamespace
    tps = [((10.0, 10.0), ""), ((10.5, 10.0), "")]                   # (words left out when zoomed out)
    plates = ["T273", "T275"]
    learned = [SimpleNamespace(x=10.2, y=10.0, off=True, plate="", berth="0275"),     # 30 m from T275's 50 m
               SimpleNamespace(x=10.05, y=10.0, off=False, plate="", berth="0999")]   # (no number of its own)
    dots, taken = model.signal_dots(tps, [], learned, plates)
    assert dots[1][2] is learned[0] and dots[0][2] is learned[1] and taken == {0, 1}
    far = [SimpleNamespace(x=12.0, y=10.0, off=True, plate="TW275", berth="275")]     # (150 m off: not taken)
    assert model.signal_dots(tps, [], far, plates)[1] == set()
    assert [model.signal_number(n) for n in ("T273", "TW0273", "0273", "A021", "1021B", "", "0000")] == \
        ["273", "273", "273", "21", "1021B", "", ""]


def test_a_place_the_map_does_not_know_says_where_it_is_drawn():
    """UXM-20: a place not on the map was drawn at another place, or past it, and nothing said so."""
    net = model.build(_routes(), STATIONS)
    assert model.guess_text(net, "DEP") == "Lovers Walk T&RSMD is not on the map: it is drawn just past Alpha."
    assert model.guess_text(net, "AAA") == model.guess_text(net, "JNC") == model.guess_text(net, "BBBSID") == ""
    h = 3600
    short = model.build([_route("5Z01XX", [("AAA", "Alpha", None, 8 * h), ("ZZNO", "Nowhere", 8 * h + 200, None)])],
                        STATIONS)
    assert short.places["ZZNO"] == short.places["AAA"]
    assert model.guess_text(short, "ZZNO") == "Nowhere is not on the map: it is drawn at Alpha."
    assert model.guesses_of(short, short.routes[0]) == ["Nowhere is not on the map: it is drawn at Alpha."]


def test_find_on_the_network():
    """UXM-17: stations were not offered, an unclear name went to one place without saying of others, a train not
    running now was only told of, and unit diagrams were not found."""
    from rstools.trackmap.find import find_on_network, network_suggestions
    from rstools.trackmap.follow import index_in
    h = 3600
    st = dict(STATIONS, VIC=("London Victoria", 530000.0, 100000.0), MAN=("Manchester Victoria", 400000.0, 400000.0))
    late = _route("1A01YY", [("AAA", "Alpha", None, 12 * h), ("VIC", "London Victoria", 13 * h, None)],
                  units=("BI104",))
    lost = _route("9Z99XX", [("ZZA", "Zed", None, 9 * h), ("ZZB", "Zee", 10 * h, None)], units=("SU104",))
    north = _route("9M01XX", [("MAN", "Manchester Victoria", None, 21 * h), ("VIC", "London Victoria", 22 * h, None)])
    net = model.build(_routes() + [north, late, lost], st)
    words = network_suggestions(net)
    assert {"Alpha", "Manchester Victoria", "Diagram BI104"} <= set(words) and words[-1] == lost.label()
    assert words.index("Manchester Victoria") < words.index("Diagram BI104") < words.index(late.label())

    got = find_on_network(net, "1a01", 8 * h + 60)
    assert (got.kind, got.index, got.when, got.text) == ("train", 0, None, "1A01 is running now.")
    got = find_on_network(net, "1A01", 10 * h)                       # neither runs now: the next to run
    assert (got.index, got.when) == (3, 12 * h) and got.text.endswith("The map has moved to 12:00.")
    assert find_on_network(net, "1A01", 20 * h).index == 3           # none left: the last
    assert find_on_network(net, net.routes[0].label(), 12 * h + 60).index == 0       # the very train picked
    got = find_on_network(net, "1A01", 10 * h, live=True)
    assert got.when is None and got.text == "1A01 runs from 12:00 to 13:00, so it is not on the map now."
    assert "tick its operator" in find_on_network(net, "1A01", 8 * h + 60, hidden={0}).text
    assert find_on_network(net, "9Z99", 8 * h).text == "9Z99 cannot be drawn: none of its locations are on the map."
    assert find_on_network(net, "1Z99", 8 * h).text == "No train 1Z99 runs on this day."

    got = find_on_network(net, "victoria", 8 * h)
    assert got.place == "VIC" and got.text == "London Victoria. 1 other location matches: Manchester Victoria."
    assert find_on_network(net, "manchester victoria", 8 * h).text == "Manchester Victoria."
    assert find_on_network(net, "Lovers Walk", 8 * h).text.startswith("Lovers Walk T&RSMD is not on the map")

    assert find_on_network(net, "bi 104", 8 * h).unit == find_on_network(net, "Diagram BI104", 8 * h).unit == "BI104"
    assert find_on_network(net, "1", 8 * h).unit == "BI1"
    assert find_on_network(net, "104", 8 * h).text == ("2 diagrams are numbered 104: BI104 and SU104. Type one in "
                                                       "full.")
    assert find_on_network(net, "nowhere", 8 * h).text == ("No train, location or diagram called nowhere is on the "
                                                           "network.")
    assert index_in(net.routes, late) == 3 and index_in(net.routes, _routes()[1]) == 1
    assert index_in(net.routes, _route("5X00XX", [("AAA", "Alpha", None, 1)])) == -1


def test_a_place_the_shipped_list_knows_is_not_guessed(monkeypatch):
    """TMP-15: a depot past the end of a train's line was drawn 800 m beyond it, though Network Rail's list of timing
    points says where it is. A place the list has where no train could be in its time is still guessed."""
    from rstools.network import places as listed
    from rstools.network import stations, tracks
    h = 3600
    monkeypatch.setattr(stations, "load", lambda *a: STATIONS)
    monkeypatch.setattr(tracks, "load", lambda *a: {})
    monkeypatch.setattr(listed, "load", lambda *a: {
        "DEP": listed.Place("Lovers Walk T&RSMD", 499000.0, 100500.0, ""),
        "FAR": listed.Place("Far Depot", 300000.0, 700000.0, "")})
    far = _route("5Z01XX", [("CCC", "Gamma", None, 10 * h), ("BBB", "Beta", 10 * h + 600, 10 * h + 660),
                            ("AAA", "Alpha", 11 * h, 11 * h), ("FAR", "Far Depot", 11 * h + 120, None)])
    net = model.build(_routes() + [far])
    a = net.places["AAA"]
    assert net.places["DEP"] == (pytest.approx(a[0] - 10), pytest.approx(a[1] - 5))
    assert model.guess_text(net, "DEP") == ""
    assert model.guess_text(net, "FAR") == "Far Depot is not on the map: it is drawn just past Alpha."


def test_sidings_the_shipped_list_lacks_are_where_the_track_model_has_them(monkeypatch):
    """(5.0.39) Stewarts Lane Berthing Sidings were drawn at a guessed place, over 500 m off, though the TPS model has
    their two tracks. The list still comes first, and TPS is not read when no point needs it."""
    from rstools.network import places as listed
    from rstools.network import stations, tps, tracks
    monkeypatch.setattr(stations, "load", lambda *a: STATIONS)
    monkeypatch.setattr(tracks, "load", lambda *a: {})
    monkeypatch.setattr(listed, "load", lambda *a: {})
    monkeypatch.setattr(tps, "grid_places", lambda *a: {"DEP": (499000.0, 100500.0)})
    net = model.build(_routes())
    a = net.places["AAA"]
    assert net.places["DEP"] == (pytest.approx(a[0] - 10), pytest.approx(a[1] - 5)) and not net.guessed
    monkeypatch.setattr(listed, "load", lambda *a: {"DEP": listed.Place("Lovers Walk", 499100.0, 100500.0, "")})
    monkeypatch.setattr(tps, "grid_places", lambda *a: pytest.fail("not needed"))
    assert model.build(_routes()).places["DEP"][0] == pytest.approx(a[0] - 9)


def test_the_shipped_track_model_has_stewarts_lanes_berthing_sidings():
    from rstools.network import tps
    east, north = tps.grid_places()["STWTBS"]
    assert abs(east - 529150) < 100 and abs(north - 176600) < 100


def test_the_booked_tracks_step_tells_how_far_it_is(monkeypatch):
    """UXM-25: the loading bar stood still for up to 10 s while a large plan's trains were put on their tracks."""
    from rstools import progress
    from rstools.livefeed import position

    class Placer:
        def _load(self):
            return True

        def track(self, *_key):
            return None

        def leg(self, *_key):
            return None
    monkeypatch.setattr(position, "placer_for", lambda _net: Placer())
    net = model.build(_routes() * 20, STATIONS)
    rail = model.railway_paths.Railway({"nodes": [], "edges": []}, lambda e, n: (e, n))
    told = []
    with progress.listen(told.append):
        assert len(model._booked_timelines(net.routes, net, rail)) == 40
    assert len(told) > 10 and told == sorted(told) and told[-1] < 1.0
