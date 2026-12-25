"""The delay check for chosen services (rstools.livefeed.delays) with made-up trains, Live records and HSP
answers: no web calls, no real data. Two trains: 1F23 Brighton (BRGHTN) to London Victoria (VICTRIC) via Three
Bridges (THBDGS) and Gatwick Airport (GTWK), and 2H01, an empty train; a Live record of another operator's 1F23
elsewhere. (tests/test_delays.py is the track map's delay attribution files.)"""
import datetime as dt
import io
import json
import os
import sys
import urllib.error  # noqa: F401 (the fake HSP's errors)

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import stationbook as SB
from rstools.livefeed import delays as D, hsp
from rstools.livefeed.model import Movement

DAY = dt.date(2026, 11, 2)                      # a Monday (GMT)
SUMMER = dt.date(2026, 6, 1)                    # a Monday (BST)


def _t(hhmm: str) -> int:
    return int(hhmm[:2]) * 3600 + int(hhmm[2:4]) * 60 + (30 if hhmm.endswith("H") else 0)


def call(loc, arr=None, arr_pub=None, dep=None, dep_pub=None, stops=True, passenger=True):
    s = lambda v: _t(v) if v else None
    return SB.Call(loc, s(arr), s(arr_pub), s(dep), s(dep_pub), "", stops, passenger)


def train(tid, calls, days=(0, 1, 2, 3, 4), plan="L", start="2026-05-17", end="2026-12-12"):
    return SB.Train(tid, set(days), plan, calls, valid_from=start, valid_until=end)


FAST = [call("BRGHTN", dep="0700", dep_pub="0700"), call("THBDGS", arr="0725H", arr_pub="0726", dep="0726H",
                                                          dep_pub="0726"),
        call("GTWK", arr="0731", arr_pub="0731", dep="0732", dep_pub="0732"),
        call("CLPHMJN", arr="0757", dep="0757", stops=False, passenger=False),
        call("VICTRIC", arr="0803", arr_pub=None)]                  # no public time: 08:03 stands in


def plan(trains):
    out = {}
    for t in trains:
        out.setdefault(t.id, []).append(t)
    return SB.Plan("x.xml", "2026-05-17", {"BRGHTN": "Brighton", "THBDGS": "Three Bridges", "GTWK": "Gatwick Airport",
                                           "CLPHMJN": "Clapham Junction", "VICTRIC": "London Victoria"}, out, [])


def base():
    return plan([train("1F23BS", FAST),
                 train("1F23BT", FAST, plan="S", start="2026-11-03", end="2026-11-03"),      # an STP for one day
                 train("2H01AA", [call("BRGHTN", dep="0900"), call("GTWK", arr="0930")])])


def test_picks_are_headcodes_groups_or_corridors():
    got = D.parse_picks("1f23; 2H, Brighton Main Line ,1", ["Brighton Main Line"])
    assert [(p.text, p.kind) for p in got] == [("1F23", "headcode"), ("2H", "group"),
                                               ("Brighton Main Line", "corridor"), ("1", "group")]
    # a corridor saved or typed with the hyphen its name had up to 5.0.35, and one the list still has with it
    names = ["Redhill \u2013 Tonbridge", "Arun Valley Line (Three Bridges - Ford)"]
    for typed in ("Redhill - Tonbridge", "redhill \u2013 tonbridge", "Arun Valley Line (Three Bridges \u2013 Ford)"):
        (p,) = D.parse_picks(typed, names)
        assert p.kind == "corridor" and p.text in names, typed
    with pytest.raises(D.DelayError, match="'1F234' is not a headcode"):
        D.parse_picks("1F234")
    with pytest.raises(D.DelayError, match="Type one or more"):
        D.parse_picks(" , ")


