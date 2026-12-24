"""Clock times (IMP-07): every reader of times lives in rstools.clock, one function per source, each with its own
rules side by side (synthetic values only)."""
import datetime as dt

from rstools import clock as C


def test_each_source_reads_its_own_format():
    assert C.xml_secs("05:34:30") == 20070 and C.xml_secs("25:10") == 90600 and C.xml_secs("x") is None
    assert C.cif_secs("0534") == 20040 and C.cif_secs("0534H") == 20070 and C.cif_secs("") is None
    assert C.print_secs("05p46½") == 20790 and C.print_secs("05/41") == 20460 and C.print_secs("24.00") is None
    assert C.plain_hhmm("05a52½") == "0552½" and C.plain_hhmm("Brighton") == "Brighton"
    assert C.plain_secs("05:52") == 21120 and C.plain_secs("2905") == 104700 and C.plain_secs("3005") is None
    assert C.typed_secs("7.00") == 25200 and C.typed_secs("24:00") == 86400 and C.typed_secs("24:30") is None


def test_a_timetable_cell_is_read_with_its_footnotes_and_halves():
    assert C.cell_hhmm("06a34") == "0634" and C.cell_hhmm("0634H") == "0634½" and C.cell_hhmm("-") is None
    assert C.cell_hhmm(dt.time(6, 34, 30)) == "0634½" and C.cell_hhmm(0.25) == "0600" and C.cell_hhmm(634) == "0634"
    assert C.cell_hhmm("06:34:30") == "0634½" and C.cell_hhmm("2400") is None


def test_the_old_names_read_through_the_clock():
    from rstools.attune_xml import secs
    from rstools.statspack.seats import SeatsError, parse_time
    from rstools.timetable.parse import norm_time
    assert secs("05:34") == C.xml_secs("05:34") and norm_time("06a34") == C.cell_hhmm("06a34")
    assert parse_time("07:00") == 25200
    try:
        parse_time("24:30")
    except SeatsError:
        pass
    else:
        raise AssertionError("24:30 was taken for a time")


def test_one_rule_for_times_past_midnight():
    """IMP-04: every reader of train times continues them past midnight with rstools.clock.unroll: no module keeps
    its own copy of the rule (a time more than six hours before the last is the next day's), in seconds or, as the
    TRENT reader had until audit 4, in minutes."""
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    own = [str(p.relative_to(root)) for pkg in ("rstools", "cwn_compare") for p in (root / pkg).rglob("*.py")
           if p.name != "clock.py"
           and re.search(r"<\s*last\s*-\s*6\s*\*\s*(3600|60)\b", p.read_text(encoding="utf-8"))]
    assert own == []


def test_the_diagrams_of_a_day_are_picked_one_way():
    """IMP-04: the stats pack and the station book pick a day's unit diagrams the same way (rstools.statspack.model
    .on_day): the STP or draft version over the LTP one, the first of equals."""
    import random
    from types import SimpleNamespace as NS
    from rstools.stationbook import day_diagrams
    from rstools.statspack.model import _pick_diagrams, on_day
    rnd = random.Random(4)
    for _ in range(200):
        ds = [NS(key=f"BI{rnd.randint(1, 6)}", plan=rnd.choice(["LTP", "STP", "VAR", "", "N"]),
                 days={d for d in range(7) if rnd.random() < 0.5}) for _ in range(rnd.randint(0, 12))]
        for day in range(7):
            picked = on_day(ds, day)[0]
            assert [id(x) for x in day_diagrams(ds, day)] == [id(x) for x in picked]
            assert [id(x) for x in _pick_diagrams(NS(diagrams=ds), day)[0]] == [id(x) for x in picked]
            assert all(day in x.days for x in picked) and len({x.key for x in picked}) == len(picked)


