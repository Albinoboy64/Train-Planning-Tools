"""The train comparison (rstools.trainchange) on made-up trains and diagrams."""
import datetime as dt
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import datesplit as DS
from rstools import trainchange as TC
from rstools.berthing.xmlread import Move, TrainVersion, UnitDiagram
from rstools.stationbook import Call

NAMES = {"BTN": "Brighton", "HHE": "Haywards Heath", "GTW": "Gatwick Airport", "VIC": "London Victoria",
         "PRP": "Preston Park", "TBD": "Three Bridges"}.get


def run(hc="1A01", calls=(("BTN", None, 600, "4"), ("HHE", 615, 616, "1"), ("VIC", 660, None, "15")),
        units=1, fleets=("377/4",), passing=()):
    return TC.Run(hc, tuple(TC.Stop(loc, None if a is None else a * 60, None if d is None else d * 60, p,
                                    loc not in passing) for loc, a, d, p in calls), units, fleets)


def test_each_kind_of_change_is_named_with_its_detail():
    a = run()
    assert TC.compare(a, a) == []
    later = run(calls=(("BTN", None, 602, "4"), ("HHE", 617, 618, "1"), ("VIC", 665, None, "15")))
    assert TC.compare(a, later, NAMES) == [("Retimed", "+2 min from Brighton, up to +5 min at London Victoria")]
    half = run(calls=(("BTN", None, 600, "4"), ("HHE", 615.5, 616.5, "1"), ("VIC", 660, None, "15")))
    assert TC.compare(a, half, NAMES) == [("Retimed", "+0.5 min at Haywards Heath")]
    short = run(calls=(("BTN", None, 600, "4"), ("HHE", 615, None, "1")))
    assert TC.compare(a, short, NAMES)[0] == ("Turned short", "Brighton – Haywards Heath, was Brighton – London "
                                                              "Victoria")
    via = run(calls=(("BTN", None, 600, "4"), ("GTW", 625, 626, "5"), ("VIC", 660, None, "15")))
    assert TC.compare(a, via, NAMES) == [("Rerouted", "now via Gatwick Airport; not via Haywards Heath")]
    plat = run(calls=(("BTN", None, 600, "5"), ("HHE", 615, 616, "1"), ("VIC", 660, None, "15")))
    assert TC.compare(a, plat, NAMES) == [("Platforms", "Brighton 5 (was 4)")]
    passes = run(passing=("HHE",))
    assert TC.compare(a, passes, NAMES) == [("Stops", "no longer calls at Haywards Heath")]
    assert TC.compare(passes, a, NAMES) == [("Stops", "now calls at Haywards Heath")]
    assert TC.compare(a, run(units=2, fleets=("377/3",))) == [("Formation", "2 units (was 1)"),
                                                              ("Unit type", "377/3 (was 377/4)")]


def test_trains_are_paired_by_headcode_and_a_renumbered_one_is_found():
    a, b = run("1A01"), run("1A02", calls=(("BTN", None, 700, "4"), ("VIC", 760, None, "15")))
    renamed = run("1B01")
    got = TC.changes([a, b], [renamed, run("2C01", calls=(("BTN", None, 900, "1"), ("TBD", 930, None, "2")))], NAMES)
    assert [(c.headcode, c.what(), c.detail()) for c in got] == [
        ("1A02", "Removed", ""), ("1B01", "Renumbered", "was 1A01"), ("2C01", "Added", "")]
    twice = [run("5A01"), run("5A01", calls=(("VIC", None, 900, "15"), ("BTN", 960, None, "4")))]
    later = [twice[0], run("5A01", calls=(("VIC", None, 905, "15"), ("BTN", 965, None, "4")))]
    assert [c.what() for c in TC.changes(twice, later)] == ["Retimed"]          # (each run of a headcode paired)
    assert TC.counts([TC.Row("1A01", (0,), "", "", "", "Retimed, Platforms", ""),
                      TC.Row("1A02", (0,), "", "", "", "Retimed", "")]) == {"Retimed": 2, "Platforms": 1}


