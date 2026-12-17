"""Check running against the plan (rstools.livefeed.hsp and running) with a made-up HSP: no web calls. Two trains
from Brighton (BTN) to London Victoria (VIC) via Gatwick Airport (GTW) on two days."""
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

from rstools.livefeed import hsp, running  # noqa: E402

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
    m = lambda t: int(t[:2]) * 60 + int(t[2:])                                    # noqa: E731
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


def test_the_report_counts_arrivals_time_lost_and_dwells():
    svcs = hsp.services("k", "BTN", "VIC", "0700", "0800", D1, D2, "WEEKDAY", opener=fake([]))
    got = hsp.all_details("k", [r for s in svcs for r in s.rids], opener=fake([]))
    assert got.missing == [] and got.unread == [] and got.ended == ""
    res = running.analyse(svcs, got.runs, "BTN", "VIC")
    first, second = (dict(zip(running.TRAIN_HEADERS, r)) for r in res.by_train)
    assert (first["Booked departure"], first["Days run"], first["Arrivals recorded"], first["On time"],
            first["More than 5 min late"], first["Average min late"], first["Most min late"]) == \
        ("07:06", 2, 2, 1, 1, 3.5, 7)
    assert (second["Arrivals recorded"], second["On time"], second["No arrival recorded"]) == (1, 1, 1)
    lost = {(r[1], r[3]): dict(zip(running.STRETCH_HEADERS, r)) for r in res.stretches}
    assert list(lost) == [("BTN", "GTW"), ("GTW", "VIC")]                # in line order
    assert lost[("BTN", "GTW")]["Runs"] == 3 and lost[("BTN", "GTW")]["Booked (min)"] == 23.0
    assert lost[("GTW", "VIC")]["Lost (min)"] == round((4 - 1 - 1) / 3, 1)   # 4 lost, then 1 gained twice
    assert lost[("GTW", "VIC")]["Runs losing 2 min or more"] == 1 and lost[("GTW", "VIC")]["Most lost (min)"] == 4
    dwell = dict(zip(running.DWELL_HEADERS, res.dwells[0]))
    assert (dwell["CRS"], dwell["Runs"], dwell["Booked dwell (min)"], dwell["Over (min)"]) == ("GTW", 3, 1.0, 0.3)
    assert res.reasons == [["104", "A fire at a station", 1]] and res.runs == 3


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


def test_times_past_midnight():
    assert running._late("2358", "0003") == 5 and running._late("0002", "2359") == -3
    run = hsp.Run("1", D1, "SN", [hsp.Call("AAA", "", "2355", "", "2356"), hsp.Call("BBB", "0010", "", "0014")])
    svc = hsp.Service("AAA", "BBB", "2355", "0010", "SN", ["1"])
    res = running.analyse([svc], [run], "AAA", "BBB")
    assert dict(zip(running.STRETCH_HEADERS, res.stretches[0]))["Lost (min)"] == 3.0
    assert dict(zip(running.TRAIN_HEADERS, res.by_train[0]))["Most min late"] == 4


def test_queries_are_checked_in_plain_words():
    ok = ("BTN", "VIC", "0700", "1000", D1, D2, "WEEKDAY")
    assert hsp.check_query(*ok) == ""
    for change, msg in (((0, "Brighton"), "three-letter code"), ((1, "BTN"), "two different"),
                        ((3, "0600"), "before the first time"), ((2, "7am"), "HHMM"),
                        ((5, D1 - dt.timedelta(days=1)), "last date is before"),
                        ((5, dt.date.today()), "before today"), ((4, D2 - dt.timedelta(days=400)), "at most"),
                        ((6, "MONDAY"), "weekdays, Saturdays")):
        q = list(ok)
        q[change[0]] = change[1]
        assert msg in hsp.check_query(*q), change


def test_run_saves_the_report(monkeypatch):
    with tempfile.TemporaryDirectory() as d:
        monkeypatch.setenv("LOCALAPPDATA", d)
        path, summary, warning = running.run("k", "btn", "vic", "0700", "0800", D1, D2, "WEEKDAY", d,
                                             opener=fake([]))
        assert warning == ""
        assert os.path.basename(path) == "Running against the plan BTN-VIC 02-11-2026 to 03-11-2026.xlsx"
        assert summary.startswith("2 trains, 3 runs; most time lost")
        wb = openpyxl.load_workbook(path)
        assert wb.sheetnames == ["Running by Train", "Time Lost Between Stations", "Dwells", "Delay Reasons", "Notes"]
        notes = " ".join(str(c.value) for r in wb["Notes"].iter_rows() for c in r if c.value)
        assert hsp.SOURCE in notes and "not to be resold" in notes
        with pytest.raises(hsp.HspError, match="three-letter"):
            running.run("k", "Brighton", "VIC", "0700", "0800", D1, D2, "WEEKDAY", d, opener=fake([]))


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


def test_timing_tools_rules_for_the_running_check():
    from rstools.timetable import choices
    state = {**choices.defaults(), "mode": choices.RUNNING, "rn_from": "btn", "rn_to": "VIC", "rn_t1": "07:00",
             "rn_t2": "1000", "rn_d1": "02/11/2026", "rn_d2": "2026-11-27", "rn_tocs": "gx, sn"}
    assert "Settings > Accounts and keys" in choices.check_running(state, False)
    assert choices.check_running(state, True) == ""
    q = choices.running_inputs(state)
    assert (q["frm"], q["t1"], q["d1"], q["tocs"]) == ("BTN", "0700", D1, ["GX", "SN"])
    assert choices.name_hint(choices.RUNNING, "", "", "", "", state) == \
        "Running against the plan BTN-VIC 02-11-2026 to 27-11-2026"
    assert choices.layout(choices.RUNNING, "timetables").section == "running"
    assert choices.from_settings(choices.settings_of(state))["rn_from"] == "btn"
    assert choices.files_in_state(state) == []
    assert "HHMM" in choices.check_running({**state, "rn_t1": "seven"}, True)
    assert "two-letter" in choices.check_running({**state, "rn_tocs": "Southern"}, True)


