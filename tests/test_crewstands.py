"""Relief points and walking (rstools/crewstands.py) on the robustness checks' made-up plan (tests/test_robust.py):
1A01's unit stands at London Victoria from 08:00 to 08:05 (platform 15) and turns round as 1B01, and 1A03's from
08:06 to 09:30. Victoria is a relief point and, in the made-up compendium, a depot crews sign on at."""
import os
import sys

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rstools import crewstands as CS
from rstools.crew import compendium
import test_robust as R


@pytest.fixture
def plan(tmp_path, monkeypatch):
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    R.write_plan(str(tmp_path))
    compendium.save({
        "relief_points": [{"Place": "Victoria", "TIPLOC": "VICTRIC", "Source": "Crew prints"}],
        "walking": [{"From": "Victoria Platforms", "To": "Victoria Taxi Point", "Minutes": "6"}],
        "sign_on": [{"Depot": "Victoria", "Location": "Platforms 8 to 19", "Drivers on": "16"},
                    {"Depot": "Victoria", "Location": "Taxi Point", "Drivers on": "16"}]},
        str(tmp_path / "data" / "crew_rules"))
    return tmp_path


def test_units_standing_at_a_relief_point_with_their_walks(plan):
    done = CS.run([str(plan / "plan.xml")], str(plan), where=str(plan / "data" / "crew_rules"))
    assert os.path.basename(done.path) == "Relief points and walking – plan.xlsx"
    assert done.summary == "2 stands long enough for a crew change at 1 relief point."
    wb = openpyxl.load_workbook(done.path)
    assert wb.sheetnames == ["By Station and Hour", "Stands", "Notes"]
    rows = [[c.value for c in r] for r in wb["Stands"].iter_rows(min_row=4) if r[0].value]
    head = [c.value for c in next(r for r in wb["Stands"].iter_rows() if r[0].value == "Part")]
    first = dict(zip(head, rows[0]))
    assert (first["Station"], first["Arrives"], first["Leaves"], first["Stand (min)"], first["How it stands"]) == (
        "London Victoria", "1A01", "1B01", 5, "Turns round")
    assert (first["Walk between platforms (min)"], first["Walk from"]) == (0, "Same platform")
    assert (first["Walk to sign-on (min)"], first["Sign-on point"], first["Walk to sign-on from"]) == (
        None, "Victoria", "In the sign-on allowance")           # CRW-3: the depot, not its 'Taxi Point' row
    notes = [r[0].value for r in wb["Notes"].iter_rows() if r[0].value]
    assert "1 walking time and 1 signing-on point from the compendiums read." in notes


def test_a_shorter_least_stand_and_no_relief_points(plan):
    found = CS.stands(__import__("rstools.crowding", fromlist=["read_plan"]).read_plan(
        [str(plan / "plan.xml")], (0, 1, 2, 3, 4))[0], {"VICTRIC"}, least=6 * 60)
    assert [(s.arrives, s.leaves) for s in found] == [("1A03", "1B03")]
    compendium.save({"relief_points": []}, str(plan / "data" / "crew_rules"))
    with pytest.raises(CS.CrewStandsError, match="Read crew prints"):
        CS.run([str(plan / "plan.xml")], str(plan), where=str(plan / "data" / "crew_rules"))


