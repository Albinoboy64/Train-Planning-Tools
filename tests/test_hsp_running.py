"""The delay check between two stations (rstools.livefeed.hsp, stations and delays) with a made-up HSP: no web
calls. Two trains from Brighton (BTN) to London Victoria (VIC) via Gatwick Airport (GTW) on two days."""
import datetime as dt
import io
import json
import os
import subprocess
import sys
import tempfile
import urllib.error

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.livefeed import delays, hsp, stations

D1, D2 = dt.date(2026, 11, 2), dt.date(2026, 11, 3)
CALLS = {   # rid -> [(crs, pta, ptd, ata, atd, reason)]
    "202611020001": [("BTN", "", "0706", "", "0706", ""), ("GTW", "0729", "0730", "0731", "0733", ""),
                     ("VIC", "0811", "", "0818", "", "104")],
    "202611030001": [("BTN", "", "0706", "", "0707", ""), ("GTW", "0729", "0730", "0730", "0731", ""),
                     ("VIC", "0811", "", "0811", "", "")],
    "202611020002": [("BTN", "", "0736", "", "0736", ""), ("GTW", "0759", "0800", "0759", "0800", ""),
                     ("VIC", "0841", "", "0840", "", "")],
    "202611030002": [("BTN", "", "0736", "", "", "")],                      # gone missing after Brighton
}
METRICS = {"header": {"from_location": "BTN", "to_location": "VIC"}, "Services": [
    {"serviceAttributesMetrics": {"origin_location": "BTN", "destination_location": "VIC", "gbtt_ptd": "0706",
                                  "gbtt_pta": "0811", "toc_code": "GX", "matched_services": "2",
                                  "rids": ["202611020001", "202611030001"]}, "Metrics": []},
    {"serviceAttributesMetrics": {"origin_location": "BTN", "destination_location": "VIC", "gbtt_ptd": "0736",
                                  "gbtt_pta": "0841", "toc_code": "GX", "matched_services": "2",
                                  "rids": ["202611020002", "202611030002", "not a rid"]}, "Metrics": []}]}


class Answer(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def fake(asked, fail=()):
    """An opener standing in for urllib's: answers serviceMetrics and serviceDetails as HSP does."""
    fails = list(fail)

    def opener(req, timeout=0):
        asked.append((req.full_url, req.get_header("X-apikey"), json.loads(req.data)))
        if fails:
            code = fails.pop(0)
            raise urllib.error.HTTPError(req.full_url, code, "no", {}, io.BytesIO(b""))
        body = json.loads(req.data)
        if req.full_url.endswith("serviceMetrics"):
            if body["from_time"] >= body["to_time"]:          # (as HSP answers: from_time must be before to_time)
                raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, io.BytesIO(
                    b'{"my_journey_errors":{"errors":["The from_time must be before the to_time"]}}'))
            return Answer(json.dumps(METRICS).encode())
        rid = body["rid"]
        locs = [dict(zip(("location", "gbtt_pta", "gbtt_ptd", "actual_ta", "actual_td", "late_canc_reason"), c))
                for c in CALLS[rid]]
        return Answer(json.dumps({"serviceAttributesDetails": {"date_of_service": f"{rid[:4]}-{rid[4:6]}-{rid[6:8]}",
                                                               "toc_code": "GX", "rid": rid,
                                                               "locations": locs}}).encode())
    return opener


def query(frm="BTN", to="VIC", t1="0700", t2="0800", d1=D1, d2=D2, days=(0, 1, 2, 3, 4), tocs=(), **more):
    return delays.Query("", "", d1, d2, days, "hsp", stations=delays.Stations(frm, to, t1, t2, tocs), **more)


def between(monkeypatch, svcs, runs, frm, to):
    """The check's query and what it found, for trains and runs given as HSP's reader gives them."""
    with monkeypatch.context() as m:
        m.setattr(hsp, "services", lambda *a, **k: svcs)
        m.setattr(hsp, "all_details", lambda *a, **k: hsp.Details(runs, []))
        q = query(frm, to)
        return q, stations.read(q, "k", folder=None)


def rows(headers, got):
    return [dict(zip(headers, r)) for r in got]


def test_services_and_details_are_read_as_hsp_gives_them(monkeypatch):
    monkeypatch.setattr(hsp, "WAIT", (0.0, 0.0))
    asked = []
    svcs = hsp.services("k", "BTN", "VIC", "0700", "0759", D1, D2, "WEEKDAY", ["GX"], fake(asked, [503]))
    assert [(s.ptd, s.pta, s.toc, s.rids) for s in svcs] == [
        ("0706", "0811", "GX", ["202611020001", "202611030001"]), ("0736", "0841", "GX", ["202611020002",
                                                                                           "202611030002"])]
    assert len(asked) == 2 and asked[1][1] == "k"                     # a 503 is tried again
    assert asked[1][2] == {"from_loc": "BTN", "to_loc": "VIC", "from_time": "0700", "to_time": "0759",
                           "from_date": "2026-11-02", "to_date": "2026-11-03", "days": "WEEKDAY",
                           "toc_filter": ["GX"]}
    assert asked[1][0] == hsp.BASE + "serviceMetrics" and hsp.BASE.startswith("https://")
    run = hsp.details("k", "202611020001", fake([]))
    assert run.date == D1 and [c.crs for c in run.calls] == ["BTN", "GTW", "VIC"] and run.calls[2].reason == "104"
    with pytest.raises(hsp.HspError, match="refused the key"):
        hsp.details("k", "202611020001", fake([], [401]))
    with pytest.raises(hsp.HspError, match="Add your Rail Data Marketplace key"):
        hsp.details("", "202611020001", fake([]))