def test_a_parts_trains_come_from_its_diagrams_with_their_units_and_weekdays():
    """BI1 (377/4) works 1A01 alone until 15/09; from 16/09 it runs on weekdays coupled with BI2 and 1A01 leaves
    two minutes later. On Sundays 1A01 does not change."""
    def calls(dep):
        return [Call("BTN", None, None, dep, dep, "4", True, True), Call("VIC", dep + 3600, dep + 3600, None, None,
                                                                         "15", True, True)]
    trains = {"k1": TrainVersion("1A01", "k1", "L", set(range(7)), calls(36000)),
              "k2": TrainVersion("1A01", "k2", "L", set(range(5)), calls(36120))}

    def diag(key, days, mkey, coupled, start, end):
        return UnitDiagram(key, "377/4", set(days), "L", 0, [Move("1A01", mkey, "BTN", "VIC", 0, 0, coupled)],
                           start=start, end=end)
    x = SimpleNamespace(trains=trains, diagrams=[
        diag("BI1", range(7), "k1", [], "2027-05-16", "2027-09-15"),
        diag("BI1", range(5), "k2", ["BI1", "BI2"], "2027-09-16", "2027-12-11"),
        diag("BI2", range(5), "k2", ["BI1", "BI2"], "2027-09-16", "2027-12-11"),
        diag("BI1", {5, 6}, "k1", [], "2027-09-16", "2027-12-11")])
    main, part = DS.Span(dt.date(2027, 5, 16), dt.date(2027, 9, 15)), DS.Span(dt.date(2027, 9, 16),
                                                                              dt.date(2027, 12, 11))
    assert TC.runs([x], part, 6)[0].units == 1 and TC.runs([x], part, 0)[0].units == 2
    rows = TC.part_rows([x], main, part, NAMES)
    assert rows == [TC.Row("1A01", (0, 1, 2, 3, 4), "Brighton", "London Victoria", "10:02", "Retimed, Formation",
                           "+2 min from Brighton; 2 units (was 1)")]