def test_trains_are_chosen_by_the_headcode_part_of_attunes_ids():
    p = base()
    got = D.choose(p, D.parse_picks("1F23"))
    assert {v.train.id for v in got} == {"1F23BS", "1F23BT"} and all(v.groups == ("1F",) for v in got)
    s = got[0].service
    assert (s.headcode, s.origin, s.dest, s.dep, s.arr) == ("1F23", "BRGHTN", "VICTRIC", _t("0700"), _t("0803"))
    assert [v.service.headcode for v in D.choose(p, D.parse_picks("2"))] == ["2H01"]
    from rstools.statspack.seats import Group
    main = Group("Corridor", "Main", ["Three Bridges", "London Victoria"])
    assert {v.train.id for v in D.choose(p, [D.Pick("Main", "corridor")], [main])} == {"1F23BS", "1F23BT"}


def test_an_stp_version_runs_in_place_of_the_ltp_and_dates_are_kept_to():
    vs = D.choose(base(), D.parse_picks("1F23"))
    assert [v.train.id for v in D.running_on(vs, DAY)] == ["1F23BS"]
    assert [v.train.id for v in D.running_on(vs, DAY + dt.timedelta(1))] == ["1F23BT"]
    assert D.running_on(vs, dt.date(2026, 12, 14)) == []                 # after the XML's end
    assert D.running_on(vs, dt.date(2026, 11, 7)) == []                  # a Saturday


def test_midnight_is_great_britains():
    assert D.midnight(DAY) == int(dt.datetime(2026, 11, 2, tzinfo=dt.UTC).timestamp())
    assert D.midnight(SUMMER) == int(dt.datetime(2026, 5, 31, 23, tzinfo=dt.UTC).timestamp())


def keep(folder, day, rows):
    """Live records for a day: (train ID, headcode, TIPLOC, event, planned HHMM[H], seconds late)."""
    b = D.midnight(day)
    with open(os.path.join(folder, f"trust-{day.isoformat()}.jsonl"), "w", encoding="utf-8") as fh:
        for tid, head, tip, event, planned, late in rows:
            m = Movement(tid, head, tip, "1", event, b + _t(planned) + late, b + _t(planned), round(late / 60))
            fh.write(json.dumps(vars(m)) + "\n")


def live_rows(tid="871F23MB02", late_end=4 * 60):
    return [(tid, "1F23", "BRGHTN", "departure", "0700", 30),
            (tid, "1F23", "THBDGS", "arrival", "0725H", 60),                   # 07:26:30 against 07:26: 30 s
            (tid, "1F23", "GTWK", "arrival", "0731", 150),                      # 2 min 30 s
            (tid, "1F23", "CLPHMJN", "departure", "0757", 200),
            (tid, "1F23", "VICTRIC", "arrival", "0803", late_end),
            ("521F23MB02", "1F23", "BRAINTR", "departure", "0700", 0)]          # another operator's 1F23


def test_live_records_are_matched_and_late_against_the_public_times(tmp_path):
    keep(str(tmp_path), DAY, live_rows())
    vs = D.choose(base(), D.parse_picks("1F23"))
    days, unmatched = D.live_days(vs, [DAY], str(tmp_path))
    assert unmatched == 0 and len(days) == 1                             # (the other 1F23 is not counted)
    d = days[0]
    assert [(p.loc, p.stop, p.late) for p in d.points] == [
        ("BRGHTN", True, 30), ("THBDGS", True, 30), ("GTWK", True, 150), ("CLPHMJN", False, 200),
        ("VICTRIC", True, 240)]
    assert d.arrived == 240 and d.source == "Live"


def test_a_place_passed_twice_with_one_report_out_of_order_is_left_out():
    pts = [D.Point("A", True, 0, 0, 100, 0), D.Point("J", False, None, 200, 900, 700),
           D.Point("B", True, 300, 300, 400, 100), D.Point("J", False, None, 600, 900, 300)]
    assert [p.loc for p in D.in_order(pts)] == ["A", "B", "J"]


def test_the_measures_follow_network_rails_thresholds():
    s = D.Service("1F23", "A", "B", 0, 0)
    m = D.Measures()
    for lates, end in (([0, 59, 179], 299), ([60, 180, 899], 300), ([900], 1800), ([0], None)):
        m.add(D.Day(s, DAY, "Live", [D.Point("X", True, 0, 0, 0, x) for x in lates], end))
    on, t3, t15, ppm, casl, avg, most = m.figures()
    assert (m.stops, on, t3, t15) == (8, 37.5, 62.5, 87.5)          # 3 of 8 under a minute, 5 under 3, 7 under 15
    assert (m.arrivals, m.no_arrival, ppm, casl) == (3, 1, 33.3, 33.3)
    assert (avg, most) == (13.3, 30)


