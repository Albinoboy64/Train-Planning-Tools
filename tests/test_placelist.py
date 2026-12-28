"""The trains at chosen locations (rstools.placelist) with made-up timetables: which trains run on a date (an STP
in place of the LTP on its own dates), what is shown, the comparison, the real dwells from Live records, the
workbook, the command line's checks and Side by side. No real data."""
import datetime as dt
import os
import sys

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import placelist as PL, stationbook as SB

from test_delay_check import DAY, _t, call, keep, live_rows, plan, train

SLOW = [call("BRGHTN", dep="0700", dep_pub="0700"), call("THBDGS", arr="0725", arr_pub="0726", dep="0729",
                                                          dep_pub="0729"),
        call("GTWK", arr="0731", arr_pub="0731", dep="0732", dep_pub="0732"),
        call("CLPHMJN", arr="0757", dep="0757", stops=False, passenger=False),
        call("VICTRIC", arr="0803", arr_pub=None)]
FAST = [call("BRGHTN", dep="0700", dep_pub="0700"), call("THBDGS", arr="0725H", arr_pub="0726", dep="0726H",
                                                          dep_pub="0726"),
        call("GTWK", arr="0731", arr_pub="0731", dep="0732", dep_pub="0732"),
        call("CLPHMJN", arr="0757", dep="0757", stops=False, passenger=False),
        call("VICTRIC", arr="0803", arr_pub=None)]


def timetable():
    return plan([train("1F23BS", FAST),
                 train("1F23BT", SLOW, plan="S", start="2026-11-03", end="2026-11-03"),     # an STP for one day
                 train("5H01AA", [call("BRGHTN", dep="0900"), call("GTWK", arr="0930")], days=(0, 1, 2, 3, 4, 5))])


@pytest.fixture
def one(monkeypatch):
    monkeypatch.setattr(SB, "read_plan", lambda path: timetable())


def rows(q):
    found = PL.listing(q)
    return {label: [(r.date.day, r.headcode, r.kind, PL.hhmm(r.arr), PL.hhmm(r.dep), r.plan) for r in got]
            for label, _t, got, _o in found.tabs}


def test_each_place_lists_its_trains_with_the_stp_on_its_own_date(one):
    q = PL.Query(("x.xml",), ("Three Bridges", "CLPHMJN", "BTN"), DAY, DAY + dt.timedelta(1))
    got = rows(q)
    assert got["Three Bridges"] == [(2, "1F23", "Call", "07:25½", "07:26½", "LTP"),
                                    (3, "1F23", "Call", "07:25", "07:29", "STP")]
    assert got["Clapham Junction"] == [(2, "1F23", "Pass", "07:57", "07:57", "LTP"),
                                       (3, "1F23", "Pass", "07:57", "07:57", "STP")]
    assert got["Brighton"] == [(2, "1F23", "Call", "", "07:00", "LTP"), (2, "5H01", "Stop", "", "09:00", "LTP"),
                               (3, "1F23", "Call", "", "07:00", "STP"), (3, "5H01", "Stop", "", "09:00", "LTP")]


def test_what_is_shown_and_the_days_can_be_chosen(one):
    q = PL.Query(("x.xml",), ("Brighton",), DAY, DAY + dt.timedelta(6), weekdays=(5,), kinds=(PL.CALLS, PL.STOPS))
    assert rows(q)["Brighton"] == []                                        # (5H01 is empty stock)
    q = PL.Query(("x.xml",), ("Brighton", "CLPHMJN"), DAY, DAY, kinds=(PL.CALLS, PL.STOPS, PL.ECS))
    assert rows(q) == {"Brighton": [(2, "1F23", "Call", "", "07:00", "LTP"), (2, "5H01", "Stop", "", "09:00", "LTP")],
                       "Clapham Junction": []}
    with pytest.raises(PL.PlaceListError, match="Not found in the timetable: Nowhere"):
        PL.listing(PL.Query(("x.xml",), ("Nowhere",), DAY, DAY))


def test_the_choices_are_checked_before_anything_is_read():
    q = PL.Query(("x.xml",), ("Brighton",), DAY, DAY)
    assert PL.check_query(q) == ""
    assert PL.check_query(PL.Query(("x.xml",), (" ",), DAY, DAY)) == "Type at least one location."
    assert PL.check_query(PL.Query(("x.xml",), ("A",), DAY, DAY - dt.timedelta(1))) == \
        "The dates are the wrong way round: put the earlier date first."
    assert "one date" in PL.check_query(PL.Query(("x.xml",), ("A",), DAY, DAY + dt.timedelta(1),
                                                 compare_date=DAY))
    assert "Tick passenger" in PL.check_query(PL.Query(("x.xml",), ("A",), DAY, DAY, kinds=(PL.ECS,)))