def test_a_long_period_is_asked_a_week_and_an_hour_at_a_time():
    asked = []
    hsp.services("k", "BTN", "VIC", "0700", "0759", dt.date(2026, 9, 1), dt.date(2026, 9, 30), "WEEKDAY",
                 opener=fake(asked))
    spans = [(a[2]["from_date"], a[2]["to_date"], a[2]["from_time"], a[2]["to_time"]) for a in asked]
    assert spans == [("2026-09-01", "2026-09-07", "0700", "0759"), ("2026-09-08", "2026-09-14", "0700", "0759"),
                     ("2026-09-15", "2026-09-21", "0700", "0759"), ("2026-09-22", "2026-09-28", "0700", "0759"),
                     ("2026-09-29", "2026-09-30", "0700", "0759")]
    asked = []
    hsp.services("k", "BTN", "VIC", "0001", "2359", D1, D2, "WEEKDAY", opener=fake(asked))
    times = [(a[2]["from_time"], a[2]["to_time"]) for a in asked]
    assert times[:2] == [("0001", "0100"), ("0101", "0200")] and times[-1] == ("2301", "2359") and len(times) == 24


def slow(asked, too_big):
    """HSP's gateway giving up (504) on any serviceMetrics piece `too_big` says is too big."""
    inner = fake(asked)

    def opener(req, timeout=0):
        body = json.loads(req.data)
        if req.full_url.endswith("serviceMetrics") and too_big(body):
            asked.append((req.full_url, "", body))
            raise urllib.error.HTTPError(req.full_url, 504, "Gateway Timeout", {}, io.BytesIO(b""))
        return inner(req, timeout)
    return opener


def _span(body):
    m = lambda t: int(t[:2]) * 60 + int(t[2:])
    days = (dt.date.fromisoformat(body["to_date"]) - dt.date.fromisoformat(body["from_date"])).days + 1
    return days, m(body["to_time"]) - m(body["from_time"]) + 1


def test_a_piece_hsp_times_out_on_is_split_and_the_smaller_size_kept():
    asked, seen = [], []
    svcs = hsp.services("k", "BTN", "VIC", "0600", "0959", D1, D2, "WEEKDAY",
                        opener=slow(asked, lambda b: _span(b)[1] > 30), progress=lambda n, of: seen.append((n, of)))
    assert [s.rids for s in svcs] == [["202611020001", "202611030001"], ["202611020002", "202611030002"]]
    ok = [(a[2]["from_time"], a[2]["to_time"]) for a in asked if _span(a[2])[1] <= 30]
    assert ok == [("0600", "0629"), ("0630", "0659"), ("0700", "0729"), ("0730", "0759"), ("0800", "0829"),
                  ("0830", "0859"), ("0900", "0929"), ("0930", "0959")]           # every minute asked, once
    assert len(asked) == 8 + 1 and seen[0] == (0, 4) and seen[-1] == (8, 8)       # 0600-0659 timed out
    asked = []                                        # one day at a time when even a short time is too much
    hsp.services("k", "BTN", "VIC", "0700", "0714", D1, D2, "WEEKDAY", opener=slow(asked, lambda b: _span(b)[0] > 1))
    assert [(a[2]["from_date"], a[2]["to_date"]) for a in asked] == [("2026-11-02", "2026-11-03"),
                                                                     ("2026-11-02", "2026-11-02"),
                                                                     ("2026-11-03", "2026-11-03")]
    with pytest.raises(hsp.HspError, match="took too long"):
        hsp.services("k", "BTN", "VIC", "0700", "0714", D1, D1, "WEEKDAY", opener=slow([], lambda b: True))


