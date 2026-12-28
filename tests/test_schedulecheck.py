"""An Attune XML against Network Rail's own timetable (rstools.schedulecheck, features plan phase 8), with a made-up
XML and SCHEDULE file: what differs is listed once, what does not is counted, and the report says which day it
compared and how many trains had something to compare with."""
import datetime as dt
import gzip
import json
import os

import openpyxl
import pytest

from rstools import schedulecheck as C
from rstools.sidebyside.model import ADDED, CHANGED, REMOVED, SAME
from test_berthing import WEEKDAYS, train, xml as plan

WED = dt.date(2027, 5, 19)
MADE = dt.date(2027, 5, 11)
START, END = "2027-05-16", "2027-12-11"


def _hm(text):
    return text.replace(":", "")[:4] + ("H" if text.endswith(":30") else "")


def schedule(uid, head, calls, operator="SN", stp="P", days="1111100", start=START, end=END, category="OO"):
    """One SCHEDULE line. calls: (TIPLOC, arrival, departure, platform), or (TIPLOC, passing time)."""
    locs = []
    for i, c in enumerate(calls):
        kind = "LO" if i == 0 else "LT" if i == len(calls) - 1 else "LI"
        loc = {"location_type": kind, "tiploc_code": c[0]}
        if len(c) == 2:
            loc["pass"] = _hm(c[1])
        else:
            loc.update({k: _hm(v) for k, v in (("arrival", c[1]), ("departure", c[2])) if v}, platform=c[3])
        locs.append(loc)
    return {"JsonScheduleV1": {"CIF_train_uid": uid, "CIF_stp_indicator": stp, "schedule_start_date": start,
                               "schedule_end_date": end, "schedule_days_runs": days, "transaction_type": "Create",
                               "atoc_code": None if stp == "C" else operator,
                               "schedule_segment": {} if stp == "C" else {
                                   "signalling_id": head, "CIF_train_category": category,
                                   "schedule_location": locs}}}


def up(dep="07:00:00", plat="4", via="07:15:00"):
    return [("BRGHTN", "", dep, plat), ("HYWRDSH", via), ("VICTRIC", "08:00:00", "", "15")]


SCHEDULES = [
    schedule("A00001", "1A01", up()),
    schedule("A00002", "1A03", up("07:30:00", "4", "07:46:00")[:2] + [("VICTRIC", "08:30:00", "", "15")]),
    schedule("A00003", "2D10", [("HYWRDSH", "", "09:00:00", "2"), ("LEWES", "09:20:00", "", "2")]),
    schedule("A00004", "1B07", [("VICTRIC", "", "10:00:00", "15"), ("BRGHTN", "11:00:00", "", "4")]),
    schedule("A00005", "5X01", [("BRGHTN", "", "05:00:00", "4"), ("HOVE", "05:05:00", "", "1")]),
    schedule("A00005", "", [], stp="C", start="2027-05-19", end="2027-05-19"),
    schedule("A00001", "1A01", up(plat="5"), stp="O", start="2027-05-19", end="2027-05-19"),
    schedule("A00006", "0B00", up("07:01:00"), category="BR"),                        # a bus
    schedule("A00007", "9T01", up("07:02:00"), "TL"),                                 # another operator's
    schedule("A00008", "1S01", up("07:03:00"), "SR"),                                 # not GTR's
    schedule("A00009", "1A09", up("07:04:00"), days="0000011"),                       # weekends only
]


def write_schedule(path, schedules=SCHEDULES, made=MADE):
    head = {"JsonTimetableV1": {"classification": "public",
                                "timestamp": int(dt.datetime(made.year, made.month, made.day, 12,
                                                             tzinfo=dt.timezone.utc).timestamp())}}
    with open(path, "wb") as raw, gzip.GzipFile("", "wb", fileobj=raw, mtime=0) as fh:
        for obj in [head, {"TiplocV1": {"tiploc_code": "BRGHTN"}}, *schedules]:
            fh.write(json.dumps(obj, separators=(",", ":")).encode() + b"\n")
    return str(path)


def write_xml(path, more=()):
    trains = [
        train("1A01BS", "1", [("BRGHTN", "07:00:00", "HYWRDSH", "07:15:00", "4", ""),
                              ("HYWRDSH", "07:15:00", "VICTRIC", "08:00:00", "", "15")], WEEKDAYS),
        train("1A03BS", "2", [("BRGHTN", "07:30:00", "HYWRDSH", "07:45:00", "4", ""),
                              ("HYWRDSH", "07:45:00", "VICTRIC", "08:30:00", "", "15")], WEEKDAYS),
        train("2D10BS", "3", [("HYWRDSH", "09:00:00", "LEWES", "09:20:00", "2", "1")], WEEKDAYS),
        train("1B05BS", "4", [("VICTRIC", "10:00:00", "BRGHTN", "11:00:00", "15", "4")], WEEKDAYS),
        train("2C99BS", "5", [("BRGHTN", "12:00:00", "LEWES", "12:15:00", "8", "3")], WEEKDAYS), *more]
    with open(path, "w", encoding="utf-8") as fh:
        text = plan(trains, [], start=START, end=END)
        for passing in ("07:15:00", "07:45:00"):                   # (both pass Haywards Heath)
            text = text.replace(f'arr="{passing}"', f'arrStopType="P" arr="{passing}"')
        fh.write(text)
    return str(path)


