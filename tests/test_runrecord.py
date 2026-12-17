"""The two-year running record (rstools/livefeed/runrecord.py): GTR's trains only, a day added once it has ended,
cancellations with their reason, read back as Live's own kept reports, older than two years let go, and its size
for Settings."""
from __future__ import annotations

import calendar
import datetime as dt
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
def test_audit5_the_days_held_are_not_unpacked_each_minute(tmp_path, monkeypatch):
    """Audit 5 (LM-2): every call unpacked every month file only to list the days held, and two slow calls could
    run at once."""
    live, store = str(tmp_path / "live"), str(tmp_path / "hsp")
    for k in range(2):
        model.keep(_moves(), live, days=10 ** 4, today=BASE + k * 86400 + 7200)
    assert runrecord.add_ended_days(live, store, today=BASE + 3 * 86400) == ["2026-12-10", "2026-12-11"]
    read = []
    real = runrecord._read_month
    monkeypatch.setattr(runrecord, "_read_month", lambda path: read.append(path) or real(path))
    assert runrecord.add_ended_days(live, store, today=BASE + 3 * 86400 + 60) == []
    assert runrecord.days_held(store) == {"2026-12-10", "2026-12-11"} and read == []
    with runrecord._BUSY:                                           # (a call still at work: the next does nothing)
        model.keep(_moves(), live, days=10 ** 4, today=BASE + 2 * 86400 + 7200)
        assert runrecord.add_ended_days(live, store, today=BASE + 3 * 86400 + 120) == []
    assert runrecord.add_ended_days(live, store, today=BASE + 3 * 86400 + 180) == ["2026-12-12"]


def test_audit5_a_cancellation_is_filed_under_the_trains_own_day(tmp_path):
    """Audit 5 (CAL-4, LM-3): a cancellation made the evening before was filed under the day it was made."""
    store = str(tmp_path / "hsp")
    evening = calendar.timegm((2026, 12, 14, 21, 30, 0))
    after = calendar.timegm((2026, 6, 1, 23, 30, 0))                 # 00:30 BST on Tuesday 2 June
    runrecord.add_cancels([Cancel("872C11MZ15", "2C11", "88", "BRGHTN", evening, "ON CALL", "TG"),
                           Cancel("872C13MZ02", "2C13", "88", "BRGHTN", after, "AT ORIGIN", "TG"),
                           Cancel("872C15MZ31", "2C15", "88", "BRGHTN", evening + 86400 * 17, "ON CALL", "TG")],
                          store)
    assert sorted(os.listdir(store)) == ["cancelled-2026-06-02.jsonl", "cancelled-2026-12-15.jsonl",
                                         "cancelled-2026-12-31.jsonl"]
    assert runrecord.train_day("872C11MZ1X", dt.date(2026, 12, 14)) == dt.date(2026, 12, 14)



def test_audit5_a_month_over_the_size_limit_is_not_unpacked(tmp_path, monkeypatch):
    """RW-11: a month file (one a restored backup could plant) is read only up to RUN_RECORD_MAX_BYTES."""
    import gzip
    import json
    from rstools import limits
    path = str(tmp_path / "running-2026-12.json.gz")
    with gzip.open(path, "wt", encoding="utf-8") as fh:
        json.dump({"version": runrecord.VERSION, "days": {"2026-12-01": {"x" * 200: ["1A01", [], None]}}}, fh)
    assert runrecord._read_month(path)["days"]
    monkeypatch.setattr(limits, "_cache", {**limits.DEFAULTS, "RUN_RECORD_MAX_BYTES": 100})
    assert runrecord._read_month(path) == {"version": runrecord.VERSION, "days": {}}


BAD_GZ = b"\x1f\x8b\x08\x00\x00\x00\x00\x00\x00\xff\x07" + b"\x00" * 8     # a deflate block of the reserved type


def _month(store, body: bytes) -> None:
    import gzip
    os.makedirs(store, exist_ok=True)
    with open(os.path.join(store, "running-2026-12.json.gz"), "wb") as fh:
        fh.write(body if body[:2] == b"\x1f\x8b" else gzip.compress(body, mtime=0))


