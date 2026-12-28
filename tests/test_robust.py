"""The robustness checks (rstools.robust, rstools.robustreport) on a made-up plan and made-up Live records.

The plan, Mondays to Fridays from 13/12/2026:
- 1A01 Brighton 07:00, Haywards Heath 07:15/07:16, London Victoria 08:00 (platform 15) on diagram BI1, which turns
  back as 1B01 at 08:05: 5 minutes for a 4-minute turnaround.
- 1A03 Brighton 07:08, Haywards Heath 07:23/07:24, Clapham Junction 08:00/08:01, Victoria 08:06 (platform 15) on
  BI2, back as 1B03 at 09:30.
- 2D10 Haywards Heath 07:20 to Lewes 07:40: a 5-minute connection from 1A01 (the minimum connection time drafted).

The records, Monday 14 to Friday 18 December: 1A01 reaches Haywards Heath 3 minutes late on Monday and Tuesday
(the connection missed) and Victoria 3 minutes late Monday to Thursday, so 1B01 leaves 2 minutes late; 1A03, due in
behind it, loses 3 minutes from Clapham Junction and arrives just after 1B01 leaves (held outside)."""
import datetime as dt
import json
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rstools import robust as R
from rstools.livefeed import delays as D
from rstools.livefeed.model import Movement
import test_berthing as B

WEEKDAYS = "NNYYYYYNN"
DAYS = [dt.date(2026, 12, 14) + dt.timedelta(n) for n in range(5)]


def _t(mins):
    return f"{mins // 60:02d}:{mins % 60:02d}:00"


def write_plan(folder, name="plan.xml", back_1b01=485, back_1b03=570):
    """The plan; `back_1b01` / `back_1b03`: when 1B01 and 1B03 leave Victoria (minutes after midnight)."""
    os.makedirs(folder, exist_ok=True)
    trains = [
        B.train("1A01BS", "1", [("BRGHTN", _t(420), "HYWRDSH", _t(435), "4", "1"),
                                ("HYWRDSH", _t(436), "VICTRIC", _t(480), "1", "15")], WEEKDAYS),
        B.train("1B01BS", "2", [("VICTRIC", _t(back_1b01), "BRGHTN", _t(back_1b01 + 60), "15", "4")], WEEKDAYS),
        B.train("1A03BS", "3", [("BRGHTN", _t(428), "HYWRDSH", _t(443), "4", "1"),
                                ("HYWRDSH", _t(444), "CLPHMJN", _t(480), "1", "13"),
                                ("CLPHMJN", _t(481), "VICTRIC", _t(486), "13", "15")], WEEKDAYS),
        B.train("1B03BS", "4", [("VICTRIC", _t(back_1b03), "BRGHTN", _t(back_1b03 + 60), "15", "4")], WEEKDAYS),
        B.train("2D10BS", "5", [("HYWRDSH", _t(440), "LEWES", _t(460), "2", "1")], WEEKDAYS)]
    diagrams = [
        B.diagram(1, "377/4", [("BRGHTN", _t(420), "VICTRIC", _t(480), "1A01BS", "1", []),
                               ("VICTRIC", _t(back_1b01), "BRGHTN", _t(back_1b01 + 60), "1B01BS", "2", [])],
                  "Stabld", days=WEEKDAYS),
        B.diagram(2, "377/4", [("BRGHTN", _t(428), "VICTRIC", _t(486), "1A03BS", "3", []),
                               ("VICTRIC", _t(back_1b03), "BRGHTN", _t(back_1b03 + 60), "1B03BS", "4", [])],
                  "Stabld", days=WEEKDAYS),
        B.diagram(3, "377/4", [("HYWRDSH", _t(440), "LEWES", _t(460), "2D10BS", "5", [])], "Stabld",
                  days=WEEKDAYS)]
    path = os.path.join(folder, name)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(B.xml(trains, diagrams))
    return path


def _keep(folder, day, rows):
    """Live records for a day: (train ID, headcode, TIPLOC, event, planned minutes, seconds late)."""
    b = D.midnight(day)
    with open(os.path.join(folder, f"trust-{day.isoformat()}.jsonl"), "w", encoding="utf-8") as fh:
        for tid, head, tip, event, planned, late in rows:
            m = Movement(tid, head, tip, "1", event, b + planned * 60 + late, b + planned * 60, round(late / 60))
            fh.write(json.dumps(vars(m)) + "\n")