def test_no_piece_asks_hsp_for_a_single_minute():
    """HSP refuses a time range of one minute (found on 16 Dec 2026: 07:00 to 08:00 was asked as 07:00-07:59 and
    08:00-08:00, and every running check and delay check ending on the hour failed with error 400)."""
    asked = []
    hsp.services("k", "BTN", "VIC", "0700", "1000", D1, D1, "WEEKDAY", opener=fake(asked))
    assert [(a[2]["from_time"], a[2]["to_time"]) for a in asked] == [("0700", "0759"), ("0800", "0859"),
                                                                     ("0900", "1000")]
    for m1 in range(0, 200, 7):
        for m2 in range(m1 + 1, m1 + 200, 11):
            pieces = hsp._cut((D1, D1, m1, m2), 1, 60)
            assert all(b > a for _d1, _d2, a, b in pieces)
            assert [m for _d1, _d2, a, b in pieces for m in range(a, b + 1)] == list(range(m1, m2 + 1))
    with pytest.raises(hsp.HspError, match="refused the question"):
        hsp.services("k", "BTN", "VIC", "0700", "0800", D1, D1, "WEEKDAY", opener=fake([], [400]))


def test_the_report_counts_arrivals_time_lost_and_dwells(monkeypatch):
    svcs = hsp.services("k", "BTN", "VIC", "0700", "0800", D1, D2, "WEEKDAY", opener=fake([]))
    got = hsp.all_details("k", [r for s in svcs for r in s.rids], opener=fake([]))
    assert got.missing == [] and got.unread == [] and got.ended == ""
    q, found = between(monkeypatch, svcs, got.runs, "BTN", "VIC")
    first, second = rows(stations.TRAIN_HEADERS + delays.MEASURES[:5], stations.by_train(q, found))
    assert (first["Booked departure"], first["Days run"], first["Arrivals recorded"], first["On time"],
            first["More than 5 min late"], first["Average min late"], first["Most min late"]) == \
        ("07:06", 2, 2, 1, 1, 3.5, 7)
    assert (second["Arrivals recorded"], second["On time"], second["No arrival recorded"]) == (1, 1, 1)
    assert (first["Station stops recorded"], first["PPM (%)"]) == (6, 50.0) and second["PPM (%)"] == 100.0
    lost = {(r["From CRS"], r["To CRS"]): r for r in rows(stations.STRETCH_HEADERS, stations.stretches(q, found))}
    assert list(lost) == [("BTN", "GTW"), ("GTW", "VIC")]                # in line order
    assert lost[("BTN", "GTW")]["Runs"] == 3 and lost[("BTN", "GTW")]["Booked (min)"] == 23.0
    assert lost[("GTW", "VIC")]["Lost (min)"] == round((4 - 1 - 1) / 3, 1)   # 4 lost, then 1 gained twice
    assert lost[("GTW", "VIC")]["Runs losing 2 min or more"] == 1 and lost[("GTW", "VIC")]["Most lost (min)"] == 4
    (dwell,) = rows(delays.DWELL_HEADERS, delays.dwells(found))
    assert (dwell["CRS"], dwell["Runs"], dwell["Booked dwell (min)"], dwell["Over (min)"]) == ("GTW", 3, 1.0, 0.3)
    assert delays.reasons(found) == [["104", "A fire at a station", 1, 1]] and len(found.between.through) == 3
    every = rows(delays.RUN_HEADERS, delays.every_run(found))
    assert [(r["Station"], r["Booked arrival"], r["Actual arrival"], r["Booked departure"], r["Actual departure"],
             r["Min late"], r["Note"]) for r in every if r["Departs"] == "07:06" and r["Date"] == "02/11/2026"] == [
        ("Brighton", "", "", "07:06", "07:06", 0.0, ""),
        ("Gatwick Airport", "07:29", "07:31", "07:30", "07:33", 2.0, ""),
        ("London Victoria (C)", "08:11", "08:18", "", "", 7.0, "A fire at a station")]
    assert [r["Note"] for r in every if r["Departs"] == "07:36" and r["Date"] == "03/11/2026"][-1] == \
        "No arrival recorded (cancelled, or not recorded)"


def test_going_offline_part_way_ends_the_rest_at_once(monkeypatch):
    """Every run still queued would otherwise wait out its own tries (about a minute each) before failing."""
    import threading
    import time
    monkeypatch.setattr(hsp, "WAIT", (0.2,))                          # each run: 5 tries, 0.8 s of waiting
    inner = fake([])
    asked = []

    def opener(req, timeout=0):
        rid = json.loads(req.data)["rid"]
        asked.append(rid)
        if rid != "202611020001":
            raise urllib.error.URLError("no network")
        return inner(req, timeout)
    rids = ["202611020001"] + ["202611030001"] * 40
    got = hsp.all_details("k", rids, opener=opener)                     # (audit 4: the run read is kept)
    assert "could not be reached" in got.ended                          # the cause, not the 'Stopped' it led to
    assert len(asked) < 40                                              # (all 40 would make 200 asks)
    monkeypatch.setattr(hsp, "WAIT", (30.0,))
    stop = threading.Event()

    def stopping(req, timeout=0):
        stop.set()                                                    # Stop pressed while the first ask fails
        raise urllib.error.URLError("no network")
    slept = []
    real_sleep = time.sleep
    monkeypatch.setattr(time, "sleep", lambda s: slept.append(s) or real_sleep(s))
    with pytest.raises(hsp.HspError, match="Stopped"):                # noticed during the 30 s wait
        hsp.all_details("k", rids[1:], opener=stopping, stop=stop.is_set)
    assert sum(slept) < 1                                             # (audit 5, PK-3: waits counted, not timed)