def test_of_two_versions_of_the_same_plan_the_main_parts_is_taken():
    """A date split: two LTP versions of BI1 for different dates. The one valid longest (the main part's) is taken,
    whichever comes first, TRENT's dates or Attune's; the Stats Pack says so, not that an STP version was used."""
    from types import SimpleNamespace as NS
    from rstools.statspack.model import _pick_diagrams, on_day
    short = NS(key="BI1", plan="LTP", days={0}, start="16/09/2027", end="11/12/2027")
    long_ = NS(key="BI1", plan="LTP", days={0}, start="16/05/2027", end="15/09/2027")
    assert on_day([short, long_], 0)[0] == [long_] and on_day([long_, short], 0)[0] == [long_]
    iso = [NS(key="BI1", plan="LTP", days={0}, start="2027-09-16", end="2027-12-11"),
           NS(key="BI1", plan="LTP", days={0}, start="2027-05-16", end="2027-09-15")]
    assert on_day(iso, 0)[0] == [iso[1]]
    stp = NS(key="BI1", plan="STP", days={0}, start="01/06/2027", end="01/06/2027")
    assert on_day([long_, stp], 0)[0] == [stp]                          # an STP version still wins
    _p, notes = _pick_diagrams(NS(diagrams=[short, long_]), 0)
    assert len(notes) == 1 and "date split" in notes[0] and "STP" not in notes[0]


def _unroll_a_day_at_a_time(values, public=None):
    """clock.unroll as it was before audit 2 (a day added at a time), to check the counted days against."""
    out, base, last = [], 0, None
    for i, v in enumerate(values):
        if v is None:
            out.append(None)
            continue
        v += base
        shown = public is not None and public(i)
        while last is not None and v < last - 6 * 3600:
            v += 86400
            if not shown:
                base += 86400
        out.append(v)
        if not shown:
            last = v
    return out


def test_unroll_counts_the_days_and_a_damaged_time_cannot_hang_it():
    """Audit 2: a damaged Attune XML time of 40 digits hung the associations reader (a day added at a time). The
    days are counted now, with the same results as before."""
    import random
    import time
    from rstools.clock import unroll, unroll_calls
    rnd = random.Random(7)
    for _ in range(3000):
        vals = [None if rnd.random() < 0.15 else rnd.randrange(-3 * 86400, 5 * 86400) for _ in range(rnd.randint(0, 9))]
        assert unroll(vals) == _unroll_a_day_at_a_time(vals)
        assert unroll_calls(vals) == _unroll_a_day_at_a_time(vals, lambda i: i % 2 == 1)
    started = time.monotonic()
    assert unroll([10 ** 40, 0, 60])[1] >= 10 ** 40 - 6 * 3600
    assert time.monotonic() - started < 1


def test_a_public_time_before_midnight_does_not_move_the_train_a_day(tmp_path):
    """IMP-04 (a defect found): a train working at 00:00:30 with a public time of 23:59 had the rest of its calls a
    day later in the station book, CIF and F3 print readers (00:30 read as 24:30); only working times move the day
    now, as the stats pack always did."""
    from rstools.clock import unroll_calls
    from rstools.stationbook import plan_of
    assert unroll_calls([30, 86340, 1800, 1800, 2400, None, 3600, None]) == [30, 86340, 1800, 1800, 2400, None,
                                                                            3600, None]
    assert unroll_calls([None, None, 85800, None, 1200, None, None, None]) == [None, None, 85800, None, 87600, None,
                                                                              None, None]
    xml = ('<diagramExchange version="1.0" plantype="L" xmlns="http://www.tracsis.com/TTVP_Interface"><trainList>'
           '<train id="5A01BI" daysRun="NNYNNNNNN" planType="L">'
           '<leg origin="BRHM" dep="00:00:30" depPub="23:59:00" dest="HYWRDSH" arr="00:30:00" arrPub="00:30:00"/>'
           '<leg origin="HYWRDSH" dep="00:40:00" dest="BRGHTN" arr="01:00:00"/></train></trainList>'
           '<locationList><location tiploc="BRHM" longDesc="Barnham"/><location tiploc="HYWRDSH" '
           'longDesc="Haywards Heath"/><location tiploc="BRGHTN" longDesc="Brighton"/></locationList>'
           '</diagramExchange>')
    path = tmp_path / "x.xml"
    path.write_text(xml, encoding="utf-8")
    plan = plan_of(str(path))
    train = plan.trains[0] if isinstance(plan.trains, list) else next(iter(plan.trains.values()))
    train = train[0] if isinstance(train, list) else train
    assert [(c.arr, c.dep) for c in train.calls] == [(None, 30), (1800, 2400), (3600, None)]
    assert train.calls[0].dep_pub == 86340                       # shown as 23:59


