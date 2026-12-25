"""Crew cancellations by turn (rstools/crewcancels.py) and the running record's cancellations
(runrecord.cancellations), on a made-up record:

- Monday 14/12/2026: 2C11 (booked 06:00 from Brighton) cancelled at its origin for a driver (TG); 1A01 (07:00) cut
  short on its way for a conductor (TH); 2C13 cancelled for a fault (MA), not a crew reason.
- Tuesday 15/12/2026, not yet added to the record: 2C11 cancelled on call for rostering (TI), its start not known.

Turn BTN 101 works 2C11 at 06:00 on weekdays and BTN 205 another 2C11 at 18:00; VIC 300 works 1A01."""
import calendar
import datetime as dt
import os
import sys
import time

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import crewcancels as CC
from rstools.livefeed import runrecord
from rstools.livefeed.model import Cancel

MON, TUE = dt.date(2026, 12, 14), dt.date(2026, 12, 15)
WORK = [{"Print": "SNGX DVR", "Depot": "BTN", "Turn": "101", "Days": "SX", "Train": "2C11", "Joins at": "06:00"},
        {"Print": "SNGX DVR", "Depot": "BTN", "Turn": "205", "Days": "SX", "Train": "2C11", "Joins at": "18:00"},
        {"Print": "SNGX OBS", "Depot": "VIC", "Turn": "300", "Days": "SX", "Train": "1A01", "Joins at": "07:00"}]


@pytest.fixture
def record(tmp_path):
    return make_record(tmp_path)


def make_record(tmp_path):
    where = str(tmp_path / "record")
    runrecord._write_month(os.path.join(where, "running-2026-12.json.gz"), {"version": 1, "days": {"2026-12-14": {
        "872C11MZ14": ["2C11", [], ["AT ORIGIN", "TG", "BRGHTN"]],
        "871A01MZ14": ["1A01", [["BRGHTN", "d", 25200, 25260, 1], ["HYWRDSH", "a", 26100, 26400, 5]],
                       ["EN ROUTE", "TH", "HYWRDSH"]],
        "872C13MZ14": ["2C13", [], ["AT ORIGIN", "MA", "BRGHTN"]],
        "871A03MZ14": ["1A03", [["BRGHTN", "d", 25680, 25680, 0]], None]}}})
    base = calendar.timegm(time.strptime("2026-12-15", "%Y-%m-%d"))
    runrecord.add_cancels([Cancel("872C11MZ15", "2C11", "88", "BRGHTN", base + 3600, "ON CALL", "TI")], where)
    return where


def test_the_record_gives_its_cancellations_and_those_waiting(record):
    got = runrecord.cancellations(["2026-12-14", "2026-12-15"], record)
    assert [(g[0], g[2], g[3], g[4], g[6]) for g in got] == [
        ("2026-12-14", "1A01", "EN ROUTE", "TH", 25200), ("2026-12-14", "2C11", "AT ORIGIN", "TG", None),
        ("2026-12-14", "2C13", "AT ORIGIN", "MA", None), ("2026-12-15", "2C11", "ON CALL", "TI", None)]


def test_crew_cancellations_are_traced_to_their_turns(record):
    found = CC.read((MON, TUE), range(7), WORK, record)
    assert [(f.headcode, f.code) for f in found] == [("1A01", "TH"), ("2C11", "TG"), ("2C11", "TI")]
    a01 = found[0]
    assert (a01.turns, a01.depots, a01.matched) == (["VIC 300 SX (OBS)"], ["VIC"], "Headcode, day and time")
    c11 = found[1]                                          # (no booked start: both 2C11 turns)
    assert c11.turns == ["BTN 101 SX (DVR)", "BTN 205 SX (DVR)"] and c11.matched.startswith("Headcode and day only")
    found[1].start = 6 * 3600                               # with its start, only the 06:00 turn
    CC.trace(found[1], WORK)
    assert found[1].turns == ["BTN 101 SX (DVR)"]
    CC.trace(found[1], WORK + [{**WORK[0], "Depot": "LWS", "Prep": "PP"}])      # one that only prepares it: marked,
    assert found[1].turns == ["BTN 101 SX (DVR)", "LWS 101 SX (DVR, prep)"]     # and not counted by depot
    assert found[1].depots == ["BTN"]


def test_the_workbook_by_turn_depot_and_hour(record, tmp_path, monkeypatch):
    from rstools.crew import compendium
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    compendium.save({"crew_work": WORK}, str(tmp_path / "data" / "crew_rules"))
    done = CC.run((MON, TUE), str(tmp_path), record=record)
    assert os.path.basename(done.path) == "Crew cancellations – 14-12-2026 to 15-12-2026.xlsx"
    assert done.summary == "3 crew cancellations, 2 before the train ran; 3 turns traced."
    wb = openpyxl.load_workbook(done.path)
    assert wb.sheetnames == ["Summary", "By Turn", "By Depot", "By Day and Hour", "Every Cancellation", "Notes"]
    by_depot = [[c.value for c in r] for r in wb["By Depot"].iter_rows() if r[0].value in ("BTN", "VIC")]
    assert by_depot == [["BTN", 2, 2, 1, None, 1, None, 2], ["VIC", 1, 1, None, 1, None, None, None]]


def test_bad_dates_and_no_record(tmp_path, monkeypatch):
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    with pytest.raises(CC.CrewCancelsError, match="wrong way round"):
        CC.run((TUE, MON), str(tmp_path))
    done = CC.run((MON, TUE), str(tmp_path), record=str(tmp_path / "none"))
    assert done.summary == "No train was cancelled for a crew reason in the record on those dates."