def test_times_past_midnight(monkeypatch):
    assert stations._late("2358", "0003") == 5 and stations._late("0002", "2359") == -3
    run = hsp.Run("1", D1, "SN", [hsp.Call("AAA", "", "2355", "", "2356"), hsp.Call("BBB", "0010", "", "0014")])
    svc = hsp.Service("AAA", "BBB", "2355", "0010", "SN", ["1"])
    q, found = between(monkeypatch, [svc], [run], "AAA", "BBB")
    assert rows(stations.STRETCH_HEADERS, stations.stretches(q, found))[0]["Lost (min)"] == 3.0
    assert rows(stations.TRAIN_HEADERS, stations.by_train(q, found))[0]["Most min late"] == 4


def test_queries_are_checked_in_plain_words():
    ok = ("BTN", "VIC", "0700", "1000", D1, D2, "WEEKDAY")
    assert hsp.check_query(*ok) == ""
    for change, msg in (((0, "Brighton"), "three-letter code"), ((1, "BTN"), "two different"),
                        ((3, "0600"), "the wrong way round"), ((2, "7am"), "HH:MM"),
                        ((5, D1 - dt.timedelta(days=1)), "the wrong way round"),
                        ((5, dt.date.today()), "before today"), ((4, D2 - dt.timedelta(days=400)), "at most"),
                        ((6, "MONDAY"), "weekdays, Saturdays")):
        q = list(ok)
        q[change[0]] = change[1]
        assert msg in hsp.check_query(*q), change


def test_run_saves_the_report(monkeypatch):
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        res = delays.run(query(dwells=True, every_run=True), d, key="k", opener=fake([]), cache=None)
        assert res.warning == ""
        assert os.path.basename(res.path) == "Delays BTN to VIC 02-11-2026 to 03-11-2026.xlsx"
        assert res.summary.startswith("2 trains, 4 runs; PPM 66.7%; most time lost")
        wb = openpyxl.load_workbook(res.path)
        assert wb.sheetnames == ["Summary", "By Train", "Time Lost Between Stations", "Delay Reasons", "Dwells",
                                 "Every Run", "Notes"]
        notes = " ".join(str(c.value) for r in wb["Notes"].iter_rows() for c in r if c.value)
        assert "Rail Data Marketplace" in notes and "not to be resold" in notes and "GX" not in notes
        assert "Brighton to London Victoria (C), departing 07:00 to 08:00" in notes
        plain = openpyxl.load_workbook(delays.run(query(), d, key="k", opener=fake([]), cache=None).path)
        assert "Dwells" not in plain.sheetnames and "Every Run" not in plain.sheetnames
        for wrong, msg in ((query("Brighton"), "three-letter"), (query(compare=(D1, D1)), "timetable's XML")):
            with pytest.raises(delays.DelayError, match=msg):
                delays.run(wrong, d, key="k", opener=fake([]))
        with pytest.raises(delays.DelayError, match="Accounts and keys"):
            delays.run(query(), d, opener=fake([]))


def test_a_second_check_asks_hsp_for_nothing(tmp_path):
    """The trains and runs of days long settled are kept with the delay check's other answers."""
    old = {"d1": D1 - dt.timedelta(days=7), "d2": D2 - dt.timedelta(days=7)}
    asked = []
    first = stations.read(query(**old), "k", opener=fake(asked), folder=str(tmp_path))
    assert len(asked) == 5 and len(first.between.through) == 3
    asked.clear()
    again = stations.read(query(**old), "k", opener=fake(asked), folder=str(tmp_path))
    assert asked == [] and again.between.through == first.between.through


def _btn_vic(dates):
    """The delay check's own reading of a made-up 1F23 BTN-VIC on the dates (delays.hsp_days), from the XML's side."""
    from test_delay_check import call, plan, train
    p = plan([train("1F23BS", [call("BRGHTN", dep="0700", dep_pub="0700"), call("VICTRIC", arr="0800", arr_pub="0800")],
                    days=range(7), start="2020-01-01", end="2099-12-31")])
    return delays.choose(p, delays.parse_picks("1F23")), dates