def test_the_crew_tabs_find_the_turns_rules_and_routes_a_part_touches():
    """From 16/09 1A01 runs five minutes later from Haywards Heath (a relief point) and 1C01 runs via Gatwick.
    Turn BHD 1 leaves 1A01 at Haywards Heath and joins 2X01 there five minutes later; BHD's turns work no train
    through Gatwick."""
    from rstools.berthing import splitcrew as SCR

    def calls(*stops):
        return [Call(loc, a, a, d, d, "1", True, True) for loc, a, d in stops]
    m = 60
    trains = {
        "a1": TrainVersion("1A01", "a1", "L", set(range(7)), calls(("BTN", None, 600 * m), ("HHE", 615 * m, 616 * m),
                                                                   ("VIC", 660 * m, None))),
        "a2": TrainVersion("1A01", "a2", "L", set(range(7)), calls(("BTN", None, 600 * m), ("HHE", 620 * m, 621 * m),
                                                                   ("VIC", 665 * m, None))),
        "x1": TrainVersion("2X01", "x1", "L", set(range(7)), calls(("HHE", None, 620 * m), ("BTN", 640 * m, None))),
        "c1": TrainVersion("1C01", "c1", "L", set(range(7)), calls(("BTN", None, 700 * m), ("HHE", 715 * m, 716 * m),
                                                                   ("VIC", 760 * m, None))),
        "c2": TrainVersion("1C01", "c2", "L", set(range(7)), calls(("BTN", None, 700 * m), ("GTW", 725 * m, 726 * m),
                                                                   ("VIC", 760 * m, None)))}

    def diag(key, keys, start, end, static=""):
        moves = [Move(trains[k].id, k, trains[k].calls[0].loc, trains[k].calls[-1].loc, trains[k].calls[0].dep,
                      trains[k].calls[-1].arr, []) for k in keys]
        return UnitDiagram(key, "377/4", set(range(7)), "L", 0, moves, static_loc=static, start=start, end=end)
    x = SimpleNamespace(trains=trains, diagrams=[
        diag("BI1", ["a1", "c1"], "2027-05-16", "2027-09-15", "BTN"),
        diag("BI1", ["a2", "c2"], "2027-09-16", "2027-12-11", "VIC"),
        diag("BI2", ["x1"], "2027-05-16", "2027-12-11")])
    main, part = DS.Span(dt.date(2027, 5, 16), dt.date(2027, 9, 15)), DS.Span(dt.date(2027, 9, 16),
                                                                              dt.date(2027, 12, 11))
    work = [{"Print": "SNGX DVR", "Depot": "BHD", "Turn": "1", "Days": "SX", "From": "", "Signs on": "09:30",
             "Train": "1A01", "Joins": "Btn", "Joins at": "10:00", "Joins TIPLOC": "BTN", "Leaves": "HHeath",
             "Leaves at": "10:15", "Leaves TIPLOC": "HHE"},
            {"Print": "SNGX DVR", "Depot": "BHD", "Turn": "1", "Days": "SX", "From": "", "Train": "2X01",
             "Joins": "HHeath", "Joins at": "10:20", "Joins TIPLOC": "HHE", "Leaves": "Btn", "Leaves at": "10:40",
             "Leaves TIPLOC": "BTN"},
            {"Print": "SNGX DVR", "Depot": "BHD", "Turn": "2", "Days": "SX", "From": "", "Train": "1C01",
             "Joins": "Btn", "Joins at": "11:40", "Joins TIPLOC": "BTN", "Leaves": "Vic", "Leaves at": "12:40",
             "Leaves TIPLOC": "VIC"}]
    crew = SCR.Crew({"HHE"}, work)
    p = SCR.Parts([x], [main, part], main, NAMES)
    shared = SCR.share_rows(p)
    assert shared[1][1:] == ["", "Yes", 2]                     # (two trains differ: its own crew diagrams)
    splits = SCR.splits_rows(p, crew)
    assert splits == [["16/09/27 to 11/12/27", 1, 0, 0, 0, 0, "1A01"]]
    ends = SCR.ends_rows(p)
    assert ends == [["16/09/27 to 11/12/27", "BI1", "SNGX", "Every day", "Stables at London Victoria (was Brighton)"]]
    turns = SCR.turn_rows(p, crew)
    assert [(t[1], t[2], t[4]) for t in turns] == [("1A01", "Every day", "BHD 1 SX (DVR)"),
                                                   ("1C01", "Every day", "BHD 2 SX (DVR)")]
    # a turn that only prepares a train is listed with the turns the change touches, marked (the owner, 23 Dec 2026),
    # but its connections, places and depot are no part of the crew rules or route knowledge
    prep = {"Print": "SNGX DVR", "Depot": "PRD", "Turn": "3", "Days": "SX", "Train": "1C01", "Prep": "PP",
            "Joins": "Btn", "Joins at": next(w["Joins at"] for w in work if w["Train"] == "1C01"),
            "Joins TIPLOC": "BTN", "Leaves": "", "Leaves at": ""}
    more = SCR.Crew({"HHE"}, work + [prep, {**prep, "Train": "1A01", "Joins at": work[0]["Joins at"]}])
    assert [t[4] for t in SCR.turn_rows(p, more)] == ["BHD 1 SX (DVR), PRD 3 SX (DVR, prep)",
                                                      "BHD 2 SX (DVR), PRD 3 SX (DVR, prep)"]
    assert SCR.rule_rows(p, more) == SCR.rule_rows(p, crew) and SCR.route_rows(p, more) == SCR.route_rows(p, crew)
    rules = SCR.rule_rows(p, crew)
    assert rules == [["16/09/27 to 11/12/27", "BHD 1 SX (DVR)", "1A01", "Mon–Fri",
                      "connection at HHeath cut to 0 min (was 5)"]]
    routes = SCR.route_rows(p, crew)
    assert routes == [["16/09/27 to 11/12/27", "1C01", "Every day", "Gatwick Airport", "BHD"]]
    signed = SCR.Crew({"HHE"}, work, {"BHD": {"BTN101"}}, {"BTN101": "Brighton to Gatwick Airport via Haywards Heath",
                                                           "BTN102": "Gatwick Airport Sidings"})
    assert SCR.route_rows(p, signed) == []                     # (a route code BHD signs names Gatwick Airport)
    signed.signs["BHD"] = {"BTN102"}
    assert SCR.route_rows(p, signed) == []                     # (as whole words: Gatwick Airport Sidings names it)
    signed.routes["BTN102"] = "Gatwick Airports"
    assert SCR.route_rows(p, signed) == routes
    assert SCR.route_rows(p, SCR.Crew()) == [] and SCR.turn_rows(p, SCR.Crew()) == []
    # (5.0.1: a planner's own crew_work row may say just 'PNB' or 'PNB 5m', or leave a time blank)
    for said in ("PNB", "PNB 5m"):
        work[1]["Break before"] = said
        assert SCR.rule_rows(p, SCR.Crew({"HHE"}, work))[0][4].startswith("break at HHeath cut to 0 min")
    work[1]["Joins at"] = ""
    assert SCR.rule_rows(p, SCR.Crew({"HHE"}, work)) == []      # (no time: no gap to work out)


