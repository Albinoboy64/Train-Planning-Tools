"""Units with no next-day number (most of TLGN's have none) followed by the siding road or platform where they stable
(rstools.statspack.units_berth), depots with no road shown ending a unit's cycle, and the depot visits with no
WASH, CET or FUEL shown. Made-up TRENT prints only."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.statspack.engine import PlanInputs, load_plan  # noqa: E402
from rstools.statspack.units import Depots, checks_report, follow_units, wash_cet_reports  # noqa: E402
from rstools.statspack.units_berth import road_of, same_road  # noqa: E402
from tests.test_statspack import act, diagram, move, write_docx  # noqa: E402


def stables(num, days, loc, road, route=None, extra=()):
    """A diagram that works one train into `loc` and stables there on `road` at 08:00 ('' shows none)."""
    return diagram("HE", num, days, "700/0", [
        move("BRGHTN", "", "1", "", "07.00", f"1B{num:02d}HE", route or f"{num}(1)", 30.0, 30.0),
        *extra, act(loc, road, "08+00", "STABLD")], 30.0, 0.0)


def leaves(num, days, loc, road, route=None, at="07+00"):
    """A diagram that leaves `loc` from `road` and stables at Brighton."""
    return diagram("HE", num, days, "700/0", [
        move(loc, "", road, "", at, f"5B{num:02d}HE", route or f"{num}(1)", 30.0, 30.0),
        act("BRGHTN", "4", "08+00", "STABLD")], 0.0, 30.0)


def follow(lines, folder, depot_acts=False):
    p = os.path.join(folder, f"p{len(os.listdir(folder))}.docx")
    write_docx(p, lines)
    plan = load_plan(PlanInputs("", p), xml_optional=True)
    depots = Depots.load({}, os.path.join(folder, "none.csv"))
    units, per_day, warnings = follow_units(plan.trent, None, [0, 1], depots, depot_acts)
    return {u.diagrams[0].key: u for u in units if u.diagrams[0].day == 0}, units, per_day, warnings, plan


def test_the_print_s_platform_and_road_columns_are_read():
    with tempfile.TemporaryDirectory() as d:
        *_rest, plan = follow(stables(1, "MO", "KNGX", "8F") + leaves(2, "TO", "SIDINGA", "S12"), d)
        rows = {x.key: x.rows for x in plan.trent.diagrams}
        assert (rows["HE1"][0].dp, rows["HE1"][-1].ap) == ("1", "8F")
        assert rows["HE2"][0].dp == "S12"
    assert road_of("10F") == ("10", "F") and road_of("S2") == ("S2", "")
    assert same_road("RE", "REC") and same_road("8F", "8") and not same_road("8F", "8R")
    assert not same_road("S1", "S12") and not same_road("1", "1A") and not same_road("", "S1")


def test_units_are_followed_by_the_road_they_stable_on_not_inferred():
    """Two units in one siding, each on its own road: each forms the train that leaves its road the next day."""
    with tempfile.TemporaryDirectory() as d:
        first, units, per_day, warnings, _plan = follow(
            stables(1, "MO", "SIDINGA", "S1") + stables(2, "MO", "SIDINGA", "S2")
            + leaves(3, "TO", "SIDINGA", "S2") + leaves(4, "TO", "SIDINGA", "S1", at="07+30"), d)
        assert [x.key for x in first["HE1"].diagrams] == ["HE1", "HE4"] and first["HE1"].links == ["berth"]
        assert [x.key for x in first["HE2"].diagrams] == ["HE2", "HE3"] and first["HE2"].links == ["berth"]
        assert not any(u.inferred for u in units) and not checks_report(units)
        rep = next(r for r in wash_cet_reports(units, per_day, True) if r.name == "Washes by Unit")
        assert {r[0]: (r[-2], r[-1]) for r in rep.rows}["MO HE1"] == ("MO HE1 > TO HE4", "Siding or platform")
        inferred = next(r for r in wash_cet_reports(units, per_day, True) if r.name == "Inferred Links")
        assert inferred.rows == []
        assert any("followed by the siding road or platform" in w for w in warnings)


def test_a_coupled_train_turns_round_against_the_buffers():
    """Two units arriving together leave together; the unit at the front on arrival leaves at the rear."""
    with tempfile.TemporaryDirectory() as d:
        first, *_rest = follow(
            stables(5, "MO", "SIDINGB", "S3", "5(1)\\6(2)") + stables(6, "MO", "SIDINGB", "S3", "5(1)\\6(2)")
            + leaves(7, "TO", "SIDINGB", "S3", "7(1)\\8(2)") + leaves(8, "TO", "SIDINGB", "S3", "7(1)\\8(2)"), d)
        assert [x.key for x in first["HE5"].diagrams] == ["HE5", "HE8"]
        assert [x.key for x in first["HE6"].diagrams] == ["HE6", "HE7"]


def test_the_place_on_the_platform_and_a_road_cut_short_still_match():
    """'8F' and '8R' are the front and rear of platform 8; the print cuts some arrival roads short ('RE' for
    'REC')."""
    with tempfile.TemporaryDirectory() as d:
        first, units, *_rest = follow(
            stables(9, "MO", "KNGX", "8F") + stables(10, "MO", "KNGX", "8R")
            + leaves(11, "TO", "KNGX", "8R") + leaves(12, "TO", "KNGX", "8F", at="07+30")
            + stables(13, "MO", "SIDINGC", "RE") + leaves(14, "TO", "SIDINGC", "REC"), d)
        assert [x.key for x in first["HE9"].diagrams] == ["HE9", "HE12"]
        assert [x.key for x in first["HE10"].diagrams] == ["HE10", "HE11"]
        assert [x.key for x in first["HE13"].diagrams] == ["HE13", "HE14"] and first["HE13"].links == ["berth"]


def test_a_depot_with_no_road_shown_ends_the_cycle_and_its_missing_work_is_flagged():
    """Hornsey with no road shown: the unit's cycle ends there (not matched onwards, not listed as missing a
    next-day number); a unit ending there with no WASH, CET or FUEL shown is flagged."""
    with tempfile.TemporaryDirectory() as d:
        wash = act("HRNSYMD", "", "07+50", "WASH")
        first, units, *_rest = follow(
            stables(15, "MO", "HRNSYMD", "") + stables(16, "MO", "HRNSYMD", "", extra=[wash])
            + leaves(17, "TO", "HRNSYMD", "") + leaves(18, "TO", "HRNSYMD", "", at="07+30"), d)
        assert len(first["HE15"].diagrams) == 1 and len(first["HE16"].diagrams) == 1
        rows = checks_report(units)[0].rows
        assert [(r[0], r[1], r[3]) for r in rows] == [("MO", "HE15", "No WASH, CET or FUEL at the depot")], rows
        assert "ends its cycle at Hornsey depot" in rows[0][5]


def test_the_depot_option_takes_units_at_the_major_depots_as_washed_cet_d_and_fuelled():
    """(5.0.21, the owner's option, off unless chosen) a unit ending its day at a major depot is taken as having a
    WASH, CET and FUEL there: no check row for it, and the reports say why; elsewhere nothing changes."""
    with tempfile.TemporaryDirectory() as d:
        lines = stables(15, "MO", "HRNSYMD", "") + stables(16, "MO", "SIDINGA", "S1") + leaves(17, "TO", "HRNSYMD", "")
        first, units, per_day, *_rest = follow(lines, d, depot_acts=True)
        hornsey, siding = first["HE15"].diagrams[0], first["HE16"].diagrams[0]
        assert (hornsey.washes, hornsey.cets, hornsey.fuels, hornsey.assumed) == (1, 1, 1, True)
        assert [a for a, _loc, _t in hornsey.done] == ["WASH", "CET", "FUEL"]
        assert (siding.washes, siding.assumed) == (0, False)
        assert not [r for rep in checks_report(units) for r in rep.rows]
        rep = next(r for r in wash_cet_reports(units, per_day, True) if r.name == "Washes by Unit")
        assert "taken as washed, CET'd and fuelled there (the depot option)" in rep.note
        _first, off, off_days, *_rest = follow(lines, d)
        assert [r[3] for rep in checks_report(off) for r in rep.rows] == ["No WASH, CET or FUEL at the depot"]
        rep = next(r for r in wash_cet_reports(off, off_days, True) if r.name == "Washes by Unit")
        assert "depot option" not in rep.note


def test_a_siding_with_no_roads_shown_pairs_only_the_one_unit_of_its_kind():
    """Where the print shows no road, two alike units end their cycle there (as at a depot, with no check row and
    no WASH/CET flag, as the siding is not a depot); the one unit of another kind is paired, a sure link (5.0.21,
    the owner: only that unit could form it), not an inferred one."""
    with tempfile.TemporaryDirectory() as d:
        lines = (stables(19, "MO", "SIDINGD", "") + stables(20, "MO", "SIDINGD", "")
                 + leaves(21, "TO", "SIDINGD", "") + leaves(22, "TO", "SIDINGD", "", at="07+30"))
        lines += diagram("HE", 35, "MO", "717/0", [
            move("BRGHTN", "", "1", "", "07.00", "1B35HE", "35(1)", 30.0, 30.0),
            act("SIDINGD", "", "08+00", "STABLD")], 30.0, 0.0)
        lines += diagram("HE", 36, "TO", "717/0", [
            move("SIDINGD", "", "", "", "07+10", "5B36HE", "36(1)", 30.0, 30.0),
            act("BRGHTN", "4", "08+00", "STABLD")], 0.0, 30.0)
        first, units, *_rest = follow(lines, d)
        assert len(first["HE19"].diagrams) == 1 and len(first["HE20"].diagrams) == 1
        assert [x.key for x in first["HE35"].diagrams] == ["HE35", "HE36"] and first["HE35"].links == ["only"]
        assert not first["HE35"].inferred
        assert not [r for rep in checks_report(units) for r in rep.rows]


def test_the_major_depots_end_the_cycle_even_on_a_road_and_their_berthing_sidings_match_by_road():
    """Three Bridges' Up depot and Stewarts Lane depot end a unit's cycle even with a road shown (the units are
    sorted out on the ground); Stewarts Lane's berthing sidings, Selhurst Field Sidings and Tilgate are matched by
    road, and end the cycle only where the print shows no road."""
    with tempfile.TemporaryDirectory() as d:
        first, *_rest = follow(
            stables(23, "MO", "THBDUTD", "4") + leaves(24, "TO", "THBDUTD", "4")
            + stables(25, "MO", "STWTTMD", "2") + leaves(26, "TO", "STWTTMD", "2")
            + stables(33, "MO", "STWTBS", "S2") + leaves(34, "TO", "STWTBS", "S2")
            + stables(27, "MO", "SLHRSTF", "6") + leaves(28, "TO", "SLHRSTF", "6")
            + stables(29, "MO", "THBDTGS", "3") + leaves(30, "TO", "THBDTGS", "3")
            + stables(31, "MO", "THBDTGS", ""), d)
        assert [len(first[k].diagrams) for k in ("HE23", "HE25", "HE31")] == [1, 1, 1]
        assert [x.key for x in first["HE27"].diagrams] == ["HE27", "HE28"] and first["HE27"].links == ["berth"]
        assert [x.key for x in first["HE29"].diagrams] == ["HE29", "HE30"] and first["HE29"].links == ["berth"]
        assert [x.key for x in first["HE33"].diagrams] == ["HE33", "HE34"] and first["HE33"].links == ["berth"]


def test_audit5_units_are_not_followed_over_a_day_that_was_not_chosen():
    """STK-5: with Monday and Wednesday chosen, Monday's unit was tied to the one leaving its road on Wednesday,
    though another could have come and gone on Tuesday."""
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "p.docx")
        write_docx(p, stables(1, "MO", "SIDINGA", "S1") + leaves(2, "WO", "SIDINGA", "S1"))
        plan = load_plan(PlanInputs("", p), xml_optional=True)
        depots = Depots.load({}, os.path.join(d, "none.csv"))
        units, _days, warnings = follow_units(plan.trent, None, [0, 2], depots, False)
        assert sorted([x.key for x in u.diagrams] for u in units) == [["HE1"], ["HE2"]]
        assert any("were not followed from Monday to Wednesday" in w for w in warnings)
        units, _days, warnings = follow_units(plan.trent, None, [0, 1, 2], depots, False)
        assert not any("were not chosen" in w for w in warnings)


def test_audit5_a_unit_with_no_road_shown_stops_a_road_shown_one_being_the_only_one():
    """STK-15: of two alike units that stable there, one with its road shown and one without, the first was linked
    to the next day's diagram as the only one of its kind."""
    with tempfile.TemporaryDirectory() as d:
        lines = (stables(19, "MO", "SIDINGD", "S1") + stables(20, "MO", "SIDINGD", "")
                 + leaves(21, "TO", "SIDINGD", ""))
        first, *_rest = follow(lines, d)
        assert "only" not in first["HE19"].links and "only" not in first["HE20"].links
        lines = (stables(19, "MO", "SIDINGD", "S1") + stables(20, "MO", "SIDINGD", "")       # (its road is still sure)
                 + leaves(21, "TO", "SIDINGD", "S1"))
        assert follow(lines, d)[0]["HE19"].links == ["berth"]