@pytest.mark.parametrize("ago, times", [(1, 2), (3, 2), (4, 1), (40, 1)])
def test_a_runs_details_are_kept_once_its_day_has_settled(tmp_path, monkeypatch, ago, times):
    """5.0.53: the delay check with an XML kept a run's details as soon as it asked for them, so a day HSP had not
    finished filling in stayed as it was for good."""
    day = dt.date.today() - dt.timedelta(ago)
    rid = f"{day:%Y%m%d}0001"
    late, asked = iter(("0805", "0809")), []

    def details(_key, rids, *_a, **_k):
        asked.append(list(rids))
        return hsp.Details([hsp.Run(rid, day, "SN", [hsp.Call("BTN", "", "0700", "", "0700", ""),
                                                     hsp.Call("VIC", "0800", "", next(late), "", "")])], [])
    monkeypatch.setattr(hsp, "services", lambda *a, **k: [hsp.Service("BTN", "VIC", "0700", "0800", "SN", (rid,))])
    monkeypatch.setattr(hsp, "all_details", details)
    versions, dates = _btn_vic([day])
    for _again in range(2):
        days, _notes = delays.hsp_days("k", versions, dates, folder=str(tmp_path))
    assert len(asked) == times
    assert days[0].points[-1].late == (300 if times == 1 else 540)


def test_a_run_an_older_copy_kept_too_soon_is_asked_for_once_more(tmp_path, monkeypatch):
    """Copies before 5.0.53 left no mark: theirs are read again only from the first dates they could have kept too
    early, and the older ones still save the asking."""
    calls = [["BTN", "", "0700", "", "0700", ""]]
    old, new = delays.KEPT_EARLY - dt.timedelta(1), delays.KEPT_EARLY
    cache = delays._Cache(str(tmp_path))
    for d in (old, new):
        cache.month("2026-12")[f"{d:%Y%m%d}0001"] = {"toc": "SN", "calls": calls}
    assert cache.run(f"{old:%Y%m%d}0001", old) is not None and cache.run(f"{new:%Y%m%d}0001", new) is None
    run = hsp.Run(f"{new:%Y%m%d}0001", new, "SN", [hsp.Call(*calls[0])])

    class Later(dt.date):
        @classmethod
        def today(cls):
            return cls(2027, 1, 20)
    monkeypatch.setattr(delays._dt, "date", Later)
    cache.keep(run, new)
    cache.save()
    monkeypatch.undo()
    assert delays._Cache(str(tmp_path)).run(run.rid, new) is not None


def test_only_the_calls_between_the_two_stations_count():
    found = stations.read(query("GTW", "VIC"), "k", opener=fake([]), folder=None)
    assert {p.loc for d in found.days for p in d.points} == {"GTW", "VIC"}      # (one run never reached Gatwick)
    assert sorted(len(d.points) for d in found.days) == [0, 2, 2, 2] and len(found.between.through) == 3


def test_each_kind_of_day_is_asked_for_and_single_weekdays_are_told_apart():
    asked = []
    days = (0, 5)                                                      # Mondays and Saturdays
    found = stations.read(query(d2=D1 + dt.timedelta(days=6), days=days), "k", opener=fake(asked), folder=None)
    assert [a[2]["days"] for a in asked if "days" in a[2]] == ["WEEKDAY", "SATURDAY"]
    assert {d.date for d in found.days} >= {D1}


def test_the_key_is_kept_protected(monkeypatch):
    from rstools import updater
    from rstools.livefeed import account
    monkeypatch.setattr(updater, "protect", lambda s: "dpapi:" + s[::-1])
    monkeypatch.setattr(updater, "unprotect", lambda s: s[len("dpapi:"):][::-1])
    with tempfile.TemporaryDirectory() as d:
        where = os.path.join(d, "livefeed.json")
        account.save_hsp_key("secret-key", where)
        with open(where, encoding="utf-8") as f:
            assert "secret-key" not in f.read()
        assert account.hsp_key(where) == "secret-key"
        account.forget(where)
        assert account.hsp_key(where) == ""


def test_timing_tools_rules_for_two_stations():
    from rstools.timetable import choices
    state = {**choices.defaults(), "mode": choices.DELAYS, "dl_by": "stations", "dl_from": "btn", "dl_to": "VIC",
             "dl_t1": "07:00", "dl_t2": "1000", "dl_d1": "02/11/2026", "dl_d2": "2026-11-27", "dl_tocs": "gx, sn",
             "dl_source": "live", "dl_compare": True, "dl_ops": "SNGX"}       # (the XML's own choices: not used)
    assert "Settings > Accounts and keys" in choices.check_delays(state, False)
    assert choices.check_delays(state, True) == ""
    q = choices.delays_query(state)
    assert q.stations == delays.Stations("BTN", "VIC", "0700", "1000", ("GX", "SN"))
    assert (q.d1, q.source, q.compare, q.operators, q.dwells) == (D1, "hsp", None, (), False)
    assert choices.name_hint(choices.DELAYS, "", "", "", "", state) == "Delays BTN to VIC 02-11-2026 to 27-11-2026"
    assert choices.name_hint(choices.DELAYS, "", "", "", "", {**state, "dl_to": ""}).startswith("Delays BTN to [to] ")
    assert choices.from_settings(choices.settings_of(state))["dl_from"] == "btn"
    assert choices.files_in_state({**state, "dl_xml": "x.xml"}) == []
    assert "HH:MM" in choices.check_delays({**state, "dl_t1": "seven"}, True)
    assert "two-letter" in choices.check_delays({**state, "dl_tocs": "Southern"}, True)


