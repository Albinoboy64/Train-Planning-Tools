"""The crew prints checked against the timetable (rstools/crewcheck.py), on made-up prints and XMLs: trains no driver's
turn works, trains timed differently and trains that are not in the timetable."""
import datetime as dt
import os
import sys

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import test_berthing as B
import test_robust as tr
from rstools import checkall
from rstools import crewcheck as K
from rstools.ttset import TimetableSet
from test_crew_prints import RELIEF, SNGX_HEAD, docx, row

DAILY, SX = B.ALL, tr.WEEKDAYS


def turn(number, lines, days="Daily", grade="DVR", plan="LTP", first="13/12/2026", last="15/05/2027"):
    """A turn as TRENT prints it; lines: (activity, place, arrival, departure, train)."""
    head, *rest = [("377", act, where, arr, dep, hc) for act, where, arr, dep, hc in lines]
    out = [row(9, f"{plan}  BTN    {number}"), row(10, grade), row(13, "On", "00.01"), row(13, "Off", "23.59", *head)]
    out += [row(15, *cells) for cells in rest]
    return out + [row(13, "Days", days), row(13, "From", first), row(13, "To", last), row(7, "Routes", "BBR010")]


def made(folder, trains, turns, diagrams=None, name="plan.xml", prints="crew.docx"):
    """The XML and the crew print, with each train on a diagram of its own unless `diagrams` says."""
    path = os.path.join(str(folder), name)
    if diagrams is None:
        diagrams = [B.diagram(n, "377/4", [(legs[0][0], legs[0][1], legs[-1][2], legs[-1][3], hc + "BS", str(n), [])],
                              "Stabld", days=days) for n, (hc, legs, days) in enumerate(trains, 1)]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(B.xml([B.train(hc + "BS", str(n), legs, days) for n, (hc, legs, days) in enumerate(trains, 1)],
                       diagrams))
    return path, [docx(os.path.join(str(folder), prints), SNGX_HEAD + sum(turns, []))]


def go(folder, trains, turns, **kw):
    xml, prints = made(folder, trains, turns, **kw)
    return K.run(xml, prints, str(folder))


def leg(a, dep, b, arr):
    return a, dep + ":00", b, arr + ":00", "1", "1"


UP = ("1A01", [leg("BRGHTN", "09:00", "VICTRIC", "10:00")], DAILY)
DOWN = ("1B01", [leg("VICTRIC", "10:10", "BRGHTN", "11:10")], DAILY)
BOTH = turn(1, [("", "Brighton", "", "09.00", "1A01"), ("", "Victoria", "10.00", "10.10", "1B01"),
                ("RA", "Brighton", "11.10", "", "")])


def test_a_sound_timetable_has_nothing_to_list(tmp_path):
    done = go(tmp_path, [UP, DOWN], [BOTH])
    assert done.result.count == 0 and done.result.trains == 2 and done.warnings == []
    assert done.summary == ("Every train has a turn, and every train in the crew prints is in the timetable at the "
                            "same times.")
    wb = openpyxl.load_workbook(done.path)
    assert wb.sheetnames == ["Summary", "No Turn", "Empty, No Turn", "Timed Differently", "Not in Timetable", "Notes"]
    assert [ws["A4"].value for ws in wb.worksheets[1:5]] == ["None identified"] * 4