def write_records(folder):
    os.makedirs(folder, exist_ok=True)
    for n, day in enumerate(DAYS):
        hhe = 180 if n < 2 else 0
        vic = 180 if n < 4 else 0
        out = 120 if n < 4 else 0
        held = 180 if n < 4 else 0
        tag = f"{n}"
        _keep(folder, day, [
            (f"871A01MB0{tag}", "1A01", "BRGHTN", "departure", 420, 0),
            (f"871A01MB0{tag}", "1A01", "HYWRDSH", "arrival", 435, hhe),
            (f"871A01MB0{tag}", "1A01", "HYWRDSH", "departure", 436, hhe),
            (f"871A01MB0{tag}", "1A01", "VICTRIC", "arrival", 480, vic),
            (f"871B01MB0{tag}", "1B01", "VICTRIC", "departure", 485, out),
            (f"871B01MB0{tag}", "1B01", "BRGHTN", "arrival", 545, out),
            (f"871A03MB0{tag}", "1A03", "BRGHTN", "departure", 428, 0),
            (f"871A03MB0{tag}", "1A03", "HYWRDSH", "arrival", 443, 0),
            (f"871A03MB0{tag}", "1A03", "HYWRDSH", "departure", 444, 0),
            (f"871A03MB0{tag}", "1A03", "CLPHMJN", "arrival", 480, 0),
            (f"871A03MB0{tag}", "1A03", "CLPHMJN", "departure", 481, 0),
            (f"871A03MB0{tag}", "1A03", "VICTRIC", "arrival", 486, held),
            (f"872D10MB0{tag}", "2D10", "HYWRDSH", "departure", 440, 0),
            (f"872D10MB0{tag}", "2D10", "LEWES", "arrival", 460, 0)])


def make_smoke(folder):
    """The smoke list's robustness runs: the made-up plan, a new plan and Live records in folder/robust."""
    here = os.path.join(folder, "robust")
    write_plan(here)
    write_plan(here, "new.xml", back_1b01=492, back_1b03=492)
    write_records(os.path.join(here, "records"))


@pytest.fixture
def data(tmp_path, monkeypatch):
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    write_plan(str(tmp_path))
    write_records(str(tmp_path / "records"))
    return tmp_path


def _query(tmp, check, **kw):
    kw.setdefault("dates", (DAYS[0], DAYS[-1]))
    return R.Query((str(tmp / "plan.xml"),), check, weekdays=(0, 1, 2, 3, 4), records=str(tmp / "records"), **kw)


def _run(tmp, check, **kw):
    return R.run_check(_query(tmp, check, **kw), where=str(tmp / "data"))


def test_a_tight_turnaround_is_too_late_four_days_in_five(data):
    rep = _run(data, "turnarounds")
    x = next(x for x in rep.links if x.inbound.headcode == "1A01")
    assert (x.kind, x.outbound.headcode, x.gap, x.least, x.least_from) == ("Turnaround", "1B01", 300, 240, "Assumed")
    assert len(x.samples) == 5 and x.fails == 4 and x.fail_share == 0.8
    assert x.knock_total == 4 * 120                      # 3 min late + 4 min turnaround = 2 min after 08:05
    assert [s[3] for s in x.samples] == [120, 120, 120, 120, 0]     # how late 1B01 really left
    assert x.needed == 180 + 240                         # nine days in ten: 3 minutes late, plus the turnaround
    assert R.ranked_links(rep.links)[0] is x
    roomy = next(x for x in rep.links if x.inbound.headcode == "1A03")
    assert roomy.fails == 0


def test_a_new_plan_s_turnarounds_are_estimated_from_the_old_running(data):
    write_plan(str(data), "new.xml", back_1b01=492, back_1b03=492)
    rep = _run(data, "turnarounds", new_xmls=(str(data / "new.xml"),))
    got = {(c.what.inbound.headcode, c.status): c for c in rep.compared}
    looser = got[("1A01", "Looser")]
    assert (looser.old_fail, looser.new_fail, looser.new_gap) == (0.8, 0.0, 720)
    tighter = got[("1A03", "Tighter")]                   # 1A03's unit now leaves at 08:12: 6 minutes, not 84
    assert tighter.new_fail == 0.8                       # 08:06 + 3 late + 4 turnaround = 08:13, a minute late


