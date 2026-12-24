"""Other operators' trains on the track map view: read from their own CIF, VPT or XML, made into the map's routes,
and drawn while they run over the page and while they stand at a stop, in a colour each (synthetic files only)."""
import os
import sys
from types import SimpleNamespace as NS

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import others_fixture as F


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(sys, "frozen", False, raising=False)
    return tmp_path


def _cif(path):
    """SW's 1X50 Hove 22:50 - Brighton 23:00 (platform 7) and 1X51 back at 06:00, on weekdays."""
    return F.make_cif(path, [
        F.schedule("Z10001", "1X50", "1111100", "SW", [("HOVE", "", "2250", ""), ("BRGHTN", "2300", "", "7")]),
        F.schedule("Z10002", "1X51", "1111100", "SW", [("BRGHTN", "", "0600", "7"), ("HOVE", "0610", "", "")])])


def test_other_operators_files_become_track_map_routes_marked_with_their_operator(home):
    from rstools.trackmap.otherops import operators_in, routes_on
    routes = routes_on([_cif(str(home / "sw.cif"))], 0)
    assert [r.headcode for r in routes] == ["1X51", "1X50"]                   # in time order
    late = routes[1]
    assert late.operator == "SW" and not late.units and late.days == {0, 1, 2, 3, 4}
    assert [(p.loc, p.arr, p.dep, p.plat) for p in late.points] == [
        ("HOVE", None, 22 * 3600 + 50 * 60, ""), ("BRGHTN", 23 * 3600, None, "7")]
    assert late.where(22 * 3600 + 55 * 60).state == "moving"
    assert operators_in(routes) == ["SW"]
    assert routes_on([_cif(str(home / "sw2.cif"))], 6) == []                   # none run on Sundays


def test_a_vpt_gives_each_point_the_line_it_leaves_on(home):
    from test_timetable import vpt_1h05, write_vpt
    from rstools.stationbook import read_plan
    from rstools.trackmap.route import from_plan_train
    path = str(home / "o.vpt")
    write_vpt(path, [vpt_1h05()])
    plan = read_plan(path)
    t = plan.trains["1H05BS"][0]
    r = from_plan_train(t, plan.locations, "AA")
    assert [p.loc for p in r.points] == [c.loc for c in t.calls]
    for i, code in t.lines.items():                  # the leg into call i: the line call i - 1 leaves on
        assert r.points[i - 1].line == code
    assert any(p.line for p in r.points) and r.operator == "AA"
    assert r.points[0].arr is None and r.points[-1].dep is None


def test_times_out_of_order_never_run_a_train_backwards():
    from rstools.stationbook import Call, Train
    from rstools.trackmap.route import from_plan_train
    t = Train("2B01", {0}, "L", [Call("A", None, None, 1000, None, "", True, True),
                                 Call("B", 900, None, 950, None, "", True, True),
                                 Call("C", None, None, None, None, "", False, False),       # no time: left out
                                 Call("D", 2000, None, None, None, "", True, True)])
    r = from_plan_train(t, {"A": "Aston"})
    assert [p.loc for p in r.points] == ["A", "B", "D"] and r.points[0].name == "Aston"
    assert r.points[1].arr == 1000 and r.points[1].dep == 1000


def test_other_operators_trains_are_drawn_moving_and_at_their_stops_in_their_colour():
    from rstools.trackmap.follow import runs
    from rstools.trackmap.operators import OTHER_GREY
    state = {"1X50": True, "1X51": False}

    def locate(r, _linger):
        return NS(moving=state[r.headcode], to="Brighton", frm="Hove", body=[(0, 0), (1, 1)], front=(1, 1))
    theirs = [NS(train=hc + "ZZ", headcode=hc, operator="SW", fleets=[], units=[]) for hc in ("1X50", "1X51")]
    on_page = lambda _t: True                          # (a GTR train of the same ID stands there)
    got = runs(None, None, False, False, False, True, locate, on_page, "#000", "#F00", others=theirs,
               op_colours={"SW": "#123456"})
    assert [(s, lines, c) for _r, s, lines, c, _route in got] == [
        ("other", ["SW 1X50", "to Brighton"], "#123456"), ("other", ["SW 1X51", "at Hove"], "#123456")]
    plain = runs(None, None, False, False, True, False, locate, on_page, "#000", "#F00", others=theirs,
                 op_colours={"SW": "#123456"})
    assert {c for _r, _s, _l, c, _route in plain} == {OTHER_GREY}                       # operator colours not shown