def test_what_is_wrong_is_listed_once_with_its_dates_and_turns(tmp_path):
    """The print has 1B01 three minutes late and 1C01, which the timetable has not; nobody works 1A03 or 5A03."""
    more = [("1A03", [leg("BRGHTN", "12:00", "VICTRIC", "13:00")], SX),
            ("5A03", [leg("VICTRIC", "13:10", "BRGHTN", "14:10")], SX)]
    work = turn(1, [("", "Brighton", "", "09.00", "1A01"), ("", "Victoria", "10.00", "10.13", "1B01"),
                    ("", "Brighton", "11.10", "11.30", "1C01"), ("RA", "Victoria", "12.30", "", "")])
    done = go(tmp_path, [UP, DOWN, *more], [work])
    res = done.result
    assert [r.train for r in res.no_turn] == ["1A03"] and [r.train for r in res.empties] == ["5A03"]
    assert {d.weekday() for d in res.no_turn[0].dates} == {0, 1, 2, 3, 4} and len(res.no_turn[0].dates) == 110
    assert K.timed_rows(res.timed) == [["1B01", "Every day", "13/12/2026 to 15/05/2027 (154 dates)", "Victoria",
                                        "10:13", "10:10", 3.0, "BTN 1 (DVR)"]]
    assert [(r.train, r.what, r.where) for r in res.missing] == [("1C01", K.OTHER_TIME, "Brighton")]
    assert done.summary == ("1 train with no turn, 1 empty train with no turn, 1 time different from the timetable, "
                            "1 crew print train not in the timetable.")


def test_a_train_after_midnight_belongs_to_the_turn_of_the_day_before(tmp_path):
    """The turn's 24:10 is the XML's 00:10 the next day; on the first date it may be a turn's of the day before."""
    late = ("1B99", [leg("VICTRIC", "00:10", "BRGHTN", "01:10")], DAILY)
    work = turn(1, [("", "Brighton", "", "09.00", "1A01"), ("", "Victoria", "10.00", "10.10", "1B01"),
                    ("", "Brighton", "11.10", "22.50", "1A95"), ("", "Victoria", "23.50", "00.10", "1B99"),
                    ("RA", "Brighton", "01.10", "", "")])
    up = ("1A95", [leg("BRGHTN", "22:50", "VICTRIC", "23:50")], DAILY)
    assert go(tmp_path, [UP, DOWN, up, late], [work]).result.count == 0


def test_an_stp_turn_takes_its_ltp_turns_dates(tmp_path):
    """The LTP turn does not cover the STP one's day, and the STP one leaves 1B01 out."""
    short = turn(1, [("", "Brighton", "", "09.00", "1A01"), ("RA", "Victoria", "10.00", "", "")], plan="STP",
                 first="01/02/2027", last="01/02/2027")
    res = go(tmp_path, [UP, DOWN], [BOTH, short]).result
    assert [(r.train, r.dates) for r in res.no_turn] == [("1B01", {dt.date(2027, 2, 1)})]


@pytest.mark.parametrize("lines", [
    [("PASS", "Brighton", "", "14.00", "1A05"), ("RA", "Victoria", "15.00", "", "")],               # travels
    [("DTCS", "Brighton", "13.50", "13.55", "1A05"), ("RA", "Brighton", "14.10", "", "")],          # sees it away
    [("DTCS", "Victoria", "15.00", "15.06", "1A05"), ("RA", "Clapham", "15.30", "", "")]])          # puts it away
def test_travelling_seeing_away_and_putting_away_are_not_working(tmp_path, lines):
    """The train has no turn, and its times there are not compared."""
    train = ("1A05", [leg("BRGHTN", "14:00", "VICTRIC", "15:00")], DAILY)
    res = go(tmp_path, [UP, DOWN, train], [BOTH, turn(2, lines)]).result
    assert [r.train for r in res.no_turn] == ["1A05"]
    assert not res.timed and not res.missing


def test_lines_mostly_worked_by_other_crews_are_listed_by_route(tmp_path):
    """One of three trains between Redhill and Tonbridge has a turn: the other two are counted, not listed."""
    more = [(f"2A{n:02d}", [leg("REDHILL", f"{n:02d}:00", "TONBDG", f"{n:02d}:30")], DAILY) for n in (13, 15, 17)]
    own = turn(2, [("", "Redhill", "", "13.00", "2A13"), ("RA", "Tonbridge", "13.30", "", "")])
    done = go(tmp_path, [UP, DOWN, *more], [BOTH, own])
    assert done.result.count == 0
    assert [r[:3] for r in done.result.others] == [("REDHILL", "TONBDG", 2)]
    assert "Other Crews' Lines" in openpyxl.load_workbook(done.path).sheetnames