def test_a_connection_missed_twice_in_five_days(data):
    rep = _run(data, "connections")
    assert [s.crs for s in rep.stations][:3] == ["CLJ", "ECR", "GTW"]
    assert os.path.exists(data / "data" / "robustness_rules" / "interchanges.csv")
    c = next(c for c in rep.connections if (c.a.headcode, c.b.headcode) == ("1A01", "2D10"))
    assert (c.station.crs, c.gap, c.station.mct) == ("HHE", 300, 300)
    assert c.serves == ("LWS",)                         # (by CRS, else TIPLOC)
    assert [c.outcome(s) for s in c.samples] == ["missed", "missed", "probably", "probably", "probably"]
    assert c.share("missed") == 0.4
    assert c.next_gap is None and c.extra_wait == 0.4 * R.NEXT_MOST / 60    # no later train to Lewes
    assert c.needed == 180 + 300
    assert R.ranked_connections(rep.connections)[0] is c


def test_the_interchange_list_is_the_owner_s_to_change(data):
    folder = data / "data" / "robustness_rules"
    folder.mkdir(parents=True)
    (folder / "interchanges.csv").write_text(
        "Station,CRS,Minimum connection (minutes),Longest wait (minutes),Source,Confirmed\n"
        "Haywards Heath,HHE,2,30,Owner,Yes\n", encoding="utf-8")
    rep = _run(data, "connections")
    assert [(s.crs, s.mct, s.confirmed) for s in rep.stations] == [("HHE", 120, True)]
    c = rep.connections[0]
    assert [c.outcome(s) for s in c.samples] == ["probably", "probably", "made", "made", "made"]


def test_a_train_held_outside_a_platform_is_found(data):
    rep = _run(data, "platforms")
    assert len(rep.held) == 4
    h = rep.held[0]
    assert (h.first.train.headcode, h.first.out.headcode, h.then.train.headcode) == ("1A01", "1B01", "1A03")
    assert (h.then.crs, h.then.plat, h.then.lost, h.minutes) == ("VIC", "15", 180, 1.0)
    row = next(r for r in rep.platforms if r.crs == "VIC")
    assert (row.hour, row.held, row.held_minutes, row.platforms) == (8, 4, 4.0, {"15": 4.0})


def test_a_new_plan_s_tight_platform_is_listed(data):
    write_plan(str(data), "new.xml", back_1b01=487)
    rep = _run(data, "platforms", new_xmls=(str(data / "new.xml"),))
    assert rep.risks == []                               # 1A01's unit has no usual overstay at Victoria


def test_the_replay_is_checked_against_real_running_first(data):
    rep = _run(data, "replay", dates=(DAYS[0], DAYS[-1]))
    assert rep.fit is not None and rep.fit.pairs > 0
    one = next(r for res in rep.own for r in res.runs if r.train.headcode == "1B01" and r.date == DAYS[0])
    assert one.from_unit == 120                          # 1A01's 3 minutes, less the minute to spare
    passed = {k[1:3]: v for res in rep.own for k, v in res.passed.items()}
    assert passed[("1A01", "1B01")] == 8.0               # 2 minutes on each of four days


def test_the_replay_carries_a_new_plan_s_trains_and_crew(data):
    from rstools.crew import compendium
    compendium.save({"crew_work": [
        {"Print": "p", "Depot": "BTN", "Turn": "101", "Days": "SX", "Train": "1A01", "Leaves": "Victoria",
         "Leaves at": "08:00", "Leaves TIPLOC": "VICTRIC", "Source": "Crew prints"},
        {"Print": "p", "Depot": "BTN", "Turn": "101", "Days": "SX", "Train": "1B03", "Joins": "Victoria",
         "Joins at": "08:02", "Joins TIPLOC": "VICTRIC", "Source": "Crew prints"}]}, str(data / "data" / "crew_rules"))
    write_plan(str(data), "new.xml", back_1b01=492, back_1b03=482)
    rep = _run(data, "replay", new_xmls=(str(data / "new.xml"),))
    assert rep.crews == 0 and rep.crew_rows == 2         # the crew's 1B03 at 08:02 is the new plan's only
    assert sum(len(r.runs) for r in rep.new) == 5 * 5
    crew = {k: v for res in rep.new for k, v in res.crew_passed.items()}
    assert crew == {"BTN 101: 1A01 to 1B03": 4.0}        # 1A01 in at 08:03 four days, its crew due out at 08:02
    b03 = [r for res in rep.new for r in res.runs if r.train.headcode == "1B03"]
    assert sorted(r.from_crew for r in b03) == [0, 60, 60, 60, 60]