def test_each_other_operator_has_its_own_colour_every_time():
    from rstools.trackmap.operators import COLOURS, NATIONAL, OTHER_COLOURS, other_colour, other_colours
    assert other_colour("SE") == other_colour("se") == NATIONAL["SE"][1]           # (a known operator's own)
    assert other_colour("MYFILE") == other_colour("myfile") and other_colour("MYFILE") in OTHER_COLOURS
    assert not set(OTHER_COLOURS) & set(COLOURS.values())
    codes = [f"O{i}" for i in range(len(OTHER_COLOURS))]
    got = other_colours(codes)
    assert len(set(got.values())) == len(codes)                                # no two share one while there are
    assert other_colours(["SE"]) == {"SE": other_colour("SE")}


def test_a_vpt_of_the_same_timetable_gives_the_xmls_trains_their_running_lines():
    """The Attune XML gives no running lines: with a VPT of the same timetable each XML train takes the VPT train's
    timing points (its passing points, platforms and line codes), matched by headcode, first point and start (within
    VPT_MATCH); a platform the XML gives is kept; trains the VPT has not got are as they were."""
    from rstools.trackmap.route import Point, Route, VPT_MATCH, with_running_lines
    xml = [Route("1A23XX", "k1", "x", {0}, [Point("BRGHTN", "Brighton", None, 3600, "7"),
                                             Point("VICTRIC", "London Victoria (C)", 7200, None, "")],
                 units=["U1"], fleets=["377"]),
           Route("2B45XX", "k2", "x", {0}, [Point("HOVE", "Hove", None, 3600, ""), Point("BRGHTN", "Brighton", 3900,
                                                                                         None, "")])]
    vpt = [Route("1A23", "", "v", {0}, [Point("BRGHTN", "Brighton", None, 3660, "6", line="UFL"),
                                         Point("PRST", "Preston Park", None, 3900, "", stops=False, line="UFL"),
                                         Point("VICTRIC", "London Victoria (C)", 7140, None, "15", line="")],
                 operator="AA"),
           Route("2B45", "", "v", {0}, [Point("HOVE", "Hove", None, 3600 + VPT_MATCH + 60, "1"),
                                         Point("BRGHTN", "Brighton", 3960 + VPT_MATCH, None, "2")], operator="AA")]
    got, n = with_running_lines(xml, vpt)
    assert n == 1 and got[1] is xml[1]                                   # (2B45 starts too far apart)
    first = got[0]
    assert [p.loc for p in first.points] == ["BRGHTN", "PRST", "VICTRIC"]
    assert [p.plat for p in first.points] == ["7", "", "15"] and [p.line for p in first.points][:2] == ["UFL", "UFL"]
    assert first.train == "1A23XX" and first.units == ["U1"] and first.operator == "" and not first.points[1].stops


def test_the_vpt_beside_an_xml_is_found():
    """Its own name first, else the only VPT in the folder, else the newest; none when there is none."""
    import tempfile
    from rstools.trackmap.otherops import vpt_beside
    with tempfile.TemporaryDirectory() as d:
        xml = os.path.join(d, "May 27.xml")
        assert vpt_beside(xml) == ""
        open(os.path.join(d, "vpt 1.vpt"), "w").close()
        assert vpt_beside(xml) == os.path.join(d, "vpt 1.vpt")
        open(os.path.join(d, "older.vpt"), "w").close()
        os.utime(os.path.join(d, "older.vpt"), (1_000_000, 1_000_000))
        assert vpt_beside(xml) == os.path.join(d, "vpt 1.vpt")
        open(os.path.join(d, "May 27.vpt"), "w").close()
        assert vpt_beside(xml) == os.path.join(d, "May 27.vpt")


def test_a_vpt_that_cannot_be_read_is_said_so(home):
    from rstools.trackmap.otherops import with_vpt_lines
    assert with_vpt_lines([], "", 0) == (None, "")
    got, why = with_vpt_lines([], str(home / "missing.vpt"), 0)
    assert got is None and "could not be found" in why


def test_one_file_that_cannot_be_read_leaves_the_others_drawn_and_is_named_once(home):
    """M1: a bad file in the list hid every other operator's trains, and its message named it twice."""
    from rstools.trackmap.otherops import routes_each
    bad = home / "May PIF.txt"
    bad.write_text("not a timetable\n", encoding="utf-8")
    routes, problems = routes_each([str(bad), _cif(str(home / "sw.cif")), str(home / "gone.cif")], 0)
    assert [r.headcode for r in routes] == ["1X51", "1X50"]
    assert len(problems) == 2 and problems[0].count("May PIF.txt") == 1 and "gone.cif" in problems[1]