def make_smoke(folder):
    write_xml(os.path.join(folder, "nrcheck.xml"))
    write_schedule(os.path.join(folder, "nrcheck.json.gz"))


@pytest.fixture
def files(tmp_path):
    return write_xml(tmp_path / "plan.xml"), write_schedule(tmp_path / "nr.json.gz")


def found(res):
    return {e.headcode: e.kinds for e in res.differing}


def test_what_differs_is_listed_and_the_rest_counted(files):
    xml, nr = files
    res = C.survey([xml], nr, WED)
    assert found(res) == {"1A03": [C.TIMES], "2D10": [C.PLATFORMS], "1B05": [C.HEADCODE], "2C99": [C.NOT_NR],
                          "5X01": [C.NOT_XML]}
    assert (res.xml_trains, res.compared, res.nr_trains) == (5, 4, 5)
    assert (res.operators, res.left_out) == (["SN"], ["TL"])
    calls = {(e.headcode, r.loc): (r.what, r.xml, r.nr) for e in res.differing for r in e.calls}
    assert calls == {("1A03", "HYWRDSH"): ("Passes", "07:45", "07:46"), ("2D10", "LEWES"): ("Platform", "1", "2")}
    assert C.summary(res) == (
        "Wednesday 19/05/2027: 4 of the XML's 5 trains had a schedule in Network Rail's timetable to compare with. "
        "1 XML train not in Network Rail's timetable, 1 Network Rail train not in the XML, 3 trains differ.")
    said = " ".join(C.notes(res))
    assert "dated 11/05/2027" in said and "Thameslink" in said and "Short-notice (VSTP)" in said


def test_short_term_changes_are_taken_in_only_when_asked_for(files):
    """The date's overlay and cancellation: 1A01 at another platform, and 5X01 cancelled."""
    xml, nr = files
    long, short = C.survey([xml], nr, WED), C.survey([xml], nr, WED, short=True)
    assert "1A01" not in found(long) and "5X01" in found(long)
    assert found(short)["1A01"] == [C.PLATFORMS] and "5X01" not in found(short)
    e = next(e for e in short.differing if e.headcode == "1A01")
    assert e.notes == ["A short-term (STP) schedule in Network Rail's timetable."]
    assert "Brighton platform 4 in the XML, 5 in Network Rail's" in C.note_of(e, short.name)
    thursday = C.survey([xml], nr, WED + dt.timedelta(days=1), short=True)
    assert "1A01" not in found(thursday) and "5X01" in found(thursday)


def test_a_train_cancelled_by_an_stp_is_said_to_be(tmp_path):
    xml = write_xml(tmp_path / "plan.xml")
    gone = schedule("A00003", "", [], stp="C", start="2027-05-19", end="2027-05-19")
    nr = write_schedule(tmp_path / "nr.json.gz", [*SCHEDULES, gone])
    e = next(e for e in C.survey([xml], nr, WED, short=True).differing if e.headcode == "2D10")
    assert e.kinds == [C.NOT_NR] and e.notes == [
        "Cancelled by a short-term (STP) change in Network Rail's timetable."]


def test_the_xmls_own_stp_trains_are_said_or_compared(tmp_path):
    stp = train("2D10BS", "9", [("HYWRDSH", "09:05:00", "LEWES", "09:25:00", "2", "2")], WEEKDAYS, plan="S")
    xml, nr = write_xml(tmp_path / "plan.xml", [stp]), write_schedule(tmp_path / "nr.json.gz")
    res = C.survey([xml], nr, WED)
    assert res.stp_in_xml == 1 and any(n.startswith("1 STP train of the XML") for n in C.notes(res))
    assert found(res)["2D10"] == [C.PLATFORMS]
    assert found(C.survey([xml], nr, WED, short=True))["2D10"] == [C.TIMES]


def test_a_difference_at_a_place_gone_through_twice_is_found():
    """trainchange looks at a place's first call only; the second is found from the calls themselves."""
    from rstools.trainchange import Run, Stop
    def way(second):
        return Run("5A01", (Stop("A", None, 0), Stop("B", 60, 60, "", False), Stop("C", 120, 180),
                            Stop("B", second, second, "", False), Stop("D", 400, None)))
    (e,) = C.match([way(240)], [way(270)])
    assert e.kinds == [C.TIMES] and [(r.loc, r.what, r.xml, r.nr) for r in e.calls] == [
        ("B", "Passes", "00:04", "00:04\u00bd")]
    assert e.notes == ["Its times differ at a location it goes through twice."]


