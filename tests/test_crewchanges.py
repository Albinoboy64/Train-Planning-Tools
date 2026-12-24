"""Timetable changes for crew (rstools/crewchanges.py, splitcrew.TwoParts): the date splits report's crew checks run
between two whole timetables, on the change summary's made-up timetables (tests/test_changesummary.py) and made-up
crew prints.

Turn BTN 101 works 1A01 from Brighton to Three Bridges and then 1A05 from Three Bridges, with 14 minutes between;
turn TBD 201 works 1A09. In the new timetable 1A01 and 1A05 run 2 minutes later from Three Bridges (so
BTN 101 signs off later), and 1A09 is given class
387 units, which depot TBD's turns use on no train in the old one."""
import os
import sys

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rstools import crewchanges as CC
from rstools.berthing import splitcrew as SC
import test_changesummary as T

WORK = [
    {"Print": "p DVR", "Depot": "BTN", "Turn": "101", "Days": "SX", "Train": "1A01", "Joins": "BTN",
     "Joins TIPLOC": "BTN", "Joins at": "06:00", "Leaves": "TBD", "Leaves TIPLOC": "TBD", "Leaves at": "06:25"},
    {"Print": "p DVR", "Depot": "BTN", "Turn": "101", "Days": "SX", "Train": "1A05", "Joins": "TBD",
     "Joins TIPLOC": "TBD", "Joins at": "08:25", "Leaves": "VIC", "Leaves TIPLOC": "VIC", "Leaves at": "09:05"},
    {"Print": "p DVR", "Depot": "TBD", "Turn": "201", "Days": "SX", "Train": "1A09", "Joins": "BTN",
     "Joins TIPLOC": "BTN", "Joins at": "10:00", "Leaves": "VIC", "Leaves TIPLOC": "VIC", "Leaves at": "11:05"},
]


def two(new_fleet=""):
    old, new = T.timetables()
    if new_fleet:
        for d in new.diagrams:
            if d.key in ("BI6", "BI7"):
                d.fleet = new_fleet
    return SC.TwoParts([old], T.SPAN, [new], T.SPAN, T.name)


def test_two_timetables_with_the_same_dates_are_still_two_sides():
    p = two()
    assert p.spans[0] is p.main and p.spans[1] is p.new and p.new != p.main
    assert p.new.label() == "New timetable"
    hcs = {r.headcode for r in p.rows(p.new)}
    assert {"1A01", "1A03", "1A05", "2H20", "2H22"} <= hcs
    assert p.rows(p.main) == []


def test_the_turns_rules_and_unit_types_of_a_changed_timetable():
    crew = SC.Crew({"TBD"}, list(WORK))
    p = two("387/2")
    turns = SC.turn_rows(p, crew)
    assert {(r[1], r[5]) for r in turns} >= {("1A01", "BTN"), ("1A05", "BTN")}
    rules = SC.rule_rows(p, crew)
    assert rules == [["New timetable", "BTN 101 SX (DVR)", "1A05", "Mon–Fri", "signs off 2 min later"]]
    classes = SC.class_rows(p, crew)
    assert [r[1:] for r in classes] == [["1A09", "Mon–Fri", "387/2", "377/4", "TBD"]]
    splits = SC.splits_rows(p, crew)
    assert splits[0][0] == "New timetable" and splits[0][1] >= 1          # 1A01 retimed at Three Bridges


def test_the_depot_tab_counts_each_tab_s_rows():
    rows = CC.depot_rows([["New", "1A01", "SX", "Retimed", "BTN 101 SX (DVR), BTN 102 SX (DVR)", "BTN"]],
                         [["New", "BTN 101 SX (DVR)", "1A01", "SX", "connection cut"]],
                         [["New", "1A03", "SX", "Lewes", "TBD"]],
                         [["New", "1A09", "SX", "387/2", "377/4", "TBD"]])
    assert rows == [["BTN", 2, 1, 1, None, None], ["TBD", None, None, None, 1, 1]]


def test_the_workbook_needs_the_crew_prints(tmp_path, monkeypatch):
    monkeypatch.setattr(SC, "load_crew", lambda where=None: SC.Crew())
    with pytest.raises(CC.CrewChangesError, match="Read crew prints"):
        CC.run(["old.xml"], ["new.xml"], str(tmp_path))


def test_the_workbook_is_written_by_depot_first(tmp_path, monkeypatch):
    from rstools import changesummary as CS
    old, new = T.timetables()
    for d in new.diagrams:
        if d.key in ("BI6", "BI7"):
            d.fleet = "387/2"
    sides = {"old.xml": CS._Side([old], T.SPAN, [T.SPAN]), "new.xml": CS._Side([new], T.SPAN, [T.SPAN])}
    monkeypatch.setattr(CS, "side", lambda paths, ops, log: sides[paths[0]])
    monkeypatch.setattr(SC, "load_crew", lambda where=None: SC.Crew({"TBD"}, list(WORK)))
    monkeypatch.setattr("rstools.splitcause.names_for", lambda xmls: T.name)
    done = CC.run(["old.xml"], ["new.xml"], str(tmp_path))
    assert os.path.basename(done.path) == "Crew changes – old to new.xlsx"
    wb = openpyxl.load_workbook(done.path)
    assert wb.sheetnames == ["Summary", "By Depot", "Crew Turns", "Crew Rules", "Route Knowledge", "Unit Types",
                             "What Splits", "Unit Starts and Finishes"]
    assert "worked by 2 depots" in done.summary and "1 train on a new unit type" in done.summary
    again = CC.run(["old.xml"], ["new.xml"], str(tmp_path))
    assert again.path != done.path                                      # never over the first