def test_cwn_and_timetable_times_held_as_h_mm_past_24_00():
    """openpyxl reads an [h]:mm cell as a timedelta: 24:30 was 'not a time' in a timetable check, and in a CWN it
    was written as '1 day, 0:30:00' and sorted last. CWN time text past 29:59 or 59 minutes is not a time."""
    from datetime import timedelta
    from rstools import clock
    assert clock.cell_hhmm(timedelta(days=1, seconds=1800)) == "0030"
    assert clock.cell_hhmm(timedelta(hours=6, minutes=34, seconds=30)) == "0634" + clock.HALF
    assert clock.cell_hhmm(timedelta(days=3)) is None
    assert clock.cwn_text(timedelta(days=1, seconds=1800)) == "00.30"
    assert clock.cwn_text(timedelta(hours=5, minutes=7), "+") == "05+07"
    assert clock.cwn_minutes("05.34") == 334 and clock.cwn_minutes("29.15") == 29 * 60 + 15
    assert clock.cwn_minutes("99.99") is None and clock.cwn_minutes("05.60") is None and clock.cwn_minutes(None) is None


def test_the_timetable_and_trent_times_read_as_they_did():
    """5.0.36 (TT-10): readers that were in the timetable comparison and the stats pack, with the results they gave."""
    from rstools import clock
    from rstools.timetable.base import _public
    from rstools.timetable.parse import public_time
    assert clock.trent_minutes("06.09") == clock.trent_minutes(" 6+09\u00bd ") == 369
    assert clock.trent_minutes("25:10") == 1510 and clock.trent_minutes("0609") is None
    assert clock.trent_minutes("") is None and clock.trent_minutes("06.9") is None
    assert clock.hhmm_minutes("0634") == 394 and clock.hhmm_minutes("0634\u00bd") == 394.5
    for text, arr, dep in (("0634", "0634", "0634"), ("0634\u00bd", "0635", "0634"), ("2359\u00bd", "0000", "2359")):
        assert (clock.public_hhmm(text, True), clock.public_hhmm(text, False)) == (arr, dep)
        assert (public_time(text, "arr"), public_time(text, "dep")) == (arr, dep)
        assert (_public(text, "arr"), _public(text, "dep"), _public(text, "arr", True)) == (arr, dep, text)
    assert _public("06.34", "arr") == _public("", "dep") == ""


def test_a_cwn_time_held_as_h_mm_is_read_as_its_time(tmp_path):
    from datetime import timedelta
    import openpyxl
    from cwn_compare.model import parse_workbook
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Brighton"
    ws.append(["ID", "DAYS", "TIME", "PL", "DESTINATION", "UNIT"])
    ws.append(["1A01", "", timedelta(days=1, minutes=30), "1", "Victoria", "377"])
    ws.append(["1A02", "", timedelta(hours=23, minutes=50), "2", "Victoria", "377"])
    ws["C2"].number_format = ws["C3"].number_format = "[h]:mm"
    p = tmp_path / "hm.xlsx"
    wb.save(p)
    sheet = next(iter(parse_workbook(openpyxl.load_workbook(p)).sheets.values()))
    got = {b.base_id.upper(): (b.main["time"], b.sort_time) for b in sheet.blocks}
    assert got == {"1A01": ("00.30", 30), "1A02": ("23.50", 23 * 60 + 50)}


def test_audit5_crew_list_times_run_on_past_29_hours():
    """A turn that signs on late keeps its times running past 24:00 for as long as it lasts (30:07 is 06:07)."""
    assert C.work_secs("05:12") == 18720 and C.work_secs("30:07") == 108420 and C.work_secs("31:10") == 112200
    assert C.work_secs("") is None and C.work_secs("05:60") is None and C.work_secs("0512") is None
