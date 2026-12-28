"""Trains passing speed restrictions (rstools.restrictions, 5.0.56), on the made-up crowding plan (Mondays to Fridays:
1A01 and 1A03 Brighton to Haywards Heath and London Victoria, 1B01 and 1B03 back without a stop) and made-up
restrictions on the real line between them."""
import datetime as dt
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import TrainPlanningTools as app
import test_crowding as C
from rstools import restrictions as R
from rstools.livefeed.tsr import Restriction, Restrictions
from types import SimpleNamespace as NS


def _at(day):
    return dt.datetime.fromisoformat(day + "T12:00").timestamp()


def _row(ref, start, end, line="Up Main", way="up", since="2026-11-01", until="", route="Kent and Sussex"):
    return Restriction(ref, route, ref, start, end, line, way, 50, 40, _at(since), _at(until) if until else None,
                       "Track - Other")


ROWS = [_row("T1", "Burgess Hill", "Wivelsfield"), _row("T1", "Burgess Hill", "Wivelsfield"),
        _row("T2", "Wivelsfield", "Burgess Hill", "Down Main", "down"),
        _row("T3", "Burgess Hill", "Three Bridges"), _row("T4", "Burgess Hill", "Burgess Hill"),
        _row("T5", "Made-up Jn", "Brighton"), _row("T6", "Brighton", "Haywards Heath", until="2026-11-30"),
        _row("T7", "Brighton", "Haywards Heath", "Up Brighton Fast")]


def write_held(folder, rows=ROWS):
    held = Restrictions()
    held.by_route = {"Kent and Sussex": list(rows), "Scotland": [_row("T9", "Perth", "Dundee", route="Scotland")]}
    held.received = {"Kent and Sussex": _at("2026-12-11"), "Scotland": _at("2026-12-11")}
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "tsr.json")
    held.save(path)
    return path


def make_smoke(folder):
    """The smoke list's restrictions, for the crowding run's plan."""
    write_held(os.path.join(folder, "slow"))


def _survey(tmp_path):
    held = Restrictions()
    held.load(write_held(str(tmp_path / "slow")))
    return R.survey(C.write_plan(str(tmp_path)), held, _at("2026-12-12"))


def test_the_trains_that_pass_each_restriction_are_listed(tmp_path):
    rep = _survey(tmp_path)
    got = {m.restriction.reference: m for m in rep.matched}
    names = {ref: [(t.route.headcode, t.cover, t.line) for t in m.trains] for ref, m in got.items()}
    # neither train is timed at Burgess Hill or Wivelsfield: the route's mileage finds them
    assert names["T1"] == [("1A01", R.ALL, ""), ("1A03", R.ALL, "")] and names["T4"] == names["T1"]
    assert names["T2"] == []                                                # (up trains, a down restriction)
    assert names["T3"] == [("1A01", R.PART, ""), ("1A03", R.PART, "")]      # (its other end is past Haywards Heath)
    assert [n[:2] for n in names["T7"]] == [("1A01", R.ALL), ("1A03", R.ALL)] and all(n[2] for n in names["T7"])
    assert len(rep.matched) == 5 and rep.outside == 1 and rep.elsewhere == ["Scotland"]
    assert [m.restriction.reference for m in rep.unmatched] == ["T5"] and "Made-up Jn" in rep.unmatched[0].why
    assert got["T1"].a_day(range(5)) == 2 and got["T1"].a_day([5]) == 0
    assert got["T1"].trains[0].route.points[got["T1"].trains[0].at].loc == "BRGHTN"


def test_the_workbook_says_the_time_lost_is_not_given(tmp_path, monkeypatch, capsys):
    import openpyxl
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    xml, held = C.write_plan(str(tmp_path)), write_held(str(tmp_path / "slow"))
    app.main(["speed-restrictions", "--xml", xml, "--restrictions", held, "--out", str(tmp_path), "--name", "r"])
    assert "2 trains of 6 pass 4 speed restrictions. 1 restriction could not be matched" in capsys.readouterr().out
    wb = openpyxl.load_workbook(tmp_path / "r.xlsx")
    assert tuple(wb.sheetnames) == R.TABS
    assert R.NO_TIME in wb[R.TABS[0]]["A2"].value and wb[R.TABS[4]]["A3"].value == R.NO_TIME
    rows = [[c.value for c in row] for row in wb[R.TABS[2]].iter_rows(min_row=4)]
    assert rows[0][:6] == ["1A01BS", "Mon-Fri", "Brighton", "07:00", "London Victoria", 4] or rows[0][5] == 4
    left = {row[1].value: row[11].value for row in wb[R.TABS[3]].iter_rows(min_row=4)}
    assert left["T2"] == "No train in this timetable passes it." and "T5" in left