def test_the_check_with_live_records_saves_each_tab(tmp_path):
    keep(str(tmp_path), DAY, live_rows())
    keep(str(tmp_path), DAY + dt.timedelta(1), live_rows("871F23MB03", late_end=31 * 60))
    q = D.Query("x.xml", "1F23, 2H", DAY, DAY + dt.timedelta(2), source="live", late_daily=True, sections=True,
                compare=(DAY, DAY))
    found = D.read_days(q, q.d1, q.d2, plan=base(), records=str(tmp_path))
    assert sorted(found.planned.values()) == [3, 3] and len(found.days) == 2      # (the STP is the same journey)
    fast = next(r for r in D.by_train(found) if r[0] == "1F23")
    assert fast[:9] == ["1F23", "07:00", "Brighton", "London Victoria", "08:03", "1F", 3, 2, 8]
    assert fast[12:14] == [50.0, 50.0] and fast[16:] == [0, 0, 2]       # PPM and CaSL, no arrival, by source
    second = D.read_days(q, DAY, DAY, plan=base(), records=str(tmp_path))
    out = D.write(str(tmp_path / "d.xlsx"), q, found, second)
    wb = openpyxl.load_workbook(out)
    assert wb.sheetnames == ["Summary", "By Train", "By Service Group", "Minutes Lost by Section", "Delay Reasons",
                             "Late Day After Day", "Section Running", "Two Date Ranges", "Notes"]
    groups = [r for r in wb["By Service Group"].iter_rows(min_row=3, values_only=True) if r[0]]
    assert [r[0] for r in groups] == ["1F", "2H"]
    lost = [r for r in wb["Minutes Lost by Section"].iter_rows(min_row=4, values_only=True) if r[0]]
    assert ("Live", "Three Bridges", "Gatwick Airport") in {r[:3] for r in lost}


def test_no_live_records_says_so_and_hsp_needs_a_key(tmp_path):
    q = D.Query("x.xml", "1F23", DAY, DAY, source="live")
    found = D.read_days(q, DAY, DAY, plan=base(), records=str(tmp_path))
    assert found.days == []
    with pytest.raises(D.DelayError, match="Rail Data Marketplace key"):
        D.read_days(D.Query("x.xml", "1F23", DAY, DAY, source="both"), DAY, DAY, plan=base(),
                    records=str(tmp_path))
    with pytest.raises(D.DelayError, match="no trains for 9Z"):
        D.read_days(D.Query("x.xml", "9Z", DAY, DAY, source="live"), DAY, DAY, plan=base(), records=str(tmp_path))
    assert D.check_query(D.Query("x.xml", "1F", DAY, DAY - dt.timedelta(1))) == \
        "The dates are the wrong way round: put the earlier date first."
    assert D.check_query(D.Query("x.xml", "1F", DAY, DAY, weekdays=())) == "Choose at least one day of the week."


class Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


RID = "202611020001"


def fake_hsp(asked):
    def opener(req, timeout=0):
        body = json.loads(req.data)
        asked.append(req.full_url.rsplit("/", 1)[1])
        if req.full_url.endswith("serviceMetrics"):
            assert (body["from_loc"], body["to_loc"], body["days"]) == ("BTN", "VIC", "WEEKDAY")
            return Answer(json.dumps({"Services": [{"serviceAttributesMetrics": {
                "origin_location": "BTN", "destination_location": "VIC", "gbtt_ptd": "0700", "gbtt_pta": "0803",
                "toc_code": "SN", "rids": [RID, "202611030001"]}}]}).encode())
        locs = [("BTN", "", "0700", "", "0701", ""), ("TBD", "0726", "0726", "0727", "0727", ""),
                ("GTW", "0731", "0732", "0734", "0735", "IA"), ("VIC", "0803", "", "0806", "", "IA")]
        return Answer(json.dumps({"serviceAttributesDetails": {"date_of_service": "2026-11-02", "toc_code": "SN",
                                                               "rid": body["rid"], "locations": [
            dict(zip(("location", "gbtt_pta", "gbtt_ptd", "actual_ta", "actual_td", "late_canc_reason"), c))
            for c in locs]}}).encode())
    return opener