def test_cli_checks_its_flags_first():
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "TrainPlanningTools.py")
    base = [sys.executable, script, "running", "--from", "BTN", "--to", "VIC"]
    for extra, msg in ((["--times", "7-10", "--dates", "2026-11-02:2026-11-27"], "HHMM-HHMM"),
                       (["--times", "0700-1000", "--dates", "2026-11-02"], "FIRST:LAST"),
                       (["--times", "0700-1000", "--dates", "2026-11-27:2026-11-02"], "the wrong way round"),
                       (["--times", "0700-1000", "--dates", "2026-11-02:2026-11-27", "--operators", "Southern"],
                        "two-letter")):
        out = subprocess.run(base + extra, capture_output=True, text=True, check=False)
        assert out.returncode != 0 and msg in (out.stdout + out.stderr), extra


def test_the_delays_command_takes_an_xml_or_two_stations(capsys):
    import TrainPlanningTools as cli
    dates = ["--dates", "2026-11-02:2026-11-06"]
    pair = ["--from", "BTN", "--to", "VIC", "--times", "0700-1000"]
    for argv, msg in ((dates, "give the Attune XML and --trains, or two stations"), (pair[:4] + dates, "go together"),
                      (["a.xml", *pair, *dates], "not both"), ([*pair, *dates, "--source", "live"], "--source live"),
                      ([*pair, *dates, "--compare", "2026-11-09:2026-11-10"], "--compare: needs an XML"),
                      ([*pair, *dates, "--operators", "SNGX"], "two-letter")):
        with pytest.raises(SystemExit):
            cli.delays_cli(argv)
        assert msg in capsys.readouterr().err, argv


def test_waiting_after_arriving_early_is_not_dwell_over(monkeypatch):
    """As the 08:06 Brighton to Victoria on 1 December 2026: at Preston Park two minutes early and left on time is
    no time over; early and then left two minutes late is two over; late in and later out counts the difference."""
    def run(rid, ata, atd):
        calls = [hsp.Call("BTN", "", "0806", "", "0806"), hsp.Call("PRP", "0810", "0810", ata, atd),
                 hsp.Call("VIC", "0911", "", "0915", "")]
        return hsp.Run(rid, D1, "GX", calls)
    runs = [run("1", "0808", "0810"), run("2", "0808", "0812"), run("3", "0811", "0814")]
    svc = hsp.Service("BTN", "VIC", "0806", "0911", "GX", ["1", "2", "3"])
    (dwell,) = rows(delays.DWELL_HEADERS, delays.dwells(between(monkeypatch, [svc], runs, "BTN", "VIC")[1]))
    assert (dwell["Booked dwell (min)"], dwell["Over (min)"], dwell["Most over (min)"]) == (0.0, round(5 / 3, 1), 3)
    assert dwell[f"Runs {delays.LOST} min or more over"] == 2


# ------------------------------------------------------------------------------------------- audit 4
def test_an_answer_cut_off_part_way_is_asked_again(monkeypatch):
    """An answer cut off when the network drops part way (http.client's IncompleteRead, not an OSError) is asked
    again like a connection that failed, and one that never comes ends the query in words, not as an unexpected
    error."""
    import http.client
    monkeypatch.setattr(hsp, "WAIT", (0.0,))
    inner, cuts = fake([]), [1]

    def opener(req, timeout=0):
        if cuts:
            cuts.pop()
            raise http.client.IncompleteRead(b"{")
        return inner(req, timeout)
    run = hsp.details("k", "202611020001", opener)
    assert [c.crs for c in run.calls] == ["BTN", "GTW", "VIC"]

    def never(req, timeout=0):
        raise http.client.IncompleteRead(b"{")
    with pytest.raises(hsp.HspError, match="could not be reached"):
        hsp.all_details("k", ["202611020001", "202611030001"], opener=never)


def test_connects_that_time_out_end_the_query_soon(monkeypatch):
    """With no route out each connect waits for its timeout: two in a row end the query rather than five tries at
    the full timeout (about seven minutes)."""
    monkeypatch.setattr(hsp, "WAIT", (0.0,))
    asked = []

    def black_hole(req, timeout=0):
        asked.append(timeout)
        raise urllib.error.URLError(TimeoutError("timed out"))
    with pytest.raises(hsp.HspError, match="could not be reached"):
        hsp.details("k", "202611020001", black_hole)
    assert len(asked) == hsp.CONNECT_TIMEOUTS < hsp.TRIES