def test_audit5_summer_cancellations_are_dated_and_timed_in_bst(tmp_path):
    """Audit 5 (CAL-2): booked starts, dates and weekdays were UTC's, an hour out in summer."""
    from rstools.livefeed import model
    from rstools.livefeed.model import Movement
    live, rec = str(tmp_path / "live"), str(tmp_path / "rec")
    t = calendar.timegm((2026, 6, 2, 7, 0, 0)) - 3600                  # 1A01 07:00 BST, Tuesday 2 June
    u = calendar.timegm((2026, 6, 2, 0, 20, 0)) - 3600                 # 2C11 00:20 BST (23:20 UTC on Monday)
    model.keep([Movement("871A01MZ02", "1A01", "BRGHTN", "1", "departure", t + 60, t, 1, "", "88")], live,
               today=t + 60)
    model.keep([Movement("872C11MZ02", "2C11", "BRGHTN", "1", "departure", u + 60, u, 1, "", "88")], live,
               today=u + 60)
    runrecord.add_cancels([Cancel("871A01MZ02", "1A01", "88", "HYWRDSH", t + 900, "EN ROUTE", "TH"),
                           Cancel("872C11MZ02", "2C11", "88", "HYWRDSH", u + 900, "EN ROUTE", "TG")], rec)
    runrecord.add_ended_days(live, rec, today=t + 3 * 86400, most=5)
    work = [{"Print": "X DVR", "Depot": "BTN", "Turn": "101", "Days": "SX", "Train": "1A01", "Joins at": "07:00"},
            {"Print": "X DVR", "Depot": "BTN", "Turn": "201", "Days": "TO", "Train": "2C11", "Joins at": "00:20"},
            {"Print": "X DVR", "Depot": "BTN", "Turn": "301", "Days": "MO", "Train": "2C11", "Joins at": "23:20"}]
    found = CC.read((dt.date(2026, 6, 1), dt.date(2026, 6, 3)), range(7), work, rec)
    assert sorted((f.date, f.headcode, CC._clock(f.start), f.turns) for f in found) == [
        (dt.date(2026, 6, 2), "1A01", "07:00", ["BTN 101 SX (DVR)"]),
        (dt.date(2026, 6, 2), "2C11", "00:20", ["BTN 201 TO (DVR)"])]
    assert [f.headcode for f in CC.read((dt.date(2026, 6, 1),) * 2, range(7), work, rec)] == []


def test_audit5_a_cancellation_made_the_evening_before_is_on_the_trains_day(tmp_path):
    """Audit 5 (CAL-4, LM-3): a cancellation made the evening before was listed and traced on that evening's day,
    in new record files and in those written before the fix."""
    rec = str(tmp_path / "rec")
    evening = calendar.timegm((2026, 12, 14, 21, 30, 0))
    runrecord.add_cancels([Cancel("872C11MZ15", "2C11", "88", "BRGHTN", evening, "ON CALL", "TG")], rec)
    old = str(tmp_path / "old")
    os.makedirs(old)
    with open(os.path.join(old, "cancelled-2026-12-14.jsonl"), "w", encoding="utf-8") as fh:
        fh.write('{"train_id":"872C11MZ15","headcode":"2C11","toc":"88","tiploc":"BRGHTN","when":%d,'
                 '"how":"ON CALL","reason":"TG"}\n' % evening)
    work = [{"Print": "X DVR", "Depot": "BTN", "Turn": "101", "Days": "TO", "Train": "2C11", "Joins at": "06:00"},
            {"Print": "X DVR", "Depot": "BTN", "Turn": "201", "Days": "MO", "Train": "2C11", "Joins at": "06:00"}]
    for where in (rec, old):
        assert CC.read((MON, MON), range(7), work, where) == []
        found = CC.read((TUE, TUE), range(7), work, where)
        assert [(f.date, f.turns) for f in found] == [(TUE, ["BTN 101 TO (DVR)"])]


def test_audit5_a_turn_s_times_past_30_00_still_match_on_the_clock(record):
    """BTN 410 joins 2C11 at 30:00, which is 06:00 the next morning: it is matched by time like any other turn,
    and a turn joining another 2C11 at 30:00 is not matched to the one at 18:00."""
    work = WORK + [{"Print": "SNGX DVR", "Depot": "BTN", "Turn": "410", "Days": "SX", "Train": "2C11",
                    "Joins at": "30:00"}]
    found = CC.read((MON, MON), range(7), work, record)
    c11 = next(f for f in found if f.headcode == "2C11")
    c11.start = 6 * 3600
    CC.trace(c11, work)
    assert c11.turns == ["BTN 101 SX (DVR)", "BTN 410 SX (DVR)"]
    c11.start = 18 * 3600
    CC.trace(c11, work)
    assert c11.turns == ["BTN 205 SX (DVR)"]


def test_audit5_a_turn_joining_a_minute_before_the_booked_start_works_it(record):
    """TIM-10: the minute's allowance never applied."""
    found = CC.read((MON, TUE), range(7), WORK, record)[1]
    found.start = 6 * 3600 + 60
    CC.trace(found, WORK)
    assert found.turns == ["BTN 101 SX (DVR)"] and found.matched == "Headcode, day and time"


def test_a_turn_that_only_assists_with_a_train_is_not_the_one_working_it():
    from rstools.crew.reliefs import without_help
    assert without_help([WORK[0], dict(WORK[0], Prep="ASST"), dict(WORK[0], Prep="PP")]) == [
        WORK[0], dict(WORK[0], Prep="PP")]