def test_hsp_runs_are_matched_by_departure_and_kept_for_next_time(tmp_path, monkeypatch):
    monkeypatch.setattr(hsp, "WAIT", (0.0, 0.0))
    keep(str(tmp_path), DAY, live_rows())
    asked: list = []
    cache = str(tmp_path / "cache")
    q = D.Query("x.xml", "1F23", DAY, DAY)
    found = D.read_days(q, DAY, DAY, "key", base(), opener=fake_hsp(asked), records=str(tmp_path), cache=cache)
    assert asked == ["serviceMetrics", "serviceDetails"]                # (the other RID is another date's)
    h = next(d for d in found.days if d.source == "HSP")
    assert [(p.loc, p.late) for p in h.points] == [("BTN", 60), ("TBD", 60), ("GTW", 180), ("VIC", 180)]
    assert h.arrived == 180 and h.reasons == ["IA", "IA"]
    assert [d.source for d in D.measured(found.days)] == ["HSP"]
    assert [(a.arrived, b.arrived) for a, b in D.compared(found.days)] == [(180, 240)]
    assert D.sources_compared(found) == [["1F23", "07:00", "02/11/2026", 3.0, 4.0, 1.0]]
    asked.clear()
    again = D.read_days(q, DAY, DAY, "key", base(), opener=fake_hsp(asked), records=str(tmp_path), cache=cache)
    assert asked == [] and len(again.days) == 2                          # (all kept from the first check)


def test_the_run_saves_a_workbook_and_says_what_it_found(tmp_path, monkeypatch):
    keep(str(tmp_path), DAY, live_rows())
    monkeypatch.setattr(SB, "read_plan", lambda path: base())
    res = D.run(D.Query("x.xml", "1F23", DAY, DAY, source="live"), str(tmp_path / "out"), records=str(tmp_path))
    assert res.summary == "1 train, 1 run; PPM 100.0%." and res.warning == ""
    assert os.path.basename(res.path) == "Delays 1F23 02-11-2026 to 02-11-2026.xlsx"
    empty = D.run(D.Query("x.xml", "1F23", DAY, DAY, source="live"), str(tmp_path / "out"),
                  records=str(tmp_path / "none"))
    assert empty.summary == "1 train." and "only days Live was on" in empty.warning


def make_smoke(folder):
    """The exe's smoke run (packaging/smoke.py): Live records in FOLDER/delay_records for 1A02 of
    test_stationbook.write_xml's plan (swb.xml), on Monday 2 November 2026."""
    rec = os.path.join(folder, "delay_records")
    os.makedirs(rec, exist_ok=True)
    keep(rec, DAY, [("871A02MB02", "1A02", "AAA", "departure", "0530", 0),
                    ("871A02MB02", "1A02", "BBB", "arrival", "0540", 120),
                    ("871A02MB02", "1A02", "CCC", "arrival", "0550", 240)])


def test_the_smoke_records_give_a_run(tmp_path):
    import test_stationbook as ts
    ts.write_xml(str(tmp_path / "swb.xml"))
    make_smoke(str(tmp_path))
    res = D.run(D.Query(str(tmp_path / "swb.xml"), "1A02", DAY, DAY, source="live"), str(tmp_path),
                records=str(tmp_path / "delay_records"))
    assert res.summary == "1 train, 1 run; PPM 100.0%."


