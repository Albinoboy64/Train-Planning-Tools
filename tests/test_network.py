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