def test_maint_diagrams_and_other_operators_are_counted_and_left_out(tmp_path):
    trains = [UP, DOWN, ("5M01", [leg("BRGHTN", "12:00", "VICTRIC", "13:00")], DAILY),
              ("9T01", [leg("BRGHTN", "14:00", "VICTRIC", "15:00")], DAILY)]
    fleets = (("377/4", "BI"), ("377/4", "BI"), ("MAINT", "BI"), ("700/1", "TB"))
    diagrams = [B.diagram(n, fleet, [(*legs[0][:4], hc + "BS", str(n), [])], "Stabld", days=days, depot=depot)
                for n, ((hc, legs, days), (fleet, depot)) in enumerate(zip(trains, fleets), 1)]
    res = go(tmp_path, trains, [BOTH], diagrams=diagrams).result
    assert (res.count, res.maint, res.other_trains) == (0, 1, 1)
    said = " ".join(K.notes(res))
    assert "1 train worked only by MAINT diagrams was not checked" in said and "1 train of other operators'" in said


def test_without_drivers_prints_only_the_times_are_checked(tmp_path):
    done = go(tmp_path, [UP, DOWN], [turn(1, [("", "Brighton", "", "09.02", "1A01"),
                                              ("", "Victoria", "10.00", "10.10", "1B01"),
                                              ("RA", "Brighton", "11.10", "", "")], grade="CNDR")])
    assert not done.result.no_turn and [r.plan for r in done.result.timed] == [9 * 3600]
    assert done.warnings == [K.notes(done.result)[2]] and "needs the drivers' prints" in done.warnings[0]
    assert "No Turn" not in openpyxl.load_workbook(done.path).sheetnames


def test_the_wrong_prints_and_dates_are_said(tmp_path):
    xml, _prints = made(tmp_path, [UP, DOWN], [BOTH])
    other = docx(tmp_path / "other.docx", SNGX_HEAD + turn(1, [("", "Townville", "", "06.30", "9Z01"),
                                                               ("RA", "Bigcity", "07.10", "", "")]))
    with pytest.raises(K.CrewCheckError, match="hardly any of the trains"):
        K.run(xml, [other], str(tmp_path))
    old = docx(tmp_path / "old.docx", SNGX_HEAD + turn(1, [("", "Brighton", "", "09.00", "1A01"),
                                                           ("RA", "Victoria", "10.00", "", "")],
                                                       first="01/06/2026", last="01/07/2026"))
    with pytest.raises(K.CrewCheckError, match="different dates"):
        K.run(xml, [old], str(tmp_path))
    with pytest.raises(K.CrewCheckError, match="Choose the TRENT crew prints"):
        K.run(xml, [], str(tmp_path))
    both = K.run(xml, [str(tmp_path / "crew.docx"), other], str(tmp_path))
    assert both.result.count == 0 and both.warnings == ["Not checked, as the XML has hardly any of its trains: "
                                                        "other.docx."]


def test_check_everything_makes_the_same_report(tmp_path):
    """Off until it is ticked; run on the smoke list's own files."""
    tr.write_plan(str(tmp_path), "new.xml", back_1b01=492, back_1b03=492)
    prints = docx(tmp_path / "crew-relief.docx", RELIEF)
    tset = TimetableSet("May 27", xmls=[str(tmp_path / "new.xml")], crew_prints=[prints])
    assert "crew-prints" not in checkall.chosen(tset)
    os.makedirs(tmp_path / "out")
    got = checkall.run(tset, None, str(tmp_path / "out"), keys=["crew-prints"])
    (o,) = got.outcomes
    assert (o.check, o.state, os.path.basename(o.path)) == (
        "Crew print check", checkall.DONE, "Crew prints against the timetable \u2013 new.xlsx")
    assert o.look == "4 items to look at." and o.found == ("2 trains with no turn, 2 times different from the "
                                                           "timetable.")
