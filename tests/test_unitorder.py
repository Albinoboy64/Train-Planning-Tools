"""The order of coupled units as they leave a berth (rstools.berthing.unitorder, stage 7b, 4.46.0): made-up XMLs."""
import os
import sys

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rstools.berthing import engine, nextday, unitorder as U  # noqa: E402
from rstools.berthing.xmlread import read_xml  # noqa: E402
from test_berthing import diagram, train, xml  # noqa: E402
from test_nextday import NO_MODEL, PLACES, dead_end, split_plan  # noqa: E402

ROAD = ("HOVEY36", "S3")


def check(path, set_ends=None, chart=None, model=NO_MODEL, buffers=()):
    return U.check([read_xml(str(path))], set_ends=set_ends or {}, places=PLACES, model=model,
                   layout=None, chart=chart or {}, buffers=buffers)


@pytest.fixture(autouse=True)
def no_chart_roads(monkeypatch):
    """Neither the built-in chart's roads nor Network Rail's track model (the made-up places are not real ones)."""
    monkeypatch.setattr(U, "chart_roads", lambda layout=None: {})
    real = U._track_ends
    monkeypatch.setattr(U, "_track_ends", lambda roads, places, model=None, buffers=None:
                        real(roads, places, NO_MODEL if model is None else model, buffers or []))


def write(path, trains, diagrams):
    path.write_text(xml(trains, diagrams))
    return path


def only(got, day=0):
    """Hove Yard's one departure on a day (the units' trains also leave Brighton, which gives no road)."""
    found = [d for d in got.departures if d.loc == "HOVEY36" and d.day == day]
    assert len(found) == 1
    return found[0]


def test_one_source_alone_does_not_confirm_the_order(plan):
    d = only(check(plan / "plan.xml"))
    assert d.status == U.NOT_CONFIRMED and d.real == []
    assert d.attune == ["BI3", "BI4"]
    assert "the trains" in d.why and "London end" in d.why


def test_the_road_reverses_units_that_stood_closed_end_first(plan):
    """BI1 (front) and BI2 come in from London on to S3, closed at the Country end: BI2 stands nearest the way out,
    so it leaves in front. Attune's notes put BI1 on BI3, the front of the train out: reversed."""
    d = only(check(plan / "plan.xml", set_ends={ROAD: "C"}))
    assert d.status == U.REVERSED
    assert d.real == ["BI4", "BI3"]
    got = check(plan / "plan.xml", set_ends={ROAD: "C"})
    assert got.roads[ROAD].confirmed_by() == "Set by you"


def test_a_swap_between_units_doing_the_same_work_says_it_is_not_flagged(tmp_path):
    trains, diagrams = dead_end()
    d = only(check(write(tmp_path / "cet.xml", trains, diagrams), set_ends={ROAD: "C"}))
    assert d.status == U.REVERSED and "same work" not in d.why                  # (BI4 has a CET BI3 has not)
    diagrams[3] = diagrams[3].replace('id="CET"', 'id=" "')
    d = only(check(write(tmp_path / "same.xml", trains, diagrams), set_ends={ROAD: "C"}))
    assert d.status == U.REVERSED and "same work all day" in d.why


def test_attunes_order_is_the_same_when_its_notes_follow_the_road(tmp_path):
    trains, diagrams = dead_end(front_note="BI4 05+00 (R)", rear_note="BI3 05+00 (F)")
    d = only(check(write(tmp_path / "p.xml", trains, diagrams), set_ends={ROAD: "C"}))
    assert d.status == U.SAME and d.real == ["BI3", "BI4"]


def test_two_sources_that_agree_confirm_the_road(plan):
    got = check(plan / "plan.xml", chart={ROAD: "C"})
    assert got.roads[ROAD].end == "C"
    assert got.roads[ROAD].confirmed_by() == "Berthing chart (LE / CE), Trains using it"
    assert only(got).status == U.REVERSED


def test_sources_that_disagree_confirm_nothing(plan):
    """The chart says the London end is closed, but every train uses it."""
    got = check(plan / "plan.xml", chart={ROAD: "L"})
    assert got.roads[ROAD].end is None
    assert got.roads[ROAD].why_not().startswith("The sources disagree on its ends")
    assert only(got).status == U.NOT_CONFIRMED


