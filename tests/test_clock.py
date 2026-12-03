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
    its own copy of the rule (a time more than six hours before the last is the next day's)."""
    import re
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    own = [str(p.relative_to(root)) for pkg in ("rstools", "cwn_compare") for p in (root / pkg).rglob("*.py")
           if p.name != "clock.py" and re.search(r"<\s*last\s*-\s*6\s*\*\s*3600", p.read_text(encoding="utf-8"))]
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
