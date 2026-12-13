"""A train's planned route from an Attune XML: its timing points, junctions, lines and units, where it is at any
time by the plan, following it on the track map view, and the Live View's route pane and right-click menu
(synthetic XML only - real plans are never committed)."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import test_berthing as tb  # noqa: E402
from rstools.trackmap import route as R  # noqa: E402

LOCS = ('<location tiploc="PRSTPRK" longDesc="Preston Park"/><location tiploc="WNDMLBJ" longDesc="Windmill '
        'Bridge Jn"/><location tiploc="VIC" longDesc="London Victoria"/>')


def _train(tid, key, days, legs):
    """legs: (origin, dep, dest, arr, depPlat, arrPlat, passes at dest)"""
    body = ""
    for o, d, t, a, dp, ap, passes in legs:
        stop = ' arrStopType="P"' if passes else ""
        body += (f'<leg origin="{o}" dep="{d}" dest="{t}" arr="{a}" depPlat="{dp}" arrPlat="{ap}" depLine="FL" '
                 f'arrPath="SL"{stop}/>')
    return f'<train id="{tid}" trainKey="{key}" daysRun="{days}" planType="L">{body}</train>'


def _plan(tmp_path):
    trains = [_train("1A23XX", "9", tb.WEEKDAYS, [("BRGHTN", "06:00:00", "PRSTPRK", "06:04:00", "1", "", False),
                                                  ("PRSTPRK", "06:05:00", "WNDMLBJ", "06:40:00", "", "", True),
                                                  ("WNDMLBJ", "06:40:00", "VIC", "06:55:00", "", "7", False)]),
              _train("1A23XX", "10", "NNNNNNNYN", [("BRGHTN", "09:00:00", "VIC", "10:00:00", "2", "8", False)]),
              _train("2N99XX", "11", tb.WEEKDAYS, [("VIC", "23:30:00", "BRGHTN", "00:40:00", "3", "4", False)])]
    diagrams = [tb.diagram("19", "377/4", [("BRGHTN", "06:00:00", "VIC", "06:55:00", "1A23XX", "9", ["19", "20"])],
                           "x", days=tb.WEEKDAYS)]
    path = tmp_path / "route.xml"
    path.write_text(tb.xml(trains, diagrams).replace("</locationList>", LOCS + "</locationList>"))
    return str(path)


def test_a_train_is_read_with_every_timing_point_its_junctions_lines_and_units(tmp_path):
    xml = _plan(tmp_path)
    r = R.routes_for(xml, "1A23", 0)
    assert len(r) == 1                                   # the Saturday version left out on a Monday
    r = r[0]
    assert r.label() == "1A23 06:00 Brighton \u2013 London Victoria (Mon-Fri)"
    assert r.units == ["BI19", "BI20"] and r.fleets == ["377/4"]
    assert [p.name for p in r.points] == ["Brighton", "Preston Park", "Windmill Bridge Jn", "London Victoria"]
    jn = r.points[2]
    assert jn.junction and not jn.stops and [p.name for p in r.junctions()] == ["Windmill Bridge Jn"]
    assert r.points[0].plat == "1" and r.points[-1].plat == "7"
    assert r.points[0].line == "FL" and r.points[1].path == "SL"


def test_where_the_train_is_by_the_plan_at_any_time(tmp_path):
    r = R.routes_for(_plan(tmp_path), "1A23", 0)[0]
    six = 6 * 3600
    assert r.where(six - 60).state == "before" and "leaves Brighton at 06:00" in r.describe(six - 60)
    w = r.where(six + 120)
    assert (w.state, w.index, w.next, round(w.frac, 2)) == ("moving", 0, 1, 0.5)
    assert r.where(six + 270).state == "at" and r.describe(six + 270).startswith("At Preston Park")
    text = r.describe(six + 20 * 60)                     # past the junction's timing point it heads for
    assert "Windmill Bridge Jn (pass 06:40)" in text and "next stop London Victoria at 06:55" in text
    assert r.stop_at(six + 20 * 60) == (3, "next")       # the map shows where it is heading
    assert r.where(7 * 3600).state == "after" and r.describe(7 * 3600).startswith("Finished")
    assert R.follow_target(_plan(tmp_path), r, six - 60)[0] == "Brighton"


def test_the_version_meant_and_the_one_running_now(tmp_path):
    xml = _plan(tmp_path)
    both = R.routes_for(xml, "1A23", None, near=9 * 3600)
    assert [x.key for x in both] == ["10", "9"]          # the one starting nearest the time first
    night = R.routes_for(xml, "2N99", 1)
    got, day, t = R.running_now(night, 1, 600)           # Tuesday 00:10: Monday's train, past 24:00
    assert got is not None and got.key == "11" and t == 600 + R.DAY and day == 0
    assert "Between London Victoria" in got.describe(t)
    assert [r.headcode for r in R.trains_on(xml, 0)] == ["1A23", "2N99"]


def test_live_view_items_name_their_train():
    assert R.item_hint("1A23 SX", "pair|1A23|SX|06:12") == ("1A23", {0, 1, 2, 3, 4}, 6 * 3600 + 720)
    assert R.item_hint("Brighton P1", "Sheet|berth") == ("", None, None)
    assert R.headcode_in("5H73BV") == "5H73" and R.headcode_in("BI19") == ""
    assert R.is_junction("Windmill Bridge Jn") and R.is_junction("Clapham Junction") and not R.is_junction("Jnr")


def test_a_file_that_is_not_a_plan_is_refused_plainly(tmp_path):
    bad = tmp_path / "bad.xml"
    bad.write_text('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e "boom">]><x>&e;</x>')
    with pytest.raises(R.RouteError):
        R.read_plan(str(bad))
    with pytest.raises(R.RouteError):
        R.plan_of(str(tmp_path / "missing.xml"))


def test_every_timing_point_is_kept_when_the_xml_leaves_things_out():
    legs = [{"origin": "BRGHTN", "dep": "23:50:00", "dest": "PRSTPRK", "arr": "23:54:00", "depPlat": "1"},
            {"origin": "PRSTPRK", "dep": "23:55:00", "dest": "WNDMLBJ", "arr": "", "arrStopType": "P"},
            {"origin": "WNDMLBJ", "dep": "", "dest": "CLPHMJC", "arr": "00:30:00"},
            {"origin": "BATRSPK", "dep": "00:40:00", "dest": "VIC", "arr": "00:45:00", "arrPlat": "=7"}]
    names = {"BRGHTN": "Brighton", "CLPHMJC": "Clapham Junction"}
    pts, notes = R.points_of(legs, lambda loc: names.get(loc, loc))
    assert [p.loc for p in pts] == ["BRGHTN", "PRSTPRK", "WNDMLBJ", "CLPHMJC", "BATRSPK", "VIC"]
    jn = pts[2]                                          # no time either side of it: between 23:55 and 00:30
    assert jn.estimated and not jn.stops and pts[1].dep < jn.time < pts[3].arr
    assert pts[3].arr == 86400 + 1800 and pts[-1].arr == 86400 + 2700        # past midnight, never backwards
    assert pts[4].gap and not pts[3].gap and pts[3].junction                 # Clapham to Battersea: no leg
    assert pts[-1].plat == "=7"                          # kept as read (made text where a file is written)
    assert any("estimated" in n for n in notes) and any("Clapham Junction \u2013 BATRSPK" in n for n in notes)
    times = [p.time for p in pts]
    assert times == sorted(times)


def test_two_versions_of_a_train_are_compared_in_words(tmp_path):
    xml = _plan(tmp_path)
    a = R.routes_for(xml, "1A23", 0)[0]
    pts = [R.Point(p.loc, p.name, p.arr, p.dep, p.plat, p.stops, p.passenger, p.line, p.path, p.junction)
           for p in a.points]
    pts[0].dep = 6 * 3600 + 180                          # leaves 3 minutes later from another platform
    pts[0].plat = "2"
    pts[1].stops = False                                 # runs through Preston Park now
    pts.insert(3, R.Point("CLPHMJC", "Clapham Junction", 6 * 3600 + 2880, 6 * 3600 + 2940))
    b = R.Route(a.train, "99", a.plan, {0, 1, 2, 3, 4, 5}, pts, ["BI21"], ["377/4"])
    words = R.compare_routes(a, b)
    assert "Days: Mon-Fri -> Mon-Sat" in words
    assert any(w.startswith("Leaves 06:03 (was 06:00, 3 min later)") for w in words)
    assert any(w.startswith("Brighton:") and "platform 1 -> 2" in w for w in words)
    assert any(w.startswith("Preston Park:") and "now passes" in w for w in words)
    assert any(w.startswith("Now calls at Clapham Junction") for w in words)
    assert any(w.startswith("Units: BI21") for w in words)
    assert R.compare_routes(a, a) == ["The planned route and times are the same in both plans."]
    assert R.compare_routes(None, a)[0].startswith("New in the updated plan")
    cmp = R.Comparison(a, b, xml, xml, changes=words)
    assert cmp.lead(6 * 3600)[0] is b and cmp.start == a.start and cmp.end == b.end
    assert [n for n, _w in cmp.describe(6 * 3600 + 120)] == ["Original", "Updated"]


def test_a_unit_types_brand_comes_from_the_fleet_data(monkeypatch):
    """IMP-31: the fleet data's GTR Brand column decides a unit type's brand on the track map (a new type needs no
    release), before the built-in table; a user's older fleet list gains the column, filled with the built-in
    brands, and keeps its own values and columns."""
    import csv
    from rstools.statspack import fleet
    from rstools.trackmap import operators as O
    path = fleet.user_fleet_path()
    old_cols = [c for c in fleet.COLUMNS if c != "GTR Brand"] + ["My notes"]
    with open(fleet.DEFAULT_CSV, encoding="utf-8-sig", newline="") as fh:
        built_in = list(csv.DictReader(fh))
    rows = [{c: r.get(c, "") for c in old_cols} for r in built_in]
    rows.append({"Class Name": "999/1", "Operator": "TLGN", "My notes": "new trains"})
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, old_cols)
        w.writeheader()
        w.writerows(rows)
    fleet._CHECKED.clear()
    fleet.ensure_user_copy()                                    # the upgrade on first use
    with open(path, encoding="utf-8-sig", newline="") as fh:
        got = {r["Class Name"]: r for r in csv.DictReader(fh)}
    assert got["387/2"]["GTR Brand"] == "Gatwick Express" and got["999/1"]["My notes"] == "new trains"
    O._LISTED.update(at=None)
    assert O.operator_of("999/1") == O.GREAT_NORTHERN           # no brand yet: its TLGN code (not a class 9 train)
    got["999/1"]["GTR Brand"] = "thameslink"                    # typed in Settings > Fleet data (any case)
    got["377/4"]["GTR Brand"] = "Great Northern"                # and one changed
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, list(next(iter(got.values()))))
        w.writeheader()
        w.writerows(got.values())
    O._LISTED.update(at=None)
    assert O.operator_of("999/1") == O.THAMESLINK and O.operator_of("377/4") == O.GREAT_NORTHERN
    assert O.operator_of("377/3") == O.SOUTHERN and O.operator_of("455/8") == O.SOUTHERN   # built-in still used
    O._LISTED.update(at=None, table=None, brands={})


def test_gtr_operators_and_their_colours():
    from rstools.trackmap import operators as O
    assert O.operator_of("377/4", "BI19", "1A23") == O.SOUTHERN
    assert O.operator_of("387/2", "SL1", "9X10") == O.GATWICK
    assert O.operator_of("700/1", "", "9J01") == O.THAMESLINK
    assert O.operator_of("717", "HE3", "2W01") == O.GREAT_NORTHERN
    assert O.operator_of("", "TB4", "") == O.THAMESLINK and O.operator_of("3 377Q") == O.SOUTHERN
    assert O.operator_of("", "XX1", "1A23") is None
    assert O.route_operator(["387/1"], ["HE5"], "1P01") == O.GREAT_NORTHERN
    assert O.shades(None, ("#000000", "#111111")) == ("#000000", "#111111")
    base, light = O.shades(O.SOUTHERN, ("", ""))
    assert base == O.COLOURS[O.SOUTHERN] and light != base and len({*O.COLOURS.values()}) == 4


def test_following_a_train_just_after_midnight_shows_the_night_before(tmp_path):
    """A 23:30 train followed at Tuesday 00:30 is Monday's, shown on Monday at 24:30 - not Tuesday's train that
    night (LOW-119)."""
    xml = _plan(tmp_path)
    night = R.routes_for(xml, "2N99", 1)
    got, day, t = R.running_now(night, 1, 1800)
    assert got is not None and (day, t) == (0, 1800 + R.DAY)
    assert R.follow_when(got, 1, 1800, t, day) == (0, 1800 + R.DAY)
    assert R.follow_when(got, 1, 8 * 3600) == (1, 23 * 3600 + 1740)       # no time given: just before it starts
    assert R.follow_when(got, 6, 8 * 3600)[0] == 0                         # not on Sunday: its first day


def test_clear_options_clears_trackmap_xml():
    """'Clear remembered inputs' also forgets the track map view's XML and place, which the route pane and the
    right-click 'track map' fall back to (LOW-135)."""
    from cwn_compare.options import Options
    from rstools.remembered import clear_options
    opts = Options()
    opts.trackmap_xml, opts.trackmap_place, opts.live_route_xml = "C:/plans/plan.xml", "Brighton", "C:/plans/b.xml"
    clear_options(opts)
    assert (opts.trackmap_xml, opts.trackmap_place, opts.live_route_xml) == ("", "", "")