def test_two_ranges_pair_a_retimed_train_and_say_what_changed(tmp_path):
    """A train retimed between the ranges is one row, paired as the date splits report pairs trains."""
    keep(str(tmp_path), DAY, live_rows())
    later = [call("BRGHTN", dep="0702", dep_pub="0702"), *FAST[1:]]
    q = D.Query("x.xml", "1F", DAY, DAY, source="live")
    first = D.read_days(q, DAY, DAY, plan=base(), records=str(tmp_path))
    second = D.read_days(q, DAY, DAY, plan=plan([train("1F23BS", later)]), records=str(tmp_path))
    heads, rows = D.two_ranges(first, second)
    assert heads[-1] == "Timetable change"
    assert [(r[0], r[1], r[-1]) for r in rows] == [("1F23", "07:02", "Retimed: +2 min from Brighton"),
                                                   ("1F", "", "")]
    assert rows[0][11:14] == [100.0, 100.0, 0.0]                            # PPM first, second and change


def test_the_check_can_cover_some_operators_only(tmp_path):
    """The made-up plan has no unit diagrams, so its trains are Other's (stationbook.train_groups)."""
    keep(str(tmp_path), DAY, live_rows())
    q = D.Query("x.xml", "1F23", DAY, DAY, source="live", operators=("Other",))
    assert len(D.read_days(q, DAY, DAY, plan=base(), records=str(tmp_path)).days) == 1
    with pytest.raises(D.DelayError, match="None of the trains for 1F23 are worked by SNGX"):
        D.read_days(D.Query("x.xml", "1F23", DAY, DAY, source="live", operators=("SNGX",)), DAY, DAY,
                    plan=base(), records=str(tmp_path))


@pytest.mark.parametrize("day, bst", [(dt.date(2026, 10, 25), False), (dt.date(2027, 3, 28), True),
                                      (dt.date(2026, 10, 24), True), (dt.date(2026, 11, 2), False)])
def test_audit5_live_runs_on_the_clock_change_sundays_are_matched(tmp_path, day, bst):
    """Audit 5 (CAL-1): clock times were added to the day's midnight as if every day had 24 hours, so on the two
    clock-change Sundays every time after 01:00 was an hour out and no Live run was matched."""
    import calendar
    calls = [call("BRGHTN", dep="0700", dep_pub="0700"),
             call("GTWK", arr="0731", arr_pub="0731", dep="0732", dep_pub="0732"),
             call("VICTRIC", arr="0803", arr_pub="0803")]
    p = plan([train("1F23BS", calls, days=(0, 1, 2, 3, 4, 5, 6), start="2026-01-01", end="2027-12-31")])
    versions = D.choose(p, D.parse_picks("1F23"))
    with open(tmp_path / f"trust-{day.isoformat()}.jsonl", "w") as fh:
        for tip, event, hhmm in [("BRGHTN", "departure", "0700"), ("GTWK", "arrival", "0731"),
                                 ("VICTRIC", "arrival", "0803")]:
            t = calendar.timegm((day.year, day.month, day.day, int(hhmm[:2]), int(hhmm[2:]), 0)) - (3600 if bst else 0)
            fh.write(json.dumps(vars(Movement("871F23MB25", "1F23", tip, "1", event, t + 60, t, 1))) + "\n")
    days, unmatched = D.live_days(versions, [day], str(tmp_path))
    assert unmatched == 0 and [(pt.loc, pt.late) for pt in days[0].points] == [
        ("BRGHTN", 60), ("GTWK", 60), ("VICTRIC", 60)]
    assert D.clock(day, D.instant(day, 8 * 3600 + 180)) == 8 * 3600 + 180
def test_audit5_a_lone_2359_departure_is_not_asked_as_one_minute(monkeypatch):
    """Audit 5 (LM-6): a window starting at 23:59 was asked of HSP as 2359 to 2359, which HSP refuses (400)."""
    asked = []

    def opener(req, timeout=0):
        body = json.loads(req.data)
        asked.append((body["from_time"], body["to_time"]))
        return Answer(json.dumps({"Services": []}).encode())
    late = plan([train("1F99BS", [call("BRGHTN", dep="2359", dep_pub="2359"),
                                   call("VICTRIC", arr="2459", arr_pub="2459")])])
    D.hsp_days("key", D.choose(late, D.parse_picks("1F99")), [DAY], opener=opener, folder=None)
    assert asked == [("2358", "2359")]