def test_walks_are_estimated_from_the_map_and_marked():
    stations = {"XTN": ("Xtown", 0.0, 0.0), "YTN": ("Ytown", 800.0, 0.0)}
    platforms = [[[0.0, 0.0, 10.0, 0.0], "1"], [[100.0, 0.0, 110.0, 0.0], "2;3"], [[5000.0, 0.0, 5010.0, 0.0], "4"]]
    w = CS.Walks([{"From": "Xtown P1", "To": "Xtown P3", "Minutes": "4"}],
                 [{"Depot": "Ytown", "Location": "All Platforms"}], stations, platforms)
    assert w.between("XTN", "1", "2") == (2.0, CS.FROM_MAP)          # 100 m apart, 60 m to cross, 80 m a minute
    assert w.between("XTN", "3", "1") == (4.0, CS.FROM_LIST)
    assert w.between("XTN", "1", "4") == (None, CS.UNKNOWN)           # platform 4 is too far away to be Xtown's
    assert w.between("XTN", "2", "2") == (0.0, CS.SAME_PLACE)
    assert w.to_sign_on("XTN", "1") == (10.0, "Ytown", CS.FROM_MAP)
    assert w.to_sign_on("YTN", "1") == (None, "Ytown", CS.IN_ALLOWANCE)


def test_crw3_the_signing_on_point_is_the_depot_not_its_start_and_end_locations():
    """CRW-3: the sign-on list as a compendium gives it. Depot is where crews sign on; Location is where a turn
    starts or ends its work there ('All Platforms', 'Taxi Point', a siding). The Location was taken as the point's
    name, so every walk went to a 'Taxi Point' or to whichever Location happened to start with a station's name."""
    stations = {"TOWNVL": ("Townville", 0.0, 0.0), "OTHRTN": ("Otherton", 1600.0, 0.0),
                "BIGCTY": ("London Bigcity", 40000.0, 0.0), "WESTBIG": ("West Bigcity", 39000.0, 0.0),
                "FARJN": ("Farville Junction", 90000.0, 0.0), "AIRPRT": ("Skyport Airport", 60000.0, 0.0),
                "HALT": ("Midway Halt", 800.0, 0.0), "NEARBY": ("Nearby", 41000.0, 0.0)}
    sign_on = [{"Depot": "Townville", "Location": "All Platforms/Taxi Point", "Drivers on": "12"},
               {"Depot": "Townville", "Location": "Taxi Point", "Drivers on": "12"},
               {"Depot": "Townville", "Location": "Up Siding", "Drivers on": "21"},
               {"Depot": "Bigcity", "Location": "Platforms 8 to 19", "Drivers on": "16"},
               {"Depot": "Farville", "Location": "Farville Jn All Platforms", "Drivers on": "20"},
               {"Depot": "Bigcity Skyport", "Location": "Bigcity Platforms 8 to 19", "Drivers on": "16"},
               {"Depot": "Bigcity Skyport", "Location": "Skyport All Platforms", "OBS on": "15"}]
    walking = [{"From": "Townville Platforms", "To": "Townville Taxi Point", "Minutes": "6"},
               {"From": "Midway Halt Platforms", "To": "Midway Halt Taxi Point", "Minutes": "3"},
               {"From": "Nearby Platforms", "To": "Bigcity Platforms", "Minutes": "14"},
               {"From": "West Bigcity Platforms", "To": "West Bigcity Taxi Point", "Minutes": "2"}]
    w = CS.Walks(walking, sign_on, stations)
    assert w.sign_on == ["Bigcity", "Bigcity Skyport", "Farville", "Townville"]        # the depots, once each
    assert w.to_sign_on("TOWNVL", "1") == (None, "Townville", CS.IN_ALLOWANCE)
    assert w.to_sign_on("BIGCTY", "9") == (None, "Bigcity", CS.IN_ALLOWANCE)           # a terminus less its 'London'
    assert w.to_sign_on("FARJN", "1") == (None, "Farville", CS.IN_ALLOWANCE)           # the one station so named
    assert w.to_sign_on("AIRPRT", "1") == (None, "Bigcity Skyport", CS.IN_ALLOWANCE)   # its platforms are listed
    assert w.to_sign_on("NEARBY", "1") == (14.0, "Bigcity", CS.FROM_LIST)              # a walk to a depot's station
    # no depot here: the nearest by the map (a walk to the station's own taxi point is no walk to a signing-on point)
    assert w.to_sign_on("HALT", "1") == (10.0, "Townville", CS.FROM_MAP)
    assert w.to_sign_on("OTHRTN", "1") == (None, "", CS.NO_WALK)                       # 20 minutes: not walked
    assert w.to_sign_on("WESTBIG", "1") == (12.5, "Bigcity", CS.FROM_MAP)              # not Bigcity's own station
    assert CS.Walks(walking, [{"Location": "Taxi Point"}], stations).to_sign_on("HALT", "1") == (None, "", CS.UNKNOWN)