def test_a_train_calling_twice_at_a_relief_point_is_not_retimed_when_it_runs_alike():
    from rstools.berthing import splitcrew as SCR
    twice = run(calls=(("HHE", None, 600, "1"), ("BTN", 620, 625, "4"), ("HHE", 645, None, "2")))
    main, part = DS.Span(dt.date(2027, 5, 16), dt.date(2027, 9, 15)), DS.Span(dt.date(2027, 9, 16),
                                                                              dt.date(2027, 12, 11))
    p = SCR.Parts([SimpleNamespace(trains={}, diagrams=[])], [main, part], main, NAMES)
    p.runs = lambda span, wd: [twice]
    assert SCR.splits_rows(p, SCR.Crew({"HHE"}, [{}]))[0][1] == 0
    p.runs = lambda span, wd: [twice] if span == main else [run(calls=(("HHE", None, 600, "1"), ("BTN", 620, 625, "4"),
                                                                       ("HHE", 650, None, "2")))]
    assert SCR.splits_rows(p, SCR.Crew({"HHE"}, [{}]))[0][1] == 1


def test_the_station_stock_group_and_calendar_tabs():
    """From 16/09 BI1 (377/4) works 1A01 calling at Haywards Heath on platform 2, two minutes later, and gains a
    CET at Brighton; 2B01 (BI2, 377/3) stops running."""
    import openpyxl
    from rstools.berthing import splitcrew as SCR
    from rstools.berthing import splitother as SO

    def calls(hhe_plat, shift):
        return [Call("BTN", None, None, 36000, 36000, "4", True, True),
                Call("HHE", 36900 + shift, 36900 + shift, 36960 + shift, 36960 + shift, hhe_plat, True, True),
                Call("VIC", 39600, 39600, None, None, "15", True, True)]
    trains = {"a1": TrainVersion("1A01", "a1", "L", set(range(7)), calls("1", 0)),
              "a2": TrainVersion("1A01", "a2", "L", set(range(7)), calls("2", 120)),
              "b1": TrainVersion("2B01", "b1", "L", set(range(7)), [Call("BTN", None, None, 40000, 40000, "1", True,
                                                                         True), Call("PRP", 40300, 40300, None, None,
                                                                                     "1", True, True)])}

    def diag(key, fleet, mkey, start, end, stops=()):
        t = trains[mkey]
        return UnitDiagram(key, fleet, set(range(7)), "L", 0, [Move(t.id, mkey, t.calls[0].loc, t.calls[-1].loc,
                                                                    t.calls[0].dep, t.calls[-1].arr, [])],
                           static_loc="BTN", start=start, end=end, stops=list(stops))
    x = SimpleNamespace(trains=trains, diagrams=[diag("BI1", "377/4", "a1", "2027-05-16", "2027-09-15"),
                                                 diag("BI1", "377/4", "a2", "2027-09-16", "2027-12-11",
                                                      [(1, "BTN", ("CET",))]),
                                                 diag("BI2", "377/3", "b1", "2027-05-16", "2027-09-15")])
    main, part = DS.Span(dt.date(2027, 5, 16), dt.date(2027, 9, 15)), DS.Span(dt.date(2027, 9, 16),
                                                                              dt.date(2027, 12, 11))
    p = SCR.Parts([x], [main, part], main, NAMES)
    stations = {r[1]: r[2:] for r in SO.station_rows(p)}
    assert stations["Haywards Heath"] == [0, 0, 1, 1] and stations["Preston Park"] == [0, 1, 0, 0]
    stock = {(r[1], r[2]): r[3:] for r in SO.stock_rows(p)}
    assert stock[("Diagram-days by unit type", "377/3")] == [7, 0, -7]
    assert stock[("Stabling overnight", "Brighton")] == [14, 7, -7]
    assert stock[("Activities", "CET")] == [0, 7, 7]
    groups = {r[1]: r[2:] for r in SO.group_rows(p)}
    assert groups == {"1A": [0, 0, 1, 0, 1], "2B": [0, 1, 0, 0, 0]}          # (1A01's platform: another change)
    assert [t[0] for t in SO.sheets(p, ["groups", "stations"])] == ["Stations and platforms", "Service groups"]
    wb = openpyxl.Workbook()
    SO.calendar(wb, [main, part], main, main.start, part.end, {part.dates(): "FF7C80"})
    ws = wb["Calendar"]
    assert ws["A4"].value == dt.date(2027, 5, 10) and ws["H4"].value == "16/05"              # (Sunday 16 May)
    assert ws["H4"].fill.fgColor.rgb == "FFE2EFDA"
    sept = next(r for r in ws.iter_rows(min_row=4) if r[0].value == dt.date(2027, 9, 13))
    assert sept[4].value == "16/09" and sept[4].fill.fgColor.rgb == "FFFF7C80"
    assert sept[3].value == "15/09" and sept[3].fill.fgColor.rgb == "FFE2EFDA"