def _crew_prints(data, join="1B01", at="08:05"):
    """A crew print: turn BTN 101 brings 1A01 into Victoria at 08:00 and works `join` out at `at`."""
    from rstools.crew import compendium
    compendium.save({"crew_work": [
        {"Print": "p", "Depot": "BTN", "Turn": "101", "Days": "SX", "Train": "1A01", "Leaves": "Victoria",
         "Leaves at": "08:00", "Leaves TIPLOC": "VICTRIC", "Source": "Crew prints"},
        {"Print": "p", "Depot": "BTN", "Turn": "101", "Days": "SX", "Train": join, "Joins": "Victoria",
         "Joins at": at, "Joins TIPLOC": "VICTRIC", "Source": "Crew prints"}]}, str(data / "data" / "crew_rules"))


def test_a_crew_changeover_is_measured_like_a_turnaround(data):
    """1A01's crew has 2 minutes at Victoria to take out 1B01: 1A01 is 3 minutes late four days in five."""
    write_plan(str(data), back_1b01=482)
    _crew_prints(data, "1B01", "08:02")
    rep = _run(data, "crew")
    assert rep.crew_rows == 2 and len(rep.links) == 1
    x = rep.links[0]
    assert (x.inbound.headcode, x.outbound.headcode, x.units, x.gap, x.least) == ("1A01", "1B01", ("BTN 101",),
                                                                                    120, 0)
    assert len(x.samples) == 5 and x.fails == 4 and x.knock_total == 4 * 60
    assert x.needed == 180                               # nine days in ten: 3 minutes late, no walk
    assert x.after == ""                                 # 1A01 follows no unit turnaround


def test_a_crew_check_needs_the_crew_prints(data):
    with pytest.raises(R.RobustError, match="Read crew prints"):
        _run(data, "crew")


def test_a_changeover_after_a_tight_turnaround_is_marked():
    class T:
        def __init__(self, key):
            self.key, self.headcode = key, key
    a, b, c = T("1A01"), T("1B01"), T("2C01")
    unit = R.Link("", "VICTRIC", a, b, 480, 482, "Turnaround", ("1",), (), {0}, 240, "Assumed",
                  [(DAYS[n], 0, 120, None) for n in range(5)])
    crew = R.Link("", "BRGHTN", b, c, 540, 545, "Changeover", ("BTN 101",), (), {0}, 0, "Same place")
    R.mark_after_tight([crew], [unit])
    assert crew.after == "VICTRIC"
    crew.after = ""
    R.mark_after_tight([crew], [])
    assert crew.after == ""


def test_major_disruption_days_are_counted_not_measured():
    day = dt.date(2026, 12, 14)
    svc = D.Service("1A01", "A", "B", 0, 0)
    late = [D.Day(svc, day, D.LIVE, [], 1200)] * 3 + [D.Day(svc, day, D.LIVE, [], 0)] * 17
    assert R.disrupted_days(late) == {day}
    assert R.disrupted_days(late[2:]) == set()          # 1 of 18: ordinary
    assert R.disrupted_days(late[:10]) == set()         # too few runs to judge


def test_the_report_says_whose_turnaround_was_used_at_london_bridge():
    """(26 Dec 2026, the owner) The TPR's suburban figure there is for Southern Metro trains only, told by their
    headcodes, and the report lists them for the planner to check."""
    from rstools.crowding import METRO_STARTS, Margins
    margins = Margins(name=str, tprs=("made up",))
    margins.used_metro = {"LNDNBDC": 13.0}
    said = R.turn_notes(margins, [], lambda _loc: "London Bridge")
    assert any(s.startswith("At London Bridge the TPR's suburban turnaround (13 minutes)") for s in said)
    assert all(start in said[-1] for start in METRO_STARTS)
    margins.used_metro = {}
    assert not any("Southern Metro" in s for s in R.turn_notes(margins, [], str))