def test_a_date_compared_names_each_change(one):
    q = PL.Query(("x.xml",), ("Three Bridges",), DAY, DAY, compare_date=DAY + dt.timedelta(1))
    found = PL.listing(q)
    (_label, _tips, mine, theirs), = found.tabs
    (a, b), = PL.pair(mine, theirs)
    cells, status = PL.compare_cells(a, b, found.name_of)
    assert status == "Changed" and cells[9] == 3.0
    assert cells[-1] == "Arrival 07:25½ → 07:25; Departure 07:26½ → 07:29; Dwell 1.0 → 4.0 min"


def test_another_timetable_compared_adds_and_removes(monkeypatch):
    new = plan([train("1F23BS", FAST), train("1F25AA", [call("BRGHTN", dep="0730"), call("GTWK", arr="0800")])])
    monkeypatch.setattr(SB, "read_plan", lambda path: new if path == "new.xml" else timetable())
    q = PL.Query(("old.xml",), ("Gatwick Airport",), DAY, DAY, compare_files=("new.xml",))
    found = PL.listing(q)
    got = [PL.compare_cells(a, b, found.name_of) for a, b in PL.pair(found.tabs[0][2], found.tabs[0][3])]
    assert [(c[0], s) for c, s in got] == [("1F23", "Same"), ("1F25", "Added"), ("5H01", "Removed")]


def test_real_dwells_come_from_the_live_records(tmp_path, one):
    keep(str(tmp_path), DAY, live_rows() + [("871F23MB02", "1F23", "GTWK", "departure", "0732", 210)])
    q = PL.Query(("x.xml",), ("Gatwick Airport",), DAY, DAY, real="live")
    found = PL.listing(q, records=str(tmp_path))
    calls = [r for r in found.tabs[0][2] if r.kind == "Call"]
    assert calls[0].real == (2.0, 2.0, 1)                # (07:33:30 less 07:31:30)
    assert found.notes[0].startswith("Real dwells from Live records: 1 run recorded on 1 date.")


def test_the_workbook_has_a_tab_a_place_and_a_count(tmp_path, one):
    q = PL.Query(("x.xml",), ("Brighton", "THBDGS"), DAY, DAY + dt.timedelta(1), operators=("Other",))
    res = PL.run(q, str(tmp_path / "out"))
    assert res.summary == "6 trains at 2 locations."
    assert os.path.basename(res.path) == "Trains – Brighton, THBDGS – 02.11.26-03.11.26.xlsx"
    wb = openpyxl.load_workbook(res.path)
    assert wb.sheetnames == ["Summary", "By Location", "Brighton", "Three Bridges"]
    ws = wb["Three Bridges"]
    head = [c.value for c in ws[3]]
    assert head[:5] == ["Date", "Day", "Train", "Operator", "Kind"] and head[13] == "Dwell (min)"
    assert [c.value for c in ws[4]][2:5] == ["1F23", "Other", "Call"] and ws.cell(4, 14).value == 1.0
    assert [c.value for c in wb["By Location"][3]][:6] == ["Brighton", 4, 2, 2, 0, 2]
    none = PL.run(PL.Query(("x.xml",), ("Brighton",), DAY, DAY, operators=("SNGX",)), str(tmp_path / "out"))
    assert none.summary == "0 trains at 1 location."


def test_a_date_outside_the_files_is_warned_of(tmp_path, monkeypatch):
    dated = timetable()
    dated.end = "2026-12-12"
    monkeypatch.setattr(SB, "read_plan", lambda path: dated)
    res = PL.run(PL.Query(("x.xml",), ("Brighton",), dt.date(2026, 12, 11), dt.date(2026, 12, 14)), str(tmp_path))
    assert res.warnings == ["The timetable covers 17/05/2026 to 12/12/2026, not every date listed: the trains of "
                            "dates outside it are missing. Add the files of the timetable that covers them."]