def test_audit5_fuzz_a_damaged_month_file_reads_as_empty(tmp_path):
    """Audit 5 fuzz, runrecord: a corrupt deflate block (zlib.error) and JSON nested too deeply read as nothing."""
    for k, body in enumerate((BAD_GZ, b'{"version":1,"days":' + b"[" * 200_000 + b"]" * 200_000 + b"}")):
        store = str(tmp_path / f"hsp{k}")
        _month(store, body)
        assert runrecord.days_held(store) == set()
        assert runrecord.movements([DAY], store) == []
        assert runrecord.cancellations([DAY], store) == []


def test_audit5_fuzz_wrong_typed_values_in_a_month_file_are_skipped(tmp_path):
    """Audit 5 fuzz, runrecord: a day, train, point or cancellation of the wrong type is skipped, never raised."""
    import json
    store = str(tmp_path / "hsp")
    good = ["1A23", [["BRGHTN", "d", 3600, 3660, 1], ["HYWRDSH", "a", 0, 0], [7, "a", 0, 0, 0],
                     ["THBDGS", "a", "0", 0, 0], ["GTWK", ["a"], 0, 0, 0], ["ECROYDN", "a", None, 1e999, None]],
            ["AT ORIGIN", "MA", "BRGHTN"]]
    _month(store, json.dumps({"version": 1, "days": {
        DAY: {"871A23MZ10": good, "T2": 5, "T3": ["2A12", 5, None], "T4": ["2A12", [], 5], "T5": ["2A12", [None]],
              "T6": ["2A12", [[1, 2]], [1, 2, 3]]},
        "2026-12-11": 5}}).encode())
    got = runrecord.movements([DAY, "2026-12-11"], store)
    assert [(m.tiploc, m.actual, m.planned, m.late) for m in got] == [("BRGHTN", BASE + 3660, BASE + 3600, 1)]
    assert runrecord.cancellations([DAY, "2026-12-11"], store) == [
        (DAY, "871A23MZ10", "1A23", "AT ORIGIN", "MA", "BRGHTN", 3600), (DAY, "T6", "2A12", "1", "2", "3", None)]


def test_audit5_fuzz_a_damaged_waiting_cancellation_is_skipped(tmp_path):
    """Audit 5 fuzz, runrecord: a cancelled-*.jsonl line whose train ID is not text (unhashable) is skipped."""
    import json
    store = str(tmp_path / "hsp")
    os.makedirs(store)
    line = {"train_id": {}, "headcode": "", "toc": "88", "tiploc": "", "when": 0, "how": "", "reason": ""}
    with open(os.path.join(store, f"cancelled-{DAY}.jsonl"), "w", encoding="utf-8") as fh:
        fh.write(json.dumps(line) + "\n" + "[" * 200_000 + "]" * 200_000 + "\n")
        fh.write(json.dumps(dict(line, train_id="872C11MZ10", headcode="2C11", how="ON CALL")) + "\n")
    assert runrecord.cancellations([DAY], store) == [(DAY, "872C11MZ10", "2C11", "ON CALL", "", "", None)]


def test_audit5_a_damaged_month_is_kept_aside_not_written_over(tmp_path):
    """Audit 5 fuzz, runrecord: a month that could not be read was written over by the next day added, so its days
    were lost; it is copied aside first, under a name the record never reads as a month."""
    live, store = str(tmp_path / "live"), str(tmp_path / "hsp")
    _month(store, BAD_GZ)
    model.keep(_moves(), live, today=BASE + 7200)
    assert runrecord.add_ended_days(live, store, today=BASE + 86400 + 60) == [DAY]
    kept = os.path.join(store, "running-2026-12.json (damaged).gz")
    import pathlib
    assert pathlib.Path(kept).read_bytes() == BAD_GZ
    assert runrecord.days_held(store) == {DAY}                                     # (the copy is not read)