def test_audit5_one_journey_of_a_reused_headcode_taken_off_is_the_one_reported_removed():
    """Audit 5 (EN-4): runs of a headcode were paired in order, so taking off the morning 2A01 paired the morning
    with the evening run (reported rerouted) and called the evening one removed."""
    from rstools import trainchange as TC
    S = TC.Stop
    am = TC.Run("2A01", (S("BTN", None, 7 * 3600), S("VIC", 8 * 3600, None)))
    pm = TC.Run("2A01", (S("VIC", None, 19 * 3600), S("BTN", 20 * 3600, None)))
    got = [(c.what(), c.run.dep) for c in TC.changes([am, pm], [pm])]
    assert got == [("Removed", 7 * 3600)]
    assert [(c.what(), c.run.dep) for c in TC.changes([pm], [am, pm])] == [("Added", 7 * 3600)]


def test_a_renumbered_train_is_not_calls_added_and_removed_on_the_stations_tab():
    """(audit 5, EN-7) a train that only changed headcode is compared call by call, as the Train changes tab
    names it Renumbered, not counted as added and removed at every stop."""
    from types import SimpleNamespace as N

    from rstools.berthing import splitother as SO
    calls = (TC.Stop("BTN", None, 3600), TC.Stop("HHE", 4200, 4260), TC.Stop("VIC", 6000, None))
    main, part = N(label=lambda: "Main"), N(label=lambda: "Autumn")
    runs = {"Main": [TC.Run("1A01", calls)], "Autumn": [TC.Run("1A51", calls)]}
    p = N(spans=[main, part], main=main, days=lambda a, b: [0], runs=lambda s, wd: runs[s.label()],
          name=lambda loc: loc)
    assert SO.station_rows(p) == []


def test_a_crew_joining_a_minute_before_a_run_that_starts_just_after_midnight_counts():
    """A run starting at 00:00:30 did not count a crew joining at 23:59:50, inside its minute either side."""
    from rstools import trainchange as TC
    from rstools.berthing import splitcrew as SC
    run = TC.Run("1A01", (TC.Stop("BTN", None, 30, "", True), TC.Stop("VIC", 1800, None, "", True)))
    assert SC._within(86390, run) and SC._within(0, run) and SC._within(1860, run)
    assert not SC._within(1930, run) and not SC._within(86300, run)
    late = TC.Run("1A02", (TC.Stop("BTN", None, 86000, "", True), TC.Stop("VIC", 600, None, "", True)))
    assert SC._within(86390, late) and SC._within(650, late) and not SC._within(700, late)
    plain = TC.Run("1A03", (TC.Stop("BTN", None, 36000, "", True), TC.Stop("VIC", 37800, None, "", True)))
    assert SC._within(35940, plain) and SC._within(37860, plain) and not SC._within(35900, plain)