def test_walking_rows_match_the_station_and_only_its_platforms():
    """Left by CRW-3: a row for 'Victoria' never matched London Victoria. The station's name is found as a sign-on
    list's is, the longest that fits, and a walk between platforms is never taken from a row for the room."""
    stations = {"BIGCTY": ("London Bigcity", 0.0, 0.0), "SKY": ("Skyport Airport", 40000.0, 0.0),
                "TOWNVL": ("Townville", 90000.0, 0.0), "TWNDWN": ("Townville Downs", 95000.0, 0.0),
                "KINGS": ("Kings Halt", 120000.0, 0.0), "FARJN": ("Farville Junction", 200000.0, 0.0),
                "FARTN": ("Farville Town", 201000.0, 0.0)}

    def walk(a, b, minutes):
        return {"From": a, "To": b, "Minutes": minutes}
    w = CS.Walks([walk("Bigcity Platforms", "Bigcity Room", "9"),
                  walk("Bigcity Platforms 1 to 3", "Bigcity P8-10", "7"),
                  walk("Bigcity Platforms", "Bigcity Platforms", "10"),
                  walk("Skyport Platforms", "Skyport Platforms", "6"),
                  walk("Townville Downs Platforms", "Townville Downs Platforms", "3"),
                  walk("Townville", "Townville", "4"), walk("King's Halt P1", "King’s Halt P2", "2"),
                  walk("Farville Platforms", "Farville Platforms", "5"),
                  walk("Townville Platforms", "Bigcity Taxi Point", "25"),
                  walk("Townville Room", "Bigcity Room", "20")],
                 [{"Depot": "Bigcity", "Location": "All Platforms"}], stations)
    assert w.between("BIGCTY", "2", "9") == w.between("BIGCTY", "9", "2") == (7.0, CS.FROM_LIST)
    assert w.between("BIGCTY", "2", "3") == (10.0, CS.FROM_LIST)            # not the 9 minutes to the room
    assert w.between("SKY", "1", "2") == (6.0, CS.FROM_LIST)
    assert w.between("TOWNVL", "1", "2") == (4.0, CS.FROM_LIST)             # not Townville Downs' 3
    assert w.between("KINGS", "1", "2") == (2.0, CS.FROM_LIST)
    assert w.between("FARJN", "1", "2") == (None, CS.UNKNOWN)               # 'Farville': either station
    assert w.to_sign_on("TOWNVL", "1") == (25.0, "Bigcity", CS.FROM_LIST)   # a walk from the room is no platform's


def test_audit5_two_platforms_not_known_are_not_the_same_platform():
    """TIM-11: a stand with no platform in the plan was given a walk of nothing."""
    w = CS.Walks([], [], {}, [])
    assert w.between("XTN", "", "") == (None, CS.UNKNOWN)
    assert w.between("XTN", "DM", "DM") == (0.0, CS.SAME_PLACE)


