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