def test_stock_tools_reads_its_boxes_into_the_question(tmp_path):
    """Stock Tools' task since 5.0.8 (Timing Tools' before): its choices, read with the words and checks it had."""
    from cwn_compare import stock_drop
    from cwn_compare.stock_state import places_state
    from rstools.timetable import choices as C
    xml = tmp_path / "x.xml"
    xml.write_text("<x/>")
    state = places_state({"places": "Brighton; HHE", "d1": "02/11/2026", "show": "calls,ecs", "ops": "sngx"},
                         [str(xml), ""])
    q = C.places_query(state)
    assert (q.places, q.d1, q.d2, q.kinds, q.operators, q.real) == (
        ("Brighton", "HHE"), DAY, DAY, ("calls", "ecs"), ("SNGX",), "")
    assert C.places_problem(state) == ("", "")
    assert C.places_problem({**state, "pl_d1": ""})[0].startswith("Type the date")
    assert C.places_problem({**state, "pl_real": "hsp"}, has_key=False)[0].startswith("Add your Rail Data")
    # each problem names the choice it is about, for the cursor to go there
    assert C.places_problem({**state, "pl_files": ""})[1] == "files"
    assert C.places_problem({**state, "pl_compare": str(tmp_path / "gone.xml")})[1] == "compare"
    assert C.places_problem({**state, "pl_places": ""})[1] == "places"
    assert C.places_problem({**state, "pl_days": ""})[1] == "days"
    assert C.places_problem({**state, "pl_show": ""})[1] == "show"
    assert C.places_problem({**state, "pl_real": "hsp"}, has_key=False)[1] == "real"
    takes = stock_drop.BOX_TYPES["plan"]
    assert str(xml).lower().endswith(takes) and not "a.txt".endswith(takes)
    assert _t("0700") == 25200


def test_the_name_hint_shows_the_places_and_dates():
    from cwn_compare.stock_state import Fields, default_output_name
    chosen = {"places": "Brighton; HHE", "d1": "02/11/2026", "d2": "08/11/2026"}
    f = Fields(mode="places", places=chosen, berth_files={"places": ["x.xml", ""]})
    assert default_output_name(f) == "Trains – Brighton, HHE – 02.11.26-08.11.26"
    f = Fields(mode="places", places={**chosen, "d1": ""}, berth_files={"places": ["x.xml", ""]})
    assert default_output_name(f) == "Trains – [locations] – [dates]"


def test_audit5_a_train_after_midnight_is_listed_on_the_day_it_is_there(monkeypatch):
    """Stage 14 review of 4.60.0: times run from the midnight of the train's own day, so a train that set off the
    evening before and passed after midnight was missing, and one passing after midnight was listed on the day
    before, sorted last."""
    late = [call("BRGHTN", dep="2340", dep_pub="2340"), call("GTWK", arr="2410", arr_pub="2410", dep="2411",
                                                               dep_pub="2411"), call("VICTRIC", arr="2440")]
    monkeypatch.setattr(SB, "read_plan", lambda path: plan([train("1F23BS", FAST),
                                                            train("1N99AA", late, days=(0, 1, 2, 3, 4, 5, 6))]))
    found = PL.listing(PL.Query(("x.xml",), ("Gatwick Airport",), DAY, DAY))
    got = [(r.date, r.headcode, PL.hhmm(r.arr), r.run_day) for r in found.tabs[0][2]]
    assert got == [(DAY, "1N99", "00:10", DAY - dt.timedelta(1)),       # Sunday night's, on Monday, first
                   (DAY, "1F23", "07:31", DAY)]                          # Monday night's is Tuesday's


def test_audit5_real_dwells_go_to_the_version_that_ran(tmp_path, monkeypatch):
    """Stage 14 review of 4.60.0: versions alike in headcode, ends and times (one until the 1st, the next from the
    2nd) took their records by the service alone, so every day went to the first version."""
    every = (0, 1, 2, 3, 4, 5, 6)
    monkeypatch.setattr(SB, "read_plan", lambda path: plan([
        train("1F23BS", FAST, days=every, end="2026-11-01"), train("1F23BU", FAST, days=every, start="2026-11-02")]))
    keep(str(tmp_path), DAY, live_rows() + [("871F23MB02", "1F23", "GTWK", "departure", "0732", 210)])
    q = PL.Query(("x.xml",), ("Gatwick Airport",), DAY - dt.timedelta(1), DAY, real="live")
    found = PL.listing(q, records=str(tmp_path))
    real = {(r.date, r.train.id): r.real for r in found.tabs[0][2] if r.kind == "Call"}
    assert real == {(DAY - dt.timedelta(1), "1F23BS"): (None, None, 0), (DAY, "1F23BU"): (2.0, 2.0, 1)}


def test_choices_kept_on_timing_tools_before_the_move_come_across_once(monkeypatch, tmp_path):
    """A copy updated from before 5.0.8 kept the task's choices in timetable.json: Stock Tools takes them while it
    has none of its own."""
    import json
    from cwn_compare.options import Options
    from cwn_compare.stock_state import fields_from
    from rstools import branding
    monkeypatch.setenv(branding.DATA_DIR_ENV, str(tmp_path / "data"))
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "timetable.json").write_text(json.dumps(
        {"pl_places": "Brighton; HHE", "pl_d1": "02/11/2026", "pl_real": "live", "pl_files": "C:/plans/a.xml",
         "pl_compare": "", "rn_days": "WEEKDAY"}), encoding="utf-8")
    f = fields_from(Options())
    assert (f.places["places"], f.places["d1"], f.places["real"]) == ("Brighton; HHE", "02/11/2026", "live")
    assert f.berth_files["places"] == ["C:/plans/a.xml", ""]
    own = fields_from(Options(places={"places": "Hove"}))                  # (its own, once saved, win)
    assert own.places["places"] == "Hove" and own.berth_files["places"] == ["", ""]