def test_the_quick_opener_connects_within_the_connect_timeout_then_reads_with_the_calls_own(monkeypatch):
    import http.client
    import urllib.request
    seen = []

    class Sock:
        def settimeout(self, t):
            seen.append(("read", t))

    def connect(self):                                         # (http.client's own, without the network)
        seen.append(("connect", self.timeout))
        self.sock = Sock()
    monkeypatch.setattr(http.client.HTTPConnection, "connect", connect)
    handler = next(h for h in hsp._quick_opener().handlers if isinstance(h, urllib.request.HTTPSHandler))
    monkeypatch.setattr(handler, "do_open", lambda cls, req, **kw: cls)
    conn_class = handler.https_open(None)

    class Context:
        def wrap_socket(self, sock, server_hostname=""):
            return sock
    conn = conn_class("example.invalid", timeout=hsp.TIMEOUT, context=Context())
    conn.connect()
    assert seen == [("connect", hsp.CONNECT_TIMEOUT), ("read", hsp.TIMEOUT)] and conn.timeout == hsp.TIMEOUT


def test_the_key_goes_to_hsp_only_never_on_to_a_redirect():
    """urllib copies a request's ordinary headers onto the request a redirect makes (an http:// one included)."""
    seen = []

    def opener(req, timeout=0):
        seen.append((dict(req.headers), dict(req.unredirected_hdrs)))
        return Answer(json.dumps(METRICS).encode())
    hsp.services("secret-key", "BTN", "VIC", "0700", "0759", D1, D2, "WEEKDAY", opener=opener)
    headers, unredirected = seen[0]
    assert unredirected.get("X-apikey") == "secret-key" and "secret-key" not in headers.values()


def test_answers_of_the_wrong_shape_are_passed_over():
    def opener_for(metrics, details):
        def opener(req, timeout=0):
            return Answer(json.dumps(metrics if req.full_url.endswith("serviceMetrics") else details).encode())
        return opener
    attrs = {"origin_location": "BTN", "destination_location": "VIC", "gbtt_ptd": "0706", "gbtt_pta": "0811",
             "toc_code": "GX"}
    assert hsp.services("k", "BTN", "VIC", "0700", "0759", D1, D1, "WEEKDAY", opener=opener_for({"Services": 3}, {}))\
        == []
    (svc,) = hsp.services("k", "BTN", "VIC", "0700", "0759", D1, D1, "WEEKDAY",
                          opener=opener_for({"Services": [{"serviceAttributesMetrics": {**attrs, "rids": 5}}]}, {}))
    assert svc.rids == []
    run = hsp.details("k", "1", opener_for({}, {"serviceAttributesDetails": {"rid": "1", "locations": 5}}))
    assert run.calls == []


# ------------------------------------------------------------------------------------------- audit 4 decisions
def test_a_stretch_pairs_arrival_with_arrival_and_departure_with_departure(monkeypatch):
    """Booked to the arrival but actual to the departure put the dwell into Lost. With no actual arrival the run is
    left out of that stretch; a call with no arrival at all (booked or recorded) is measured departure to
    departure."""
    def run(rid, ata, atd):
        calls = [hsp.Call("AAA", "", "0800", "", "0800"), hsp.Call("BBB", "0810", "0812", ata, atd),
                 hsp.Call("CCC", "", "0830", "", "0831"), hsp.Call("DDD", "0840", "", "0841", "")]
        return hsp.Run(rid, D1, "SN", calls)
    runs = [run("1", "0810", "0812"), run("2", "", "0812")]        # the second: only the departure recorded
    q, found = between(monkeypatch, [hsp.Service("AAA", "DDD", "0800", "0840", "SN", ["1", "2"])], runs, "AAA", "DDD")
    lost = {(r["From CRS"], r["To CRS"]): r for r in rows(stations.STRETCH_HEADERS, stations.stretches(q, found))}
    first = lost[("AAA", "BBB")]
    assert (first["Runs"], first["Booked (min)"], first["Actual (min)"], first["Lost (min)"]) == (1, 10.0, 10.0, 0.0)
    middle = lost[("BBB", "CCC")]                                  # CCC has no arrival: departure to departure
    assert (middle["Runs"], middle["Booked (min)"], middle["Actual (min)"]) == (2, 18.0, 19.0)
    assert lost[("CCC", "DDD")]["Lost (min)"] == 0.0
    assert stations._ends(hsp.Call("X", "0810", "0812", "", "0813")) == (None, None)