def test_the_planners_setting_wins_over_the_sources(plan):
    got = check(plan / "plan.xml", set_ends={ROAD: "C"}, chart={ROAD: "L"})
    assert got.roads[ROAD].end == "C" and only(got).status == U.REVERSED


def test_a_stay_with_no_road_is_not_confirmed_unless_the_chart_has_one(tmp_path, monkeypatch):
    trains = [train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "")]),
              train("5A02", "2", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "", "")])]
    _t, diagrams = dead_end()
    path = write(tmp_path / "p.xml", trains, diagrams)
    d = only(check(path))
    assert d.status == U.NOT_CONFIRMED and d.road == ""
    assert "more than one road" in d.why
    monkeypatch.setattr(U, "chart_roads", lambda layout=None: {"HOVEY36": "S3"})
    d = only(check(path, set_ends={ROAD: "C"}))
    assert d.road == "S3" and d.road_from_chart
    assert d.status == U.REVERSED


def test_the_order_carries_across_days_of_stabling(tmp_path):
    """BI1 and BI2 come in on Monday and stand until Wednesday's 5A02; Tuesday's other trains do not touch them."""
    mon, wed = "NNYNNNNNN", "NNNNYNNNN"
    trains = [train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S3")], days=mon),
              train("5A02", "2", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "S3", "")], days=wed),
              train("2Z99", "9", [("BRGHTN", "12:00:00", "VIC", "13:00:00", "", "")])]
    diagrams = [diagram(1, "377/4", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [1, 2])],
                        "BI3 05+00 WO (F)", days=mon),
                diagram(2, "377/4", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [1, 2])],
                        "BI4 05+00 WO (R)", days=mon),
                diagram(3, "377/4", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "5A02", "2", [3, 4])],
                        "Stabld", days=wed),
                diagram(4, "377/4", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "5A02", "2", [3, 4])],
                        "Stabld", days=wed),
                diagram(9, "377/4", [("BRGHTN", "12:00:00", "VIC", "13:00:00", "2Z99", "9", [9])], "Stabld")]
    got = check(write(tmp_path / "p.xml", trains, diagrams), set_ends={ROAD: "C"})
    assert [d.day for d in got.departures if d.loc == "HOVEY36"] == [2]
    d = only(got, 2)
    assert d.status == U.REVERSED and d.real == ["BI4", "BI3"]


def test_a_unit_from_another_road_is_not_confirmed(tmp_path):
    trains, diagrams = dead_end()
    trains[0] = train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S4")])
    d = only(check(write(tmp_path / "p.xml", trains, diagrams), set_ends={ROAD: "C", ("HOVEY36", "S4"): "C"}))
    assert d.status == U.NOT_CONFIRMED
    assert d.why.startswith("Berthed on road S4") and "not in the XML" in d.why


def test_formations_that_do_not_hold_together_are_listed(tmp_path):
    trains, diagrams = dead_end()
    diagrams[1] = diagram(2, "377/4", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [2, 1])],
                          "BI4 05+00 (R)")
    got = check(write(tmp_path / "p.xml", trains, diagrams))
    assert [(f.train, f.orders) for f in got.formations if f.day == 0] == [("5A01", ["BI1, BI2", "BI2, BI1"])]
    assert len(got.formations) == 7                                     # (every day it runs)


def test_a_turnround_kept_coupled_must_swap_when_the_train_reverses(tmp_path):
    """BI1 + BI2 run into Hove Yard and back out towards London coupled: the order must swap."""
    trains = [train("5A01", "1", [("BRGHTN", "10:00:00", "HOVEY36", "10:30:00", "", "")]),
              train("5A02", "2", [("HOVEY36", "11:00:00", "BRGHTN", "11:30:00", "", "")])]
    moves = [("BRGHTN", "10:00:00", "HOVEY36", "10:30:00", "5A01", "1", [1, 2]),
             ("HOVEY36", "11:00:00", "BRGHTN", "11:30:00", "5A02", "2", [1, 2])]
    diagrams = [diagram(1, "377/4", moves, "Stabld"), diagram(2, "377/4", moves, "Stabld")]
    got = check(write(tmp_path / "p.xml", trains, diagrams))
    assert len(got.formations) == 7
    assert got.formations[0].why.startswith("The train reverses here, but Attune keeps the order")
    moves[1] = ("HOVEY36", "11:00:00", "BRGHTN", "11:30:00", "5A02", "2", [2, 1])
    diagrams = [diagram(1, "377/4", moves, "Stabld"), diagram(2, "377/4", moves, "Stabld")]
    assert check(write(tmp_path / "q.xml", trains, diagrams)).formations == []