def test_none_held_is_said(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    with pytest.raises(SystemExit) as stopped:
        app.main(["speed-restrictions", "--xml", C.write_plan(str(tmp_path)), "--out", str(tmp_path)])
    assert stopped.value.code == 1 and "No speed restrictions are held on this PC yet" in capsys.readouterr().out


def test_runs_that_do_not_follow_on_are_not_joined():
    """A train that leaves a route and comes back to it further on does not cover what is between."""
    miles = {"A": {"X": 1.0}, "B": {"X": 2.0}, "C": {"Y": 5.0}, "D": {"X": 6.0}, "E": {"X": 7.0}}
    where = NS(on=lambda tip, reach=0: miles[tip])
    route = NS(points=[NS(loc=x, gap=False) for x in "ABCDE"])
    runs = R.runs_of(route, where)
    assert runs == {"X": [(1.0, 2.0, 0), (6.0, 7.0, 3)]}
    assert R._covers(runs["X"], 3.0, 5.0) is None and R._covers(runs["X"], 1.0, 2.0) == (True, 0)
    assert R._covers(runs["X"], 2.0, 1.0) is None                           # (the other way)
    assert R._covers(runs["X"], 1.5, 5.0) == (False, 0)


def test_days_in_force_and_line_names():
    first, last = dt.date(2026, 12, 13), dt.date(2027, 5, 15)
    r = _row("T", "A", "B", since="2026-12-19", until="2026-12-20")
    assert R.dates_in_force(r, first, last) == {5, 6}
    assert R.dates_in_force(_row("T", "A", "B", until="2026-12-01"), first, last) == set()
    assert [R._kinds(x) for x in ("Down Brighton/Victoria Fast", "Slow Reversible", "Up Fast and Slow", "Up Main")] \
        == ["Fast", "Slow", "", ""]
    assert json.dumps(R.TABS)


def test_a_file_or_folder_of_the_planners_own_with_nothing_in_it_is_named(tmp_path):
    """Their own restrictions file that cannot be read, or own recordings folder with none, is said as that: not as
    nothing being held on this PC yet, which Live trains would mend (5.0.74)."""
    import pytest

    from rstools import restrictions as R
    from rstools.livefeed import waits
    bad = tmp_path / "week_file.json"
    bad.write_text("not json", encoding="utf-8")
    with pytest.raises(R.RestrictionsError, match="could be read from week file"):
        R.held_here(str(bad))
    empty = tmp_path / "td-recordings"
    empty.mkdir()
    with pytest.raises(waits.WaitsError, match="were found in that folder"):
        waits.run(str(tmp_path / "plan.xml"), str(tmp_path), folder=str(empty))


def _mile(ref, start, end, m1, m2, way="up"):
    r = _row(ref, start, end, "Up Main" if way == "up" else "Down Main", way)
    r.miles_from, r.miles_to = m1, m2
    return r


def test_a_restriction_whose_mileages_are_held_is_matched_over_the_restriction_itself(tmp_path):
    """(28 Dec 2026, the owner; mileages invented) By its two location names a restriction took every train over
    any of the stretch between them. With its mileages it takes the trains over the restriction itself: all of
    one short of Haywards Heath, none of one beyond it, and one given at a single location where routes meet."""
    rows = [_mile("M1", "Burgess Hill", "Three Bridges", 39.5, 39.0),
            _mile("M2", "Burgess Hill", "Three Bridges", 36.0, 35.5),
            _mile("M3", "Brighton", "Brighton", 45.0, 45.0),
            _mile("M4", "Burgess Hill", "Wivelsfield", 41.0, 41.25),        # (its mileages the other way round)
            _mile("M5", "Brighton", "Brighton", 45.0, 45.5, "down"),
            _mile("M6", "Burgess Hill", "Wivelsfield", 12.0, 12.5),         # (no route there has these mileages)
            _row("M7", "Burgess Hill", "Three Bridges")]
    held = Restrictions()
    held.load(write_held(str(tmp_path / "slow"), rows))
    rep = R.survey(C.write_plan(str(tmp_path)), held, _at("2026-12-12"))
    got = {m.restriction.reference: m for m in rep.matched}
    names = {ref: [(t.route.headcode, t.cover) for t in m.trains] for ref, m in got.items()}
    up = [("1A01", R.ALL), ("1A03", R.ALL)]
    assert names["M1"] == up and names["M3"] == up and names["M4"] == up
    assert names["M5"] == []                             # (a down restriction: the up trains are not on it)
    assert names["M2"] == [] and rep.unmatched == []
    assert names["M6"] == up and names["M7"] == [("1A01", R.PART), ("1A03", R.PART)]    # (by their names, as before)
    assert [got[k].elr for k in ("M1", "M2", "M3", "M4", "M5", "M6", "M7")] == ["VTB3"] * 5 + ["", ""]
    main = {row[1]: row for row in R.sheets(rep)[0][2]}
    heads = R.sheets(rep)[0][1]
    at = heads.index("Mileage From")
    assert heads[at:at + 3] == ["Mileage From", "Mileage To", "Matched by"]
    assert main["M4"][at:at + 3] == ["41 m 00 ch", "41 m 20 ch", "Mileage (VTB3)"]
    assert main["M7"][at:at + 3] == ["", "", "Location names"]
    assert len(R.sheets(rep)[0][3]) == len(heads)


def test_the_mileages_in_a_comment_are_used_where_the_feed_sent_none(tmp_path):
    """(5.0.76, the owner; mileages and comments invented) The two mileages a comment gives match the trains as
    the feed's own would, and the workbook says where they are from. A comment about boards changes nothing."""
    noted = _row("N1", "Burgess Hill", "Three Bridges")
    noted.comments = "50 MPH TSR REQUIRED 39M 40CH - 39M 0CH, 1100, VTB3 DUE TO TRACK CONDITION."
    beyond = _row("N2", "Burgess Hill", "Three Bridges")
    beyond.comments = "TSR REQUIRED 36M 0CH TO 35M 40CH"
    boards = _row("N3", "Burgess Hill", "Three Bridges")
    boards.comments = "The warning board at 39 miles 40 chains applies to trains crossing to the Up Main."
    held = Restrictions()
    held.load(write_held(str(tmp_path / "slow"), [noted, beyond, boards, _row("N4", "Brighton", "Brighton")]))
    rep = R.survey(C.write_plan(str(tmp_path)), held, _at("2026-12-12"))
    got = {m.restriction.reference: m for m in rep.matched}
    names = {ref: [(t.route.headcode, t.cover) for t in m.trains] for ref, m in got.items()}
    assert names["N1"] == [("1A01", R.ALL), ("1A03", R.ALL)] and names["N2"] == []
    assert names["N3"] == [("1A01", R.PART), ("1A03", R.PART)]
    assert (got["N1"].elr, got["N2"].elr, got["N3"].elr) == ("VTB3", "VTB3", "")
    sheets = R.sheets(rep)
    main = {row[1]: row for row in sheets[0][2]}
    at = sheets[0][1].index("Mileage From")
    assert main["N1"][at:at + 3] == ["39 m 40 ch", "39 m 00 ch", "Mileage (VTB3), from the comment"]
    assert main["N3"][at:at + 3] == ["", "", "Location names"]


def test_mileages_whose_way_cannot_be_told_are_not_used():
    where = NS(on=lambda tip, reach=150.0: {"ZZ1": 10.0} if tip == "A" else {"ZZ1": 10.05},
               up_falls=lambda elr: None, reaches=lambda elr, lo, hi: hi < 40)
    r = _mile("M8", "A", "B", 10.0, 10.5)
    assert R.by_mileage(r, "A", "B", where, {}) is None                  # (no Up known, its ends too near to order)
    assert R.by_mileage(r, "A", "B", where, {"ZZ1": False}) == ("ZZ1", 10.0, 10.5, (1,))
    r.direction = "both"
    assert R.by_mileage(r, "A", "B", where, {}) == ("ZZ1", 10.0, 10.5, (1, -1))
    r.miles_to = 45.0
    assert R.by_mileage(r, "A", "B", where, {}) is None                  # (too far apart to be one restriction)
    assert R.miles_text(None) == "" and R.miles_text(12.5) == "12 m 40 ch" and R.miles_text(0.999) == "1 m 00 ch"


def test_the_most_a_train_would_lose_to_a_restriction():
    """Half a mile at 20 mph on a 60 mph line: 60 s more to run the half mile, and about 27 s slowing and getting
    back to speed. Nothing where a speed is not held, or the restriction is no slower than the line; a restriction
    at one mileage costs only the slowing and speeding up (5.0.81)."""
    from rstools.restrictions import time_lost
    assert time_lost(0.5, 20, 60) == pytest.approx(90.0 - 30.0 + 26.8, abs=0.2)
    assert time_lost(0.0, 20, 60) == pytest.approx(26.8, abs=0.2)
    assert time_lost(0.5, None, 60) is None and time_lost(0.5, 20, 0) is None
    assert time_lost(0.5, 60, 60) is None and time_lost(0.5, 75, 60) is None
    assert time_lost(1.0, 20, 60) > time_lost(0.5, 20, 60) > time_lost(0.5, 40, 60)