def test_a_run_of_renumbered_trains_is_not_paired_by_headcode():
    from rstools.trainchange import Run, Stop
    def runs(*heads):
        return [Run(h, (Stop("A", None, 1800 * n), Stop("B", 1800 * n + 600, None))) for n, h in enumerate(heads)]
    got = C.match(runs("1P71", "1P73", "1P75"), runs("1P73", "1P75", "1P77"))
    assert [(e.headcode, e.kinds, e.nr.headcode if e.nr else "") for e in got] == [
        ("1P71", [C.HEADCODE], "1P73"), ("1P73", [C.HEADCODE], "1P75"), ("1P75", [C.HEADCODE], "1P77")]


def test_a_train_sent_another_way_has_a_row_where_only_one_goes():
    from rstools.trainchange import Run, Stop
    a = Run("1A01", (Stop("A", None, 0), Stop("B", 60, 60, "", False), Stop("D", 400, None)))
    b = Run("1A01", (Stop("A", None, 0), Stop("C", 90, 120), Stop("D", 400, None)))
    (e,) = C.match([a], [b])
    assert e.kinds == [C.ROUTE] and [(r.loc, r.xml, r.nr) for r in e.calls] == [
        ("B", "Passes 00:01", C.OFF_ROUTE), ("C", C.OFF_ROUTE, "Stops 00:02")]


def test_no_date_takes_the_first_wednesday_both_cover(files, tmp_path):
    xml, nr = files
    res = C.survey([xml], nr)
    assert res.day == WED and any("first Wednesday both cover" in n for n in C.notes(res))
    later = write_schedule(tmp_path / "later.json.gz", made=dt.date(2027, 6, 3))
    assert C.survey([xml], later).day == dt.date(2027, 6, 9)


@pytest.mark.parametrize("day, why", [
    (dt.date(2027, 5, 10), "has nothing for earlier dates"),
    (dt.date(2027, 5, 22), "has no LTP trains on Sat 22/05/2027"),
])
def test_a_date_that_cannot_be_compared_is_refused(files, day, why):
    xml, nr = files
    with pytest.raises(C.ScheduleCheckError, match=why):
        C.survey([xml], nr, day)


def test_a_file_that_cannot_answer_never_reads_as_no_differences(files, tmp_path):
    xml, _nr = files
    none = write_schedule(tmp_path / "none.json.gz", [SCHEDULES[7]])
    with pytest.raises(C.ScheduleCheckError, match="has no GTR trains"):
        C.survey([xml], none, WED)
    other = write_schedule(tmp_path / "other.json.gz", [SCHEDULES[8]])
    with pytest.raises(C.ScheduleCheckError, match="not the same timetable"):
        C.survey([xml], other, WED)
    cut = tmp_path / "cut.json.gz"
    cut.write_bytes((tmp_path / "nr.json.gz").read_bytes()[:-40])
    with pytest.raises(C.ScheduleCheckError, match="cannot be read"):
        C.survey([xml], str(cut), WED)


def test_the_file_live_keeps_is_used_when_none_is_given(files, tmp_path, monkeypatch):
    from rstools.livefeed import schedule as S
    xml, _nr = files
    monkeypatch.setattr(S, "store_dir", lambda: str(tmp_path / "kept"))
    with pytest.raises(C.ScheduleCheckError, match="Turn on Live trains once"):
        C.survey([xml])
    os.makedirs(tmp_path / "kept")
    write_schedule(S.full_path())
    assert C.survey([xml], day=WED).compared == 4


def test_the_workbook_and_side_by_side_say_the_same(files, tmp_path):
    from rstools.sidebyside.adapters import compute
    xml, nr = files
    out = tmp_path / "out"
    out.mkdir()
    res = C.run([xml], str(out), nr, WED)
    assert os.path.basename(res.path) == (
        "Attune XML against Network Rail's timetable \u2013 plan 19-05-2027.xlsx")
    wb = openpyxl.load_workbook(res.path)
    assert wb.sheetnames == ["Summary", "Trains", "Locations"]
    rows = [r for r in wb["Trains"].iter_rows(min_row=4, values_only=True) if r[0]]
    assert [r[0] for r in rows] == list(found(res.result))
    side = compute("schedule", {"xa": [xml], "b": [nr]}, schedule={"day": WED, "short": False})
    assert side.columns == ["Location", "Attune XML", "Network Rail"] and side.warnings[0] == C.covered(res.result)
    by = {i.label[:4]: i for i in side.items}
    assert {k: i.state for k, i in by.items()} == {"1A01": SAME, "1A03": CHANGED, "2D10": CHANGED, "1B05": CHANGED,
                                                   "2C99": REMOVED, "5X01": ADDED}
    assert [r.cells for r in by["1A03"].rows if r.state != SAME] == [["HYWRDSH", "07:45 pass", "07:46 pass"]]
    assert by["2D10"].rows[-1].cells == ["LEWES", "09:20  platform 1", "09:20  platform 2"]


@pytest.mark.parametrize("holds", [b"", b"hello\n", b"{}"])
def test_a_file_that_is_not_network_rails_timetable_is_called_that(files, tmp_path, holds):
    wrong = tmp_path / "wrong.json"
    wrong.write_bytes(holds)
    with pytest.raises(C.ScheduleCheckError, match="^wrong.json does not read as Network Rail's timetable"):
        C.survey([files[0]], str(wrong), WED)