def test_a_date_range_without_the_chosen_days_is_explained_before_hsp_is_asked():
    mon, fri = dt.date(2026, 11, 2), dt.date(2026, 11, 6)
    assert hsp.check_query("BTN", "VIC", "0700", "1000", mon, fri, "SATURDAY") == \
        "There is no Saturday between those dates."
    assert hsp.check_query("BTN", "VIC", "0700", "1000", mon, fri, "SUNDAY") == \
        "There is no Sunday between those dates."
    sat, sun = dt.date(2026, 11, 7), dt.date(2026, 11, 8)
    assert hsp.check_query("BTN", "VIC", "0700", "1000", sat, sun, "WEEKDAY") == \
        "There is no weekday between those dates."
    assert hsp.check_query("BTN", "VIC", "0700", "1000", mon, sat, "SATURDAY") == ""
    assert hsp.check_query("BTN", "VIC", "0700", "1000", sun, sun, "SUNDAY") == ""
    from rstools.timetable import choices
    state = {**choices.defaults(), "mode": choices.DELAYS, "dl_by": "stations", "dl_from": "BTN", "dl_to": "VIC",
             "dl_t1": "0700", "dl_t2": "1000", "dl_d1": "02/11/2026", "dl_d2": "06/11/2026", "dl_days": "5"}
    assert choices.check_delays(state, True) == "There is no Saturday between those dates."
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "TrainPlanningTools.py")
    out = subprocess.run([sys.executable, script, "running", "--from", "BTN", "--to", "VIC", "--times", "0700-1000",
                          "--dates", "2026-11-02:2026-11-06", "--days", "saturday"], capture_output=True, text=True,
                         check=False)
    assert out.returncode != 0 and "There is no Saturday between those dates." in out.stdout + out.stderr


def lost_after_first(monkeypatch):
    """HSP answering the first run's details, then lost (the network gone)."""
    monkeypatch.setattr(hsp, "WAIT", (0.0,))
    inner = fake([])

    def opener(req, timeout=0):
        if req.full_url.endswith("serviceDetails") and json.loads(req.data)["rid"] != "202611020001":
            raise urllib.error.URLError("no network")
        return inner(req, timeout)
    return opener


def test_runs_read_before_hsp_was_lost_are_kept_and_the_rest_counted_missing(monkeypatch):
    monkeypatch.setattr(hsp, "WORKERS", 1)                    # (one at a time: the first run is read before the rest)
    opener = lost_after_first(monkeypatch)
    rids = ["202611020001", "202611030001", "202611020002", "202611030002"]
    got = hsp.all_details("k", rids, opener=opener)
    assert [r.rid for r in got.runs] == ["202611020001"] and got.missing == []
    assert got.unread == rids[1:] and "could not be reached" in got.ended
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        res = delays.run(query(), d, key="k", opener=opener, cache=None)
        assert res.summary.startswith("2 trains, 1 run;")
        assert res.warning.startswith("The query to HSP ended part way, so 3 runs were not read; they count as no "
                                  "arrival recorded. HSP could not be reached.")
        wb = openpyxl.load_workbook(res.path)
        notes = [str(r[0].value) for r in wb["Notes"].iter_rows() if r[0].value]
        assert ("The query to HSP ended part way, so 3 runs were not read; they count as no arrival recorded. Run "
                "the check again for complete figures.") in notes
    stop = [False]

    def stopping(req, timeout=0):
        if json.loads(req.data)["rid"] != "202611020001":
            stop[0] = True                                    # Stop pressed: nothing is kept
        return opener(req, timeout)
    with pytest.raises(hsp.HspError, match="Stopped"):
        hsp.all_details("k", rids, opener=stopping, stop=lambda: stop[0])
    with pytest.raises(hsp.HspError, match="could not be reached"):      # nothing read: as before
        hsp.all_details("k", rids[1:], opener=opener)


def test_the_command_line_says_when_the_query_ended_part_way(monkeypatch, tmp_path, capsys):
    import TrainPlanningTools as cli
    from rstools.livefeed import account
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(hsp, "WORKERS", 1)
    monkeypatch.setattr(account, "hsp_key", lambda *a: "k")
    real, opener = delays.run, lost_after_first(monkeypatch)
    monkeypatch.setattr(delays, "run", lambda *a, **k: real(*a, **k, opener=opener))
    cli.running_cli(["--from", "BTN", "--to", "VIC", "--times", "0700-0800", "--dates", "2026-11-02:2026-11-03",
                     "--out", str(tmp_path)])
    out, err = capsys.readouterr()
    assert "running is now part of delays" in err                      # (the earlier name still works)
    wb = openpyxl.load_workbook(next(tmp_path.glob("Delays BTN to VIC *.xlsx")))
    assert "Dwells" in wb.sheetnames
    assert "Warning: The query to HSP ended part way, so 3 runs were not read" in out and "Saved:" in out
def test_audit5_a_piece_that_always_times_out_ends_in_one_day_pieces():
    """Audit 5 (LM-1): a 16-minute piece cut into 15s came back whole, so a 504 on it was asked again for ever."""
    asked = []

    def opener(req, timeout=0):
        asked.append(json.loads(req.data))
        assert len(asked) < 40, "still asking"
        raise urllib.error.HTTPError(req.full_url, 504, "Gateway Timeout", {}, io.BytesIO(b""))
    with pytest.raises(hsp.HspError, match="error 504"):
        hsp.services("k", "BTN", "VIC", "0700", "0800", D1, D1 + dt.timedelta(days=6), "WEEKDAY", opener=opener)
    assert [_span(b) for b in asked] == [(7, 61), (7, 31), (7, 16), (4, 16), (2, 16), (1, 16)]
    assert all(b["from_time"] < b["to_time"] for b in asked)                # (never a single minute)