def test_a_short_name_several_stations_start_with_is_settled_by_the_crew_prints():
    """'Sutton' in a walking list matched no station: Sutton (London), Sutton Common and others all start with it."""
    stations = {"DALEC": ("Dale City", 0.0, 0.0), "DALEA": ("Dale Abbey", 9000.0, 0.0),
                "MOORL": ("Moor (London)", 20000.0, 0.0), "MOORP": ("Moor Parkway", 90000.0, 0.0),
                "FENA": ("Fen North", 40000.0, 0.0), "FENB": ("Fen South", 50000.0, 0.0)}
    walking = [{"From": f"{n} Platforms", "To": f"{n} Platforms", "Minutes": m}
               for n, m in (("Dale", "3"), ("Moor", "4"), ("Fen", "5"))]
    points = [{"Place": "DaleC", "TIPLOC": ""}, {"Place": "Moor", "TIPLOC": "MOORL"},
              {"Place": "FenNorth", "TIPLOC": "FENA"}, {"Place": "FenSouth", "TIPLOC": "FENB"}]
    w = CS.Walks(walking, [], stations, (), points)
    assert w.between("DALEC", "1", "2") == (3.0, CS.FROM_LIST) and w.between("MOORL", "1", "2") == (4.0, CS.FROM_LIST)
    assert w.between("DALEA", "1", "2") == w.between("FENA", "1", "2") == (None, CS.UNKNOWN)
    assert w.settled == {"dale": "dale city", "moor": "moor london"}
    assert w.unsettled == {"fen": ["fen north", "fen south"]}                          # both: not guessed
    assert CS.Walks(walking, [], stations).between("DALEC", "1", "2") == (None, CS.UNKNOWN)


def _travel(steps, walking=()):
    """Travel from one turn's lines: (activity, place, arrives, leaves, headcode)."""
    from rstools.crew import turnsplits
    from rstools.crew.prints import Step, Time, Version

    def at(t):
        return None if t is None else Time(int(t[:2]) * 3600 + int(t[3:]) * 60, False, False)
    v = Version("LTP", "TVD", "", "1", "DVR", "SX",
                steps=[Step(act=a, place=p, arr=at(x), dep=at(d), train=t) for a, p, x, d, t in steps])
    row = {"Print": "SNGX DVR", "Plan": "LTP", "Depot": "TVD", "Turn": "1", "Days": "SX",
           "Work": turnsplits.work_of(v)}
    points = [{"Place": "Dale", "TIPLOC": "DALE"}, {"Place": "Moor", "TIPLOC": "MOOR"}]
    stations = {"DALE": ("Dale", 0.0, 0.0), "MOOR": ("Moor", 90000.0, 0.0)}
    return CS.Travel([row], points, CS.Walks(walking, [], stations, (), points))


def _stand(arrives, arr, leaves, dep):
    def secs(t):
        return int(t[:2]) * 3600 + int(t[3:]) * 60
    return CS.Stand("Main", "DALE", "Turns round", arrives, leaves, secs(arr), secs(dep), "1", "1", ("1",),
                    set(range(5)))


def test_how_the_crew_travels_is_read_from_its_turn():
    """With no depot and no walk at a place, the report gave hours of walking to the nearest depot on the map."""
    got = _travel([("", "Moor", None, "08:00", "1A01"), ("", "Dale", "09:00", None, ""),
                   ("PASS", "Dale", None, "09:20", "2B02"), ("", "Moor", "09:50", None, ""),
                   ("TAXI", "Moor", None, "10:00", ""), ("", "Dale", "10:25", None, ""),
                   ("", "Dale", None, "10:40", "1C03"), ("", "Moor", "11:40", None, "")],
                  [{"From": "Dale Platforms", "To": "Dale Taxi Point", "Minutes": "4"}])
    # leaving 1A01: from setting off to arriving; the turn is named
    mins, text = got.at(_stand("1A01", "09:00", "1Z99", "09:10"))
    assert mins == 65.0 and text == ("Off 1A01: PASS on 2B02, Dale 09:20 to Moor 09:50, then Taxi, Moor 10:00 to "
                                     "Dale 10:25: TVD 1 SX (DVR)")
    # joining 1C03: it comes by taxi, with the listed walk from the taxi point
    mins, text = got.at(_stand("1Z98", "10:30", "1C03", "10:40"))
    assert text == ("To 1C03: PASS on 2B02, Dale 09:20 to Moor 09:50, then Taxi, Moor 10:00 to Dale 10:25, then walk "
                    "from the taxi point (4 min): TVD 1 SX (DVR)")
    assert got.at(_stand("1Z98", "10:30", "1Z99", "10:40")) == (None, "No turn read changes trains here at this time")
    assert got.at(_stand("1A01", "12:00", "1Z99", "12:10"))[0] is None                 # another time of day