def test_cli_checks_its_flags_first():
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "TrainPlanningTools.py")
    base = [sys.executable, script, "running", "--from", "BTN", "--to", "VIC"]
    for extra, msg in ((["--times", "7-10", "--dates", "2026-11-02:2026-11-27"], "HHMM-HHMM"),
                       (["--times", "0700-1000", "--dates", "2026-11-02"], "FIRST:LAST"),
                       (["--times", "0700-1000", "--dates", "2026-11-27:2026-11-02"], "before the first date"),
                       (["--times", "0700-1000", "--dates", "2026-11-02:2026-11-27", "--operators", "Southern"],
                        "two-letter")):
        out = subprocess.run(base + extra, capture_output=True, text=True)
        assert out.returncode != 0 and msg in (out.stdout + out.stderr), extra


def test_waiting_after_arriving_early_is_not_dwell_over():
    """As the 08:06 Brighton to Victoria on 1 December 2026: at Preston Park two minutes early and left on time is
    no time over; early and then left two minutes late is two over; late in and later out counts the difference."""
    def run(rid, ata, atd):
        calls = [hsp.Call("BTN", "", "0806", "", "0806"), hsp.Call("PRP", "0810", "0810", ata, atd),
                 hsp.Call("VIC", "0911", "", "0915", "")]
        return hsp.Run(rid, D1, "GX", calls)
    runs = [run("1", "0808", "0810"), run("2", "0808", "0812"), run("3", "0811", "0814")]
    res = running.analyse([hsp.Service("BTN", "VIC", "0806", "0911", "GX", ["1", "2", "3"])], runs, "BTN", "VIC")
    dwell = dict(zip(running.DWELL_HEADERS, res.dwells[0]))
    assert (dwell["Booked dwell (min)"], dwell["Over (min)"], dwell["Most over (min)"]) == (0.0, round(5 / 3, 1), 3)
    assert dwell[f"Runs {running.LOST} min or more over"] == 2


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
def test_a_stretch_pairs_arrival_with_arrival_and_departure_with_departure():
    """Booked to the arrival but actual to the departure put the dwell into Lost. With no actual arrival the run is
    left out of that stretch; a call with no arrival at all (booked or recorded) is measured departure to
    departure."""
    def run(rid, ata, atd):
        calls = [hsp.Call("AAA", "", "0800", "", "0800"), hsp.Call("BBB", "0810", "0812", ata, atd),
                 hsp.Call("CCC", "", "0830", "", "0831"), hsp.Call("DDD", "0840", "", "0841", "")]
        return hsp.Run(rid, D1, "SN", calls)
    runs = [run("1", "0810", "0812"), run("2", "", "0812")]        # the second: only the departure recorded
    res = running.analyse([hsp.Service("AAA", "DDD", "0800", "0840", "SN", ["1", "2"])], runs, "AAA", "DDD")
    lost = {(r[1], r[3]): dict(zip(running.STRETCH_HEADERS, r)) for r in res.stretches}
    first = lost[("AAA", "BBB")]
    assert (first["Runs"], first["Booked (min)"], first["Actual (min)"], first["Lost (min)"]) == (1, 10.0, 10.0, 0.0)
    middle = lost[("BBB", "CCC")]                                  # CCC has no arrival: departure to departure
    assert (middle["Runs"], middle["Booked (min)"], middle["Actual (min)"]) == (2, 18.0, 19.0)
    assert lost[("CCC", "DDD")]["Lost (min)"] == 0.0
    assert running._ends(hsp.Call("X", "0810", "0812", "", "0813")) == (None, None)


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
    state = {**choices.defaults(), "mode": choices.RUNNING, "rn_from": "BTN", "rn_to": "VIC", "rn_t1": "0700",
             "rn_t2": "1000", "rn_d1": "02/11/2026", "rn_d2": "06/11/2026", "rn_days": "SATURDAY"}
    assert choices.check_running(state, True) == "There is no Saturday between those dates."
    script = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "TrainPlanningTools.py")
    out = subprocess.run([sys.executable, script, "running", "--from", "BTN", "--to", "VIC", "--times", "0700-1000",
                          "--dates", "2026-11-02:2026-11-06", "--days", "saturday"], capture_output=True, text=True)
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
        path, summary, warning = running.run("k", "BTN", "VIC", "0700", "0800", D1, D2, "WEEKDAY", d, opener=opener)
        assert summary.startswith("2 trains, 1 run")
        assert warning.startswith("The query to HSP ended part way, so 3 runs were not read; they count as no "
                                  "arrival recorded. HSP could not be reached.")
        wb = openpyxl.load_workbook(path)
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
    real, opener = running.run, lost_after_first(monkeypatch)
    monkeypatch.setattr(running, "run", lambda *a, **k: real(*a, **k, opener=opener))
    cli.running_cli(["--from", "BTN", "--to", "VIC", "--times", "0700-0800", "--dates", "2026-11-02:2026-11-03",
                     "--out", str(tmp_path)])
    out = capsys.readouterr().out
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