def test_bad_queries_are_refused_in_plain_words():
    q = R.Query(("a.xml",), "replay", source="hsp")
    assert "every train" in R.check_query(q)
    assert "no platforms" in R.check_query(R.Query(("a.xml",), "platforms", source="both"))
    assert "Choose a check" in R.check_query(R.Query(("a.xml",), "other"))
    assert R.check_query(R.Query((), "turnarounds")).startswith("Choose the Attune XML")


def test_the_replay_s_default_dates_are_the_last_rail_period():
    from rstools import raildate
    d1, d2 = R.default_dates("replay", dt.date(2026, 12, 16))
    assert raildate.rail_date(d1).period == raildate.rail_date(dt.date(2026, 12, 16)).period - 1
    assert (d2 - d1).days == 27
    assert R.default_dates("turnarounds", dt.date(2026, 12, 16)) == (dt.date(2026, 11, 18), dt.date(2026, 12, 15))


@pytest.mark.parametrize("check", R.CHECKS)
def test_each_check_writes_a_word_report_and_a_workbook(data, check):
    import openpyxl

    from rstools import robustreport as RR
    write_plan(str(data), "new.xml", back_1b01=492, back_1b03=492)
    _crew_prints(data)
    q = _query(data, check, new_xmls=(str(data / "new.xml"),))
    done = RR.run(q, str(data), where=str(data / "data"))
    assert done.path == str(data / f"{R.CHECK_TITLES[check]} – plan.docx")
    assert os.path.exists(done.workbook) and done.summary
    wb = openpyxl.load_workbook(done.workbook)
    assert wb.sheetnames[-1] == "Notes"


@pytest.mark.parametrize("check", R.CHECKS)
def test_each_check_lists_every_row_the_worst_first(data, check):
    """The workbook's main table holds every row of the check, the worst first: the turnaround too late four days in
    five, the connection missed two days in five."""
    from rstools import robustreport as RP
    _crew_prints(data)
    rep = R.run_check(_query(data, check), "", lambda m: None)
    title, table, _widths = RP.workbook_sheets(rep)[0]
    if check == "turnarounds":
        assert title == "All Turnarounds" and table.rows[0][14] == 80 and len(table.rows) == len(rep.links)
    elif check == "connections":
        assert title == "All Connections" and 40 in [r[15] for r in table.rows]
        assert len(table.rows) == len(rep.connections)
    elif check == "crew":
        assert title == "All Changeovers" and len(table.rows) == len(rep.links)
    elif check == "platforms":
        assert title == "By Station and Hour" and len(table.rows) == len(rep.platforms)
    elif check == "replay":
        assert table.rows and RP.accuracy_paras(rep)


def test_timing_tools_choices_make_the_query_and_place_dropped_files(tmp_path):
    """The task's own choices: the query the page's state gives, files dropped on the page sent to their boxes,
    and what stops a run."""
    import datetime as dt
    from rstools.timetable import choices as C
    plan, new, tpr = (str(tmp_path / n) for n in ("plan.xml", "new.xml", "tpr.pdf"))
    for p in (plan, new, tpr):
        open(p, "w").close()
    placed = C.place_robust([plan, new, tpr])
    assert placed.files == {"xml": plan, "new": new, "tprs": tpr}
    assert C.place_robust([new], have_xml=True).files == {"new": new}
    assert C.place_robust([tpr], "xml").warning == C.RB_DROP
    state = {**C.defaults(), "mode": C.ROBUST, "rb_xml": plan, "rb_new": new, "rb_check": "replay",
             "rb_d1": "14/12/2026", "rb_d2": "18/12/2026", "rb_days": "01"}
    q = C.robust_query(state)
    assert q.xmls == (plan,) and q.new_xmls == (new,) and q.check == "replay" and q.weekdays == (0, 1)
    assert q.dates == (dt.date(2026, 12, 14), dt.date(2026, 12, 18)) and q.source == "live"
    assert C.check_robust(state) == ""
    assert "choose Live records" in C.check_robust({**state, "rb_source": "hsp"}, True)
    assert "Rail Data Marketplace key" in C.check_robust({**state, "rb_check": "turnarounds", "rb_source": "hsp"},
                                                          False)
    assert C.check_robust({**state, "rb_xml": ""}).startswith("Choose the")
    assert "wrong way round" in C.check_robust({**state, "rb_d1": "19/12/2026"})
    assert C.name_hint(C.ROBUST, "", "", "", "", state) == "Replay of last period's delays – plan"
    assert C.from_settings({"timing": state}) is not None