def test_audit5_real_dwells_are_hsps_where_both_sources_hold_the_run(tmp_path, one, monkeypatch):
    """TIM-15: Live's was taken, though the delay check and this list's own rule say HSP's."""
    from rstools.livefeed import delays as DL

    def day(source, left):
        def read(*a, **k):
            versions = a[0] if source == DL.LIVE else a[1]
            s = next(v.service for v in versions if v.service.headcode == "1F23")
            return [DL.Day(s, DAY, source, [DL.Point("GTWK", True, 0, 0, 27060, 0, left=left)], 0)], 0 if (
                source == DL.LIVE) else []
        return read
    monkeypatch.setattr(DL, "live_days", day(DL.LIVE, 27090))
    monkeypatch.setattr(DL, "hsp_days", day(DL.HSP, 27240))
    q = PL.Query(("x.xml",), ("Gatwick Airport",), DAY, DAY, real="both")
    found = PL.listing(q, key="k", records=str(tmp_path))
    assert next(r for r in found.tabs[0][2] if r.headcode == "1F23").real == (3.0, 3.0, 1)


def test_the_versions_that_run_are_the_same_however_many_there_are():
    """winners works each version's rank out once (5.0.74: every pair was ranked again, 2 s for 4,000 trains);
    what runs is as the plain rule gives it."""
    from types import SimpleNamespace as NS

    from rstools import placelist as P
    from rstools.statspack.model import plan_rank
    def v(tid, plan, start):
        return NS(train=NS(id=tid, plan=plan, calls=[NS(dep=start, arr=None)]))
    on = [v("1A01AA", "LTP", 30000), v("1A01AB", "STP", 31000), v("1A01AC", "LTP", 60000), v("2B02AA", "LTP", 100),
          v("2B02AA", "DRAFT", 100), v("2B02AA", "STP", 90000), v("3C03AA", "", 0), v("3C03AB", "LTP", 0)]
    def plain(on):
        return [x for x in on if not any(
            plan_rank(w.train.plan) > plan_rank(x.train.plan) and (w.train.id == x.train.id or (
                w.train.id[:4] == x.train.id[:4] and abs(P._start(w.train) - P._start(x.train)) <= P.SAME_JOURNEY))
            for w in on)]
    got = P.winners(on)
    assert [id(x) for x in got] == [id(x) for x in plain(on)] and 0 < len(got) < len(on)
    assert P.winners([]) == [] and P.winners(on[:1]) == on[:1]


def test_a_train_at_one_place_twice_keeps_each_visits_real_dwell(tmp_path, monkeypatch):
    """A made-up train that calls at Gatwick, runs to Three Bridges and comes back through Gatwick: the first
    visit's dwell is not the second's."""
    there_and_back = [call("BRGHTN", dep="0700", dep_pub="0700"),
                      call("GTWK", arr="0731", arr_pub="0731", dep="0732", dep_pub="0732"),
                      call("THBDGS", arr="0740", arr_pub="0740", dep="0745", dep_pub="0745"),
                      call("GTWK", arr="0752", arr_pub="0752", dep="0754", dep_pub="0754"),
                      call("VICTRIC", arr="0830", arr_pub="0830")]
    monkeypatch.setattr(SB, "read_plan", lambda path: plan([train("1F23BS", there_and_back)]))
    tid = "871F23MB02"
    keep(str(tmp_path), DAY, [(tid, "1F23", "BRGHTN", "departure", "0700", 0),
                              (tid, "1F23", "GTWK", "arrival", "0731", 0),
                              (tid, "1F23", "GTWK", "departure", "0732", 60),         # stood 2 minutes
                              (tid, "1F23", "THBDGS", "arrival", "0740", 0),
                              (tid, "1F23", "THBDGS", "departure", "0745", 0),
                              (tid, "1F23", "GTWK", "arrival", "0752", 0),
                              (tid, "1F23", "GTWK", "departure", "0754", 180),        # stood 5 minutes
                              (tid, "1F23", "VICTRIC", "arrival", "0830", 0)])
    q = PL.Query(("x.xml",), ("Gatwick Airport",), DAY, DAY, real="live")
    found = PL.listing(q, records=str(tmp_path))
    assert [(PL.hhmm(r.arr), r.real) for r in found.tabs[0][2]] == [("07:31", (2.0, 2.0, 1)), ("07:52", (5.0, 5.0, 1))]