def test_audit5_a_turn_joining_past_30_00_is_listed_only_for_the_run_it_joins():
    """A late turn's times run on past 24:00: 31:10 is 07:10. Read as unknown, it was listed against every 1A01
    that day (40 cells in the date splits report on real files had a turn too many)."""
    from rstools.trainchange import Run, Stop
    crew = SC.Crew(work=[{"Print": "p DVR", "Depot": "BTN", "Turn": "101", "Days": "SX", "Train": "1A01",
                          "Joins at": "31:10"}])
    morning = Run("1A01", (Stop("BTN", None, 7 * 3600 + 600), Stop("VIC", 8 * 3600, None)))
    evening = Run("1A01", (Stop("BTN", None, 19 * 3600), Stop("VIC", 20 * 3600, None)))
    assert len(SC.turns_of(crew, "1A01", [0], morning)) == 1
    assert SC.turns_of(crew, "1A01", [0], evening) == []


def test_crw9_a_turn_with_a_choice_of_work_signs_off_after_either():
    """BTN 101 works 1A01 or else 1A05: each is its last train, and there is no connection between them."""
    work = [dict(WORK[0], Choice="1 A"), dict(WORK[1], Choice="1 B"), WORK[2]]
    rules = SC.rule_rows(two(), SC.Crew({"TBD"}, work))
    assert {(r[2], r[4]) for r in rules} >= {("1A05", "signs off 2 min later")}
    assert not [r for r in rules if "connection" in r[4]]
    late = dict(WORK[1], **{"Joins at": "06:26"})
    one = [r[4] for r in SC.rule_rows(two(), SC.Crew({"TBD"}, [WORK[0], late]))]
    either = [r[4] for r in SC.rule_rows(two(), SC.Crew({"TBD"}, [dict(WORK[0], Choice="1 A"),
                                                                  dict(late, Choice="1 B")]))]
    assert any("connection" in x for x in one) and not any("connection" in x for x in either)
    after = [r[4] for r in SC.rule_rows(two(), SC.Crew({"TBD"}, [
        WORK[0], dict(late, Choice="1 A"), dict(late, Train="1Z99", Choice="1 B")])) if r[2] == "1A01"]
    assert after == [r for r in one if "connection" in r][:1]           # (both choices follow it: said once)


def test_the_turns_that_do_other_work_with_a_changed_train_are_marked():
    """Attaching and assisting always; detaching, berthing, disposing and immobilising when asked for."""
    other = {"Print": "p DVR", "Depot": "PRD", "Days": "SX", "Train": "1A01", "Joins": "BTN", "Joins at": "06:00"}
    work = [dict(WORK[0], Choice="1 A")] + [dict(other, Turn=str(n), Prep=code) for n, code in enumerate(
        ("AP", "ASST", "DP*", "BRTS", "DISP", "IMM", "PPTC"), 1)]

    def listed(crew):
        return next(r for r in SC.turn_rows(two(), crew) if r[1] == "1A01")[4]
    few = ["BTN 101 SX (DVR, one of a choice)", "PRD 1 SX (DVR, attaches)", "PRD 2 SX (DVR, assists)",
           "PRD 7 SX (DVR, prep)"]
    four = ["PRD 3 SX (DVR, detaches)", "PRD 4 SX (DVR, berths and secures)", "PRD 5 SX (DVR, disposes)",
            "PRD 6 SX (DVR, immobilises)"]
    assert sorted(listed(SC.Crew({"TBD"}, work)).split("), ")) == sorted(", ".join(few).split("), "))
    every = SC.Crew({"TBD"}, work, put_away=True)
    assert all(x in listed(every) for x in few + four)
    assert "immobilises" in SC.marks_note(every) and "immobilises" not in SC.marks_note(SC.Crew())
    assert SC.rule_rows(two(), every) == SC.rule_rows(two(), SC.Crew({"TBD"}, work[:1]))


def test_a_mark_after_a_turn_is_not_counted_as_a_depot():
    """'PRD 3 SX (DVR, prep)' was split at its comma, and By Depot had a row for a depot called 'prep)'."""
    rows = CC.depot_rows([["New", "1A01", "SX", "retimed", "BTN 1 SX (DVR), PRD 3 SX (DVR, prep)", ""]], [], [], [])
    assert [r[0] for r in rows] == ["BTN", "PRD"]