def test_audit5_two_parts_links_between_the_same_headcodes_are_each_compared_with_their_own():
    """TIM-14: links were matched by place and headcodes alone, so a part's link could take another part's times."""
    from types import SimpleNamespace as NS

    def link(part, arr, dep, late):
        t = [NS(key=f"{part}{h}", headcode=h, stops=[]) for h in ("1A01", "1B01")]
        return R.Link(part, "VICTRIC", *t, arr, dep, "Turnaround", ("BI1",), ("377/4",), {0}, 240, "Assumed",
                      samples=[(D, late, 0, None) for D in DAYS])
    old = [link("May", 28800, 29400, 0), link("Dec", 36000, 36300, 600)]
    got = R.compare_links(old, [link("New", 28800, 29400, 0)], {}, NS(ordinary=[], day=None))
    assert [(c.status, c.old_gap, c.new_fail) for c in got] == [("Same", 600, 0.0)]
    assert old[0].key == old[1].key and old[0].timed != old[1].timed


def test_audit5_stop_during_the_replay_saves_no_report(data):
    """TIM-4: a replay stopped part way saved a report that read as complete."""
    from rstools import robustreport
    with pytest.raises(Exception, match="Stopped"):
        robustreport.run(_query(data, "replay", dates=(DAYS[0], DAYS[-1])), str(data), "r", stop=lambda: True)
    assert not [f for f in os.listdir(data) if f.startswith("r.")]


def test_a_crews_walk_between_two_places_is_found_by_their_names():
    """The walking times name their places; they were looked up by TIPLOC, so no walk was ever found and a changeover
    between two places was measured as one at the same place."""
    from rstools import crewstands as CS
    stations = {"DALE": ("Dale", 0.0, 0.0), "MOOR": ("Moor", 900.0, 0.0)}
    names = {"DALE": "Dale", "MOORUS": "Moor Up Sdgs", "MOORSD": "Moor Sdgs", "FENCHS": "Fen C.H.S."}
    walks = CS.Walks([{"From": a, "To": b, "Minutes": m} for a, b, m in (
        ("Dale Platforms", "Moor Platforms", "9"), ("Dale Room", "Moor Up Sidings", "20"),
        ("Moor Platforms", "Moor Up Sidings", "6"), ("Moor Platforms", "Moor Down Sidings", "8"),
        ("Moor Platforms", "Fen Carriage Sidings", "12"))], [], stations)
    assert walks.across("DALE", "1", "MOOR", "2", names) == 9.0
    assert walks.across("MOORUS", "", "MOOR", "2", names) == 6.0                        # either way round
    assert walks.across("MOOR", "2", "MOORSD", "", names) is None                       # Up or Down: they differ
    assert walks.across("DALE", "1", "MOORUS", "", names) is None                       # from the room, not a platform
    assert walks.across("MOOR", "2", "FENCHS", "", names) == 12.0


def test_a_changeover_between_two_places_takes_the_listed_walk(data):
    """1A01's crew leaves it at Haywards Heath and joins 1B01 at Victoria; a train it only prepares between is no
    part of the changeover."""
    from rstools.crew import compendium
    turn = {"Print": "p", "Depot": "BTN", "Turn": "101", "Days": "SX", "Source": "Crew prints"}
    work = [{**turn, "Train": "1A01", "Leaves": "Hay Hth", "Leaves at": "07:15", "Leaves TIPLOC": "HYWRDSH"},
            {**turn, "Train": "1A03", "Prep": "PP", "Joins": "Hay Hth", "Joins at": "07:24",
             "Joins TIPLOC": "HYWRDSH"},
            {**turn, "Train": "1B01", "Joins": "Victoria", "Joins at": "08:05", "Joins TIPLOC": "VICTRIC"}]
    where = str(data / "data" / "crew_rules")
    compendium.save({"crew_work": work, "walking": [
        {"From": "Haywards Heath Platforms", "To": "Victoria Platforms", "Minutes": "45", "Source": "b"}]}, where)
    x, = _run(data, "crew").links
    assert (x.inbound.headcode, x.outbound.headcode, x.least, x.least_from) == ("1A01", "1B01", 45 * 60,
                                                                               "Walking times")
    compendium.save({"walking": []}, where)
    x, = _run(data, "crew").links
    assert (x.least, x.least_from) == (0, "No walk listed")


