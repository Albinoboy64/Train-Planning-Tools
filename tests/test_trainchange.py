"""The train comparison (rstools.trainchange) on made-up trains and diagrams."""
import datetime as dt
import os
import sys
from types import SimpleNamespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import datesplit as DS  # noqa: E402
from rstools import trainchange as TC  # noqa: E402
from rstools.berthing.xmlread import Move, TrainVersion, UnitDiagram  # noqa: E402
from rstools.stationbook import Call  # noqa: E402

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
