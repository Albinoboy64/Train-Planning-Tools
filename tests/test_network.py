"""The network view's rules (rstools.network): station places from a NaPTAN file, every timing point placed (a
station, a point named after one, one between its neighbours, a depot past the end of the line), the lines between
them, where each train is at a moment, the card, Find and the station list's guards. Synthetic data only."""
import gzip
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
    out = tmp_path / "stations.json.gz"
    stations.write(found, str(out))
    assert stations.load(str(out)) == found
    with gzip.open(out, "rt", encoding="utf-8") as fh:
        assert "Open Government Licence" in json.load(fh)["source"]
    bad = tmp_path / "bad.json.gz"
    bad.write_bytes(b"not gzip")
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
    with gzip.open(big, "wt", encoding="utf-8") as fh:
        fh.write('{"stations": {"AAA": ["Alpha", 1, 2]}, "pad": "' + " " * 2000 + '"}')
    nan = tmp_path / "nan.json.gz"
    with gzip.open(nan, "wt", encoding="utf-8") as fh:
        fh.write('{"stations": {"AAA": ["Alpha", NaN, 2], "BBB": ["Beta", 3, 4]}}')
    limits.use({"STATIONS_MAX_BYTES": 1000})
    try:
        assert stations.load(str(big)) == {}
    finally:
        limits.reload()
    assert stations.load(str(nan)) == {"BBB": ("Beta", 3.0, 4.0)}

