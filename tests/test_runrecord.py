"""The two-year running record (rstools/livefeed/runrecord.py): GTR's trains only, a day added once it has ended,
cancellations with their reason, read back as Live's own kept reports, older than two years let go, and its size
for Settings."""
from __future__ import annotations

import calendar
import os
import time

from rstools.livefeed import model, runrecord
from rstools.livefeed.model import Cancel, Movement

DAY = "2026-12-10"
BASE = calendar.timegm(time.strptime(DAY, "%Y-%m-%d"))


def _moves():
    return [Movement("871A23MZ10", "1A23", "BRGHTN", "87001", "departure", BASE + 3660, BASE + 3600, 1, "4", "88"),
            Movement("871A23MZ10", "1A23", "HYWRDSH", "87101", "arrival", BASE + 5400, BASE + 5280, 2, "", "88"),
            Movement("522B45MX10", "2B45", "WATRLMN", "52001", "departure", BASE + 4000, BASE + 4000, 0, "", "25")]


def test_ended_days_are_added_for_gtr_only_and_read_back(tmp_path):
    live, store = str(tmp_path / "live"), str(tmp_path / "hsp")
    model.keep(_moves(), live, today=BASE + 7200)
    assert runrecord.add_cancels([Cancel("872C11MZ10", "2C11", "88", "BRGHTN", BASE + 600, "AT ORIGIN", "MA"),
                                  Cancel("523D22MX10", "3D22", "25", "WATRLMN", BASE + 600, "ON CALL", "")],
                                 store) == 1
    assert runrecord.add_ended_days(live, store, today=BASE + 7200) == []          # (the day has not ended)
    assert runrecord.add_ended_days(live, store, today=BASE + 86400 + 60) == [DAY]
    assert runrecord.add_ended_days(live, store, today=BASE + 86400 + 120) == []   # (added once)
    assert not os.path.exists(os.path.join(store, f"cancelled-{DAY}.jsonl"))
    data = runrecord._read_month(os.path.join(store, "running-2026-12.json.gz"))
    trains = data["days"][DAY]
    assert sorted(trains) == ["871A23MZ10", "872C11MZ10"]                      # (GTR's only)
    assert trains["872C11MZ10"] == ["2C11", [], ["AT ORIGIN", "MA", "BRGHTN"]]
    got = runrecord.movements([DAY], store)
    assert [(m.tiploc, m.event, m.actual, m.planned, m.late) for m in got] == [
        ("BRGHTN", "departure", BASE + 3660, BASE + 3600, 1), ("HYWRDSH", "arrival", BASE + 5400, BASE + 5280, 2)]
    assert runrecord.movements([DAY], store, wanted=lambda m: m.event == "arrival")[0].tiploc == "HYWRDSH"


def test_a_few_days_a_call_and_two_years_kept(tmp_path):
    live, store = str(tmp_path / "live"), str(tmp_path / "hsp")
    for k in range(3):
        model.keep(_moves(), live, days=10 ** 4, today=BASE + k * 86400 + 7200)
    later = BASE + 5 * 86400
    assert runrecord.add_ended_days(live, store, today=later) == ["2026-12-10", "2026-12-11"]
    assert runrecord.add_ended_days(live, store, today=later) == ["2026-12-12"]
    assert runrecord.days_held(store) == {"2026-12-10", "2026-12-11", "2026-12-12"}
    total, first = runrecord.size(store)
    assert total > 0 and first == "2026-12"
    assert runrecord.in_words(store).endswith("kept for two years (in the folder with HSP's answers).")
    assert "December 2026" in runrecord.in_words(store)
    runrecord.add_ended_days(live, store, today=BASE + (runrecord.KEEP_DAYS + 1) * 86400 + 7200)
    assert "2026-12-10" not in runrecord.days_held(store) and "2026-12-12" in runrecord.days_held(store)
    runrecord.add_ended_days(live, store, today=BASE + (runrecord.KEEP_DAYS + 40) * 86400)
    assert runrecord.size(store) == (0, "")
    assert runrecord.in_words(store).startswith("Nothing kept yet")


def test_the_cancellation_and_operator_are_kept_from_trust():
    live = model.LiveState()
    live._trust({"msg_type": "0003"}, {"train_id": "871A23MZ10", "loc_stanox": "87001", "toc_id": "88",
                                       "actual_timestamp": str((BASE + 60) * 1000), "event_type": "DEPARTURE",
                                       "planned_timestamp": str(BASE * 1000), "timetable_variation": "1",
                                       "variation_status": "LATE"})
    assert live.take_movements()[0].toc == "88"
    live._trust({"msg_type": "0002"}, {"train_id": "871A23MZ10", "loc_stanox": "87001", "toc_id": "88",
                                       "canx_timestamp": str((BASE + 90) * 1000), "canx_type": "AT ORIGIN",
                                       "canx_reason_code": "MA"})
    cancel = live.take_cancels()
    assert [(c.headcode, c.toc, c.how, c.reason) for c in cancel] == [("1A23", "88", "AT ORIGIN", "MA")]
    assert live.take_cancels() == []