def test_where_the_turn_does_not_say_how_the_crew_travels_there_is_no_time():
    got = _travel([("", "Moor", None, "08:00", "1A01"), ("", "Dale", "09:00", None, ""),
                   ("", "Moor", None, "10:40", "1C03"), ("", "Dale", "11:40", None, "")])
    assert got.at(_stand("1A01", "09:00", "1Z99", "09:10")) == (
        None, "The turn does not say how the crew gets between here and Moor")
    assert got.at(_stand("1C03", "11:40", "1Z99", "11:50")) == (None, "The turn signs on or off here")
    walks = CS.Walks([], [], {})
    assert "read the crew prints again" in CS.Travel([], [], walks).at(_stand("1A01", "09:00", "1Z99", "09:10"))[1]


def test_a_short_name_is_the_only_station_of_it_the_timetable_calls_at():
    """'Gillingham' and 'Rainham' in a walking list each start two stations' names, which no crew print settles."""
    stations = {"FENA": ("Fen (North)", 0.0, 0.0), "FENB": ("Fen (South)", 90000.0, 0.0)}
    walking = [{"From": "Fen Platforms", "To": "Fen Platforms", "Minutes": "7"}]
    w = CS.Walks(walking, [], stations, (), (), {"FENB", "MOOR"})
    assert w.between("FENB", "1", "2") == (7.0, CS.FROM_LIST) and w.between("FENA", "1", "2") == (None, CS.UNKNOWN)
    assert w.only_one == {"fen": "fen south"} and not w.settled and not w.unsettled
    both = CS.Walks(walking, [], stations, (), (), {"FENA", "FENB"})
    assert both.between("FENB", "1", "2") == (None, CS.UNKNOWN) and both.unsettled
    said = CS.Walks(walking, [], stations, (), [{"Place": "Fen", "TIPLOC": "FENA"}], {"FENB"})
    assert said.between("FENA", "1", "2") == (7.0, CS.FROM_LIST) and said.settled               # the prints come first


def test_a_walk_the_compendium_does_not_list_takes_what_it_allows():
    stations = {"DALE": ("Dale", 0.0, 0.0), "MOOR": ("Moor", 90000.0, 0.0)}
    walking = [{"From": "Dale Room", "To": "Dale Taxi Point", "Minutes": "4", "Operator": "One"},
               {"From": "Moor Room", "To": "Moor Taxi Point", "Minutes": "4", "Operator": "Two"},
               {"From": compendium.NOT_LISTED, "To": "", "Minutes": "5", "Operator": "One"}]
    w = CS.Walks(walking, [], stations)
    assert w.between("DALE", "1", "2") == (5.0, CS.FROM_LIST)
    assert w.between("MOOR", "1", "2") == (None, CS.UNKNOWN)                # another operator's compendium
    assert w.between("DALE", "", "2") == (None, CS.UNKNOWN)                 # a platform not given
    assert len(w.rows) == 2


def test_a_staff_car_is_written_in_words():
    got = _travel([("", "Moor", None, "08:00", "1A01"), ("", "Dale", "09:00", None, ""),
                   ("S/CAR", "Dale", None, "09:10", ""), ("", "Moor", "09:13", None, ""),
                   ("", "Moor", None, "09:40", "1C03"), ("", "Dale", "10:40", None, "")])
    mins, text = got.at(_stand("1A01", "09:00", "1Z99", "09:10"))
    assert mins == 3.0 and text == "Off 1A01: Staff car, Dale 09:10 to Moor 09:13: TVD 1 SX (DVR)"