def test_audit5_summer_days_from_the_record_keep_their_first_hour(monkeypatch):
    """Audit 5 (CAL-3): read from the two-year record, a summer day lost its reports from 00:00 to 01:00 BST (the
    UTC day before was not read)."""
    import calendar
    from rstools.livefeed import runrecord
    calls = [call("BRGHTN", dep="0030", dep_pub="0030"), call("GTWK", arr="0101", arr_pub="0101"),
             call("VICTRIC", arr="0133", arr_pub="0133")]
    versions = D.choose(plan([train("1F23BS", calls, days=range(7), start="2026-01-01", end="2027-12-31")]),
                        D.parse_picks("1F23"))
    day = dt.date(2026, 6, 8)
    for tip, event, h, m in [("BRGHTN", "departure", 0, 30), ("GTWK", "arrival", 1, 1),
                             ("VICTRIC", "arrival", 1, 33)]:
        t = calendar.timegm((2026, 6, 8, h, m, 0)) - 3600
        mv = Movement("871F23MZ08", "1F23", tip, "1", event, t + 60, t, 1, "", "88")
        utc_day = dt.datetime.fromtimestamp(mv.actual, dt.UTC).date().isoformat()
        path = runrecord._month_path(runrecord.folder(), utc_day)
        data = runrecord._read_month(path)
        held = data["days"].setdefault(utc_day, {})
        for k, v in runrecord.day_record([mv], {}, utc_day).items():
            held.setdefault(k, [v[0], [], None])[1].extend(v[1])
        runrecord._write_month(path, data)
    days, unmatched = D.live_days(versions, [day])
    assert unmatched == 0 and [(p.loc, p.late) for p in days[0].points] == [
        ("BRGHTN", 60), ("GTWK", 60), ("VICTRIC", 60)]


def test_audit5_a_train_given_a_second_trust_id_is_one_run(tmp_path):
    """TIM-6: a train whose TRUST ID changed part way was counted as two runs."""
    rows = live_rows()
    keep(str(tmp_path), DAY, rows[:3] + [("871F23MC02", *r[1:]) for r in rows[3:5]])
    days, _unmatched = D.live_days(D.choose(base(), D.parse_picks("1F23")), [DAY], str(tmp_path))
    assert len(days) == 1 and [p.loc for p in days[0].points] == ["BRGHTN", "THBDGS", "GTWK", "CLPHMJN", "VICTRIC"]
    assert days[0].arrived == 240


def test_audit5_a_first_departure_before_midnight_booked_after_it_is_early():
    """TIM-12: booked at 00:01 and away at 23:59, it counted as a day late in HSP's runs."""
    p = plan([train("1F99AA", [call("BRGHTN", dep="0001", dep_pub="0001"),
                               call("VICTRIC", arr="0100", arr_pub="0100")])])
    from rstools.livefeed import hsp
    v = D.choose(p, D.parse_picks("1F99"))[0]
    got = D._hsp_day(v, DAY, hsp.Run("202611020009", DAY, "SN", [hsp.Call("BTN", "", "0001", "", "2359", ""),
                                                                hsp.Call("VIC", "0100", "", "0058", "", "")]),
                     {"BRGHTN": "BTN", "VICTRIC": "VIC"})
    assert [q.late for q in got.points] == [-120, -120]


def test_audit5_hsps_answers_about_the_last_few_days_are_asked_for_again(tmp_path, monkeypatch):
    """LIV-17: every answer was kept for good, so a day HSP had not filled in yet stayed empty."""
    from rstools.livefeed import hsp
    asked, trains = [], []
    monkeypatch.setattr(hsp, "services", lambda *a, **k: asked.append(a[5]) or trains)
    for ago, times in ((2, 2), (10, 2), (30, 1)):
        day = dt.date.today() - dt.timedelta(ago)
        asked.clear()
        p = plan([train("1F23BS", [call("BRGHTN", dep="0700", dep_pub="0700"),
                                   call("VICTRIC", arr="0800", arr_pub="0800")],
                        days=(0, 1, 2, 3, 4, 5, 6), start="2020-01-01", end="2099-12-31")])
        for _again in range(2):
            D.hsp_days("k", D.choose(p, D.parse_picks("1F23")), [day], folder=str(tmp_path))
        assert len(asked) == times, ago