def test_crw9_a_changeover_between_two_choices_of_work_is_not_measured(data):
    """A turn that works 1A01 or else 1B01 has no changeover between them; nor have two versions of a turn."""
    from rstools.crew import compendium
    where = str(data / "data" / "crew_rules")
    _crew_prints(data)
    work = compendium.load(where)["crew_work"]
    assert len(_run(data, "crew").links) == 1
    compendium.save({"crew_work": [dict(work[0], Choice="1 A"), dict(work[1], Choice="1 B")]}, where)
    assert not _run(data, "crew").links
    compendium.save({"crew_work": [dict(work[0], From="14/12/26"), dict(work[1], From="01/02/27")]}, where)
    assert not _run(data, "crew").links


def _between_platforms(data, walking, own=()):
    """1A03 comes into Clapham Junction's platform 13 at 08:00 and its crew takes 1A01, which left there from 1."""
    from rstools.crew import compendium, turnsplits
    from rstools.crew.prints import Step, Time, Version

    def at(t):
        return None if t is None else Time(int(t[:2]) * 3600 + int(t[3:]) * 60, False, False)
    which = {"Print": "p", "Depot": "BTN", "Turn": "101", "Days": "SX", "Source": "Crew prints"}
    kept = {"walking": walking, "crew_work": [
        {**which, "Train": "1A01", "Leaves": "Hheath", "Leaves at": "07:15", "Leaves TIPLOC": "HYWRDSH"},
        {**which, "Train": "2D10", "Joins": "Hheath", "Joins at": "07:20", "Joins TIPLOC": "HYWRDSH"}]}
    if own:
        steps = [("", "Btn", None, "07:00", "1A01"), ("", "Hheath", "07:15", None, ""), *own,
                 ("", "Hheath", None, "07:20", "2D10"), ("", "Lewes", "07:40", None, "")]
        v = Version("LTP", "BTN", "", "101", "DVR", "SX",
                    steps=[Step(act=a, place=p, arr=at(x), dep=at(d), train=t) for a, p, x, d, t in steps])
        kept["crew_turns"] = [{**which, "Plan": "LTP", "Work": turnsplits.work_of(v)}]
    compendium.save(kept, str(data / "data" / "crew_rules"))
    x, = _run(data, "crew").links
    return x.least, x.least_from


def test_a_crew_changing_platform_needs_the_walk_or_what_the_compendium_allows(data):
    """1A01 comes into platform 1 at Haywards Heath and 2D10 leaves from 2: it was the same place, with no walk."""
    from rstools.crewstands import NOT_LISTED
    listed = {"From": "Haywards Heath Platform 1", "To": "Haywards Heath Platform 2", "Minutes": "4"}
    room = {"From": "Haywards Heath Platform 1", "To": "Haywards Heath Mess Room", "Minutes": "3", "Source": "c"}
    allowed = {"From": NOT_LISTED, "To": "", "Minutes": "5", "Source": "c"}
    assert _between_platforms(data, [listed]) == (240, "Walking times")
    assert _between_platforms(data, [room, allowed]) == (300, "Compendium's allowance for a walk not listed")
    assert _between_platforms(data, []) == (0, "No walk listed")


def test_a_crew_changeover_takes_the_turns_own_journey(data):
    from rstools import robustreport as RP
    cab = [("TAXI", "Hheath", None, "07:16", ""), ("", "Hheath", "07:18", None, "")]
    assert _between_platforms(data, [], cab) == (120, "Taxi, 2 min")
    ride = [("PASS", "Hheath", None, "07:17", "2Y20"), ("", "Hheath", "07:19", None, "")]
    assert _between_platforms(data, [], ride) == (180, "PASS on 2Y20")
    row = RP.crew_row(_run(data, "crew").links[0], str)
    assert len(row) == len(RP.CREW_HEAD) and row[RP.CREW_HEAD.index("Walk or journey")] == "PASS on 2Y20"