def test_the_track_model_and_its_buffer_stop_confirm_a_road():
    """A TPS track for S3 whose far end (from London) is a buffer stop, with one in the network model there too."""
    from types import SimpleNamespace
    from rstools.network.tps import Chain, Mark, Track
    marks = (Mark(0, 530000.0, 151000.0, 0, 0), Mark(500, 530000.0, 150000.0, 0, 0))
    model = SimpleNamespace(tracks={"HOVEY36": [Track("S3", "", 0, 1, 0, 0, (1, 2))]},
                            chains=[Chain((1, 2), (0.0, 500.0), 0, 0.0, 0.0, marks), Chain((1, 3), (0.0,), 0, 0, 0)])
    places = nextday.Places({"HOVEY36": (530000.0, 150000.0)})
    got = U._track_ends({ROAD}, places, model, [(530000.0, 149990.0)])
    assert got[ROAD] == ("C", "C")
    got = U._track_ends({ROAD}, places, model, [])
    assert got[ROAD] == ("C", None)


def test_the_next_day_list_has_the_unit_order_sheets(plan):
    nextday.save_ends({ROAD: "C"})
    r = engine.next_day_list([str(plan / "plan.xml")], str(plan), next_day="berths")
    wb = openpyxl.load_workbook(r.chart)
    assert wb.sheetnames[3:6] == ["Unit order", "Formations to check", "Roads to confirm"]
    ws = wb["Unit order"]
    head = next(i for i in range(1, 10) if ws.cell(i, 1).value == "Day")
    at = next(i for i in range(head + 1, ws.max_row + 1) if ws.cell(i, 3).value == "HOVEY36")
    row = [c.value for c in ws[at]]
    assert row[:4] == ["Monday", "Hove Yard Sidings 3-6", "HOVEY36", "S3"]
    assert row[8:11] == ["BI3, BI4", "BI4, BI3", "Reversed"]
    assert ws.cell(at, 1).fill.fgColor.rgb.endswith("F4CCCC")
    brighton = [c.value for c in ws[head + 1]]
    assert brighton[2] == "BRGHTN" and brighton[10] == "Not confirmed"         # (no road given there)
    summary = {ws2[0].value: ws2[1].value for ws2 in wb["Summary"].iter_rows()}
    assert summary["Unit order (departures of two or more units)"] == "Same 0, Reversed 7, Other 0, Not confirmed 7"
    assert any("7 trains leave a berth with their units in another order" in w for w in r.warnings)


def test_a_road_not_confirmed_is_listed_for_the_planner(plan):
    r = engine.next_day_list([str(plan / "plan.xml")], str(plan), next_day="berths")
    wb = openpyxl.load_workbook(r.chart)
    ws = wb["Roads to confirm"]
    rows = [[c.value for c in row] for row in ws.iter_rows()]
    hit = next(row for row in rows if row[1] == "HOVEY36")
    assert hit[2] == "S3" and hit[3] == 7                  # (a departure each day)
    assert hit[7] == "They all use the London end"
    assert not hit[9]                                       # (no place known for the made-up siding)
    ws = wb["Unit order"]
    filled = [c for row in ws.iter_rows() for c in row if c.value == "Not confirmed"]
    assert filled and filled[0].fill.fgColor.rgb.endswith(U.GREY)


def test_each_date_split_gets_its_own_rows(plan):
    (plan / "split.xml").write_text(split_plan())
    r = engine.next_day_list([str(plan / "split.xml")], str(plan), next_day="berths", split_dates=True)
    ws = openpyxl.load_workbook(r.chart)["Unit order"]
    head = next(i for i in range(1, 10) if ws.cell(i, 1).value in ("Date split", "Day"))
    assert ws.cell(head, 1).value == "Date split"