def _plat_day(train, day, stops):
    """A run in Live records: (place, booked platform, the platform reported) at each stop."""
    service = D.Service(train, "BRGHTN", "VICTRIC", 25200, 29000)
    return D.Day(service, day, D.LIVE, [D.Point(loc, True, 0, 0, 0, 0, plat=used, booked_plat=booked)
                                        for loc, booked, used in stops], 0)


def test_platforms_used_are_counted_against_those_booked():
    """5.0.53: the platforms used by booked platform and by train, TRUST's number against the XML's (2A is 2), and a
    platform the two number differently told apart from a train replatformed."""
    days = [DAY + dt.timedelta(n) for n in range(4)]
    runs = [_plat_day("1F01", d, [("BRGHTN", "2A", "2"), ("GTWK", "5", "6" if n else "5"), ("THBDGS", "1", "2"),
                                  ("VICTRIC", "DPL", "3"), ("CLPHMJN", "", "9")]) for n, d in enumerate(days)]
    runs += [_plat_day("1F03", d, [("BRGHTN", "2A", "2"), ("GTWK", "5", "5"), ("THBDGS", "1", "2"),
                                   ("VICTRIC", "15", "")]) for d in days]
    runs += [_plat_day("1F05", d, [("THBDGS", "1", "2"), ("GTWK", "5", "7" if n < 2 else "5")])
             for n, d in enumerate(days)]
    runs.append(D.Day(runs[0].service, DAY, D.HSP, [D.Point("GTW", True, 0, 0, 0, 0)], 0))     # (HSP: no platforms)
    got = D.platforms_used(D.Found([], {}, runs, lambda t: t))
    assert [r[:7] for r in got.platforms] == [["BRGHTN", "2", 8, 8, 100.0, 2, ""],
                                              ["GTWK", "5", 12, 7, 58.3, 3, "6 (3), 7 (2)"],
                                              ["THBDGS", "1", 12, 0, 0.0, 3, "2 (12)"]]
    assert [bool(r[7]) for r in got.platforms] == [False, False, True] and "as platform 2" in got.platforms[2][7]
    assert got.trains == [["1F01", "07:00", "BRGHTN", "VICTRIC", "GTWK", "5", "6", 4, 1, "6 (3)"]]
    assert (got.stops, got.reported, got.compared, got.as_booked, got.unlike) == (44, 40, 32, 15, 4)
    note = D._platform_note(got)
    assert "40 of 44 station stops in Live records had a platform (90.9%), and 32 could" in note
    assert "15 used it" in note
    assert "4 stops booked at a platform with a name" in note
    assert "no station stop" in D._platform_note(D.platforms_used(D.Found([], {}, [], str)))


def test_platforms_are_a_tab_only_when_asked_for_and_need_live_records(tmp_path):
    import test_stationbook as ts
    xml = str(tmp_path / "swb.xml")
    ts.write_xml(xml)
    make_smoke(str(tmp_path))
    day = DAY
    tabs = {}
    for on in (False, True):
        q = D.Query(xml, "1A02", day, day, source="live", platforms=on)
        res = D.run(q, str(tmp_path), f"out {on}", records=str(tmp_path / "delay_records"))
        tabs[on] = openpyxl.load_workbook(res.path).sheetnames
    assert [t for t in tabs[True] if t not in tabs[False]] == ["Platforms", "Regularly Replatformed"]
    assert "Live records" in D.check_query(D.Query(xml, "1A02", day, day, source="hsp", platforms=True))
    from rstools.timetable import choices
    state = {"dl_xml": xml, "dl_trains": "1A02", "dl_d1": "02/11/2026", "dl_d2": "02/11/2026", "dl_days": "01234",
             "dl_plats": True}
    assert [choices.delays_query({**state, "dl_source": s}).platforms for s in ("both", "live", "hsp")] == [
        True, True, False]