def test_a_train_at_a_place_twice_has_each_visits_own_platform_and_departure(monkeypatch):
    """A recorded stay takes the platform and booked departure of that visit's call (5.0.74: the first call's were
    given to both, so a train on time at its second call showed a long overstay)."""
    import datetime as dt
    from types import SimpleNamespace as NS

    from rstools import robust as R
    from rstools.livefeed import delays as DL
    from rstools.statspack import loadings
    call = lambda loc, arr, dep, plat: NS(loc=loc, arr=arr, dep=dep, plat=plat)
    calls = [call("AAA", None, 36000, "3"), call("BBB", 36600, 36660, "1"), call("CCC", 37200, 37260, "2"),
             call("BBB", 37800, 37860, "2"), call("DDD", 38400, None, "1")]
    assert [R._call_at(calls, "BBB", n).plat for n in (0, 1, 2)] == ["1", "2", "2"]
    assert R._call_at(calls, "ZZZ", 0) is None
    train = NS(key="t", version=NS(train=NS(calls=calls)))
    point = lambda c: DL.Point(c.loc, True, None, c.arr if c.arr is not None else c.dep,
                               c.arr if c.arr is not None else c.dep, 0, left=c.dep)
    day = dt.date(2031, 3, 4)
    runs = NS(ordinary=[day], day=lambda t, d: NS(source=DL.LIVE, points=[point(c) for c in calls]))
    monkeypatch.setattr(loadings, "tiploc_crs", lambda: {"BBB": "BBB", "CCC": "CCC"})
    got = [(s.crs, s.plat, s.booked_arr, s.booked_dep, s.over) for s in R.stays([NS(trains=[train])], [], runs)]
    assert got == [("BBB", "1", 36600, 36660, 0), ("CCC", "2", 37200, 37260, 0), ("BBB", "2", 37800, 37860, 0)]


def _crew_train(head, loc, arr=None, dep=None):
    from types import SimpleNamespace as NS
    return NS(headcode=head, key=head, weekdays=(0, 1, 2, 3, 4), stops=[],
              version=NS(train=NS(calls=[NS(loc=loc, arr=arr, dep=dep, plat="1")])))


def test_a_changeover_after_midnight_is_timed_on_the_trains_own_clocks(data):
    """(5.0.75, all invented) A turn's clock runs on from its sign-on and a train's from its own start: turn BTN 201,
    signing on after midnight, leaves 1N01 at 00:50, a train that set off before midnight (24:50 on its own
    clock), and joins 1N02 at 01:05. The link was kept on the turn's clock, a day out from 1N01's real running.
    BTN 202 joins a train that starts after midnight, of the next date: one day's running cannot measure it."""
    from types import SimpleNamespace as NS
    from rstools.crew import compendium

    def turn(n, a, b):
        return [{"Print": "p", "Depot": "BTN", "Turn": n, "Days": "SX", "Train": a, "Leaves": "Victoria",
                 "Leaves at": "00:50", "Leaves TIPLOC": "VICTRIC", "Source": "Crew prints"},
                {"Print": "p", "Depot": "BTN", "Turn": n, "Days": "SX", "Train": b, "Joins": "Victoria",
                 "Joins at": "01:05", "Joins TIPLOC": "VICTRIC", "Source": "Crew prints"}]
    compendium.save({"crew_work": turn("201", "1N01", "1N02") + turn("202", "1N01", "1N03")},
                    str(data / "data" / "crew_rules"))
    day = 86400
    part = NS(trains=[_crew_train("1N01", "VICTRIC", arr=day + 3000), _crew_train("1N02", "VICTRIC", dep=day + 3900),
                      _crew_train("1N03", "VICTRIC", dep=3900)])
    links, rows = R.crew_links([part], str(data / "data"))
    assert rows == 4
    assert [(c.turn, c.a.headcode, c.b.headcode, c.leave, c.join) for c in links] == [
        ("BTN 201", "1N01", "1N02", day + 3000, day + 3900)]


def test_a_run_with_a_report_missing_keeps_its_sections_delay_in_the_replay():
    """(5.0.75, invented) A run recorded at its first and last places only lost 5 minutes between them. Replayed
    over the three places the route has, the plan that ran's own train kept none of it."""
    inc = R.Incidents()
    inc.lost[("AAA", "CCC")] = 300
    inc.at["CCC"] = 300
    route = [("AAA", 0), ("BBB", 600), ("CCC", 1200)]
    late = 0
    for (p1, _w1), (p2, _w2) in zip(route, route[1:]):
        late = max(0, late + inc.lost.get((p1, p2), inc.at.get(p2, 0)))
    assert late == 300
    import inspect
    code = inspect.getsource(R.replay)
    assert "inc.at.get(p2, 0))" in code and "if not own else 0" not in code