def test_other_operators_come_from_network_rails_timetable_for_the_same_weekday(tmp_path):
    """The option for Plan mode with no other operators' files: the timetable Live keeps, other operators only, near
    the planner's own trains, and only for a map day of the kept day's weekday."""
    import datetime as dt
    import time

    from rstools.livefeed.schedule import Call, Plan, save_day
    from rstools.trackmap.otherops import NATIONAL_PLAN, national_plans, national_routes
    tuesday = dt.date(2026, 12, 8)
    now = time.mktime((2026, 12, 8, 12, 0, 0, 0, 0, -1))
    folder = str(tmp_path)
    assert national_plans(1, folder, now)[0] is None and "Live trains" in national_plans(1, folder, now)[1]
    freight = Plan("Y1", "6M23", "DB", calls=[Call("HOVE", None, 36000, None, "", "SL"),
                                              Call("PRSTP", None, None, 36300, "", "FL"),
                                              Call("BRGHTN", 36600, None, None, "8", "", True, "SL")])
    own = Plan("Y2", "1X50", "SN", calls=[Call("HOVE", None, 36000, None), Call("BRGHTN", 36600, None, None)])
    far = Plan("Y3", "1A01", "GW", calls=[Call("PADTON", None, 36000, None), Call("RDNGSTN", 37000, None, None)])
    save_day([freight, own, far], tuesday, folder)
    plans, why = national_plans(1, folder, now)
    assert why == "" and len(plans) == 3
    assert national_plans(5, folder, now)[0] is None and "Tuesday" in national_plans(5, folder, now)[1]
    routes = national_routes(plans, 1, {"HOVE", "BRGHTN"}, {"HOVE": "Hove"}.get)
    assert [(r.headcode, r.operator, r.plan, r.days) for r in routes] == [("6M23", "DB", NATIONAL_PLAN, {1})]
    a, b, c = routes[0].points
    assert (a.name, a.arr, a.dep, a.stops, a.line) == ("Hove", None, 36000, True, "SL")
    assert (b.loc, b.arr, b.dep, b.stops) == ("PRSTP", 36300, 36300, False)         # a pass
    assert (c.arr, c.dep, c.plat, c.stops, c.path) == (36600, None, "8", True, "SL")


def test_another_operators_train_running_past_midnight_is_there_the_next_day(tmp_path, monkeypatch):
    """(24 Dec 2026) its train left the map at 00:00."""
    from rstools.trackmap import otherops
    from rstools.trackmap.route import Point, Route
    late = Route("1Z99AA", "1Z99AA", "LTP", {0}, [Point("A", "A", None, 86000), Point("B", "B", 87000, None)], [], [],
                 operator="ZZ")
    monkeypatch.setattr("rstools.others.load", lambda paths, log: ["plan"])
    monkeypatch.setattr(otherops, "_on_day", lambda plans, day: [late] if day == 0 else [])
    routes, problems = otherops.routes_each(["a.cif"], 1)
    assert not problems and [(r.start, r.end, r.operator, r.days) for r in routes] == [(-400, 600, "ZZ", {1})]
    assert otherops.routes_each(["a.cif"], 0)[0] == [late]


def test_network_rails_trains_still_running_after_midnight_are_carried_over(tmp_path):
    """(5.0.39) They left the map at 00:00. Live keeps today's timetable and yesterday's: yesterday's late trains are
    on today's map, and on yesterday's map there is no day before to add."""
    import datetime as dt
    import time

    from rstools.livefeed.schedule import Call, Plan, save_day
    from rstools.trackmap.otherops import NATIONAL_PLAN, national_day
    tuesday, monday = dt.date(2026, 12, 8), dt.date(2026, 12, 7)
    now, folder = time.mktime((2026, 12, 8, 12, 0, 0, 0, 0, -1)), str(tmp_path)

    def freight(uid, head, start, end, op="DB"):
        return Plan(uid, head, op, calls=[Call("HOVE", None, start, None), Call("BRGHTN", end, None, None)])
    save_day([freight("Y1", "6M23", 36000, 36600)], tuesday, folder)
    save_day([freight("Y2", "6M99", 86000, 87000), freight("Y3", "6M01", 80000, 81000),
              freight("Y4", "1X99", 86000, 87000, "SN")], monday, folder)
    routes, why = national_day(1, {"HOVE"}, folder=folder, now=now)
    assert why == "" and [(r.headcode, r.start, r.end, r.days, r.plan) for r in routes] == [
        ("6M99", -400, 600, {1}, NATIONAL_PLAN), ("6M23", 36000, 36600, {1}, NATIONAL_PLAN)]
    assert [r.headcode for r in national_day(0, {"HOVE"}, folder=folder, now=now)[0]] == ["6M01", "6M99"]
    assert national_day(5, {"HOVE"}, folder=folder, now=now)[1]
