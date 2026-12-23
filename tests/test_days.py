"""Day codes (IMP-06): one tokenizer in rstools.days for every reader, and the two meanings of 'X' as named
functions (synthetic codes only)."""
from rstools import days as D


def test_one_tokenizer_reads_every_spelling():
    assert D.split_code("ThFO") == (["Th", "F"], "O")
    assert D.split_code("msx") == (["m", "s"], "X")
    assert D.split_code("MTWThF") == (["M", "T", "W", "Th", "F"], "")
    assert D.split_code("TuSaO") == (["Tu", "Sa"], "O")
    assert D.split_code("Sun") is None and D.split_code("") is None and D.split_code("Q") is None
    assert D.canon_code("FThO") == "ThFO" and D.canon_code("SU") == "Su" and D.canon_code("TuSaO") == "TSO"


def test_x_in_a_timetable_code_excepts_monday_to_saturday():
    """Reading a timetable or diagram code: 'X' is Monday to Saturday except those days, and every reader agrees
    (the timetable comparison reads 'Tu' and 'Sa' like the others now)."""
    from rstools.timetable.compare import parse_days
    assert D.days_of_code("MX") == {1, 2, 3, 4, 5}
    assert D.days_of_code("FSX") == {0, 1, 2, 3}
    assert D.days_of_code("SuO") == {6} and D.days_of_code("Su") == {6}
    for code in ("MX", "FSX", "ThO", "MWFO", "TThO", "MTWThF", "TuO", "SaO", "TuThX"):
        assert parse_days(code) == D.days_of_code(code), code
    assert parse_days("SX") == {0, 1, 2, 3, 4} and parse_days("DAILY") == set(range(7))
    assert parse_days("Q") is None


def test_x_in_a_cwn_days_cell_excepts_the_cwns_own_days():
    """Writing or reading a CWN's DAYS cell: 'X' is relative to the days the CWN covers."""
    from cwn_compare.days import code_days
    weekdays = {0, 1, 2, 3, 4}
    assert code_days("MX", weekdays) == {1, 2, 3, 4}             # not Saturday: the CWN has no Saturday
    assert code_days("MX", set(range(7))) == {1, 2, 3, 4, 5, 6}
    assert D.code_within({1, 2, 3, 4}, weekdays) == "MX"
    assert D.code_within({0, 4}, weekdays) == "MFO"
    assert D.code_within({0, 1, 2, 3}, weekdays, sx_style=True) == "FSX"
    assert D.code_within(weekdays, weekdays) == ""
    assert D.code_in_cover({1, 2, 3, 4}, weekdays) == "MX"
    assert D.code_in_cover({0, 1, 2, 3, 4}, set(range(6))) == "SX"
    assert D.code_in_cover({0, 2}, weekdays) == "MWO" and D.code_in_cover({6}, set(range(7))) == "SuO"


def test_audit5_a_key_to_the_day_codes_on_the_cover_does_not_widen_the_days():
    """STK-25: 'SO - Saturdays only' on a weekday CWN's cover made it cover Saturdays."""
    from cwn_compare.days import coverage
    from cwn_compare.model import CWNModel

    def cover(text):
        return coverage(CWNModel({}, [], [], text))[0]
    key = "SO \u2013 Saturdays only SX - Saturdays excepted SuO = Sundays only"
    assert cover(f"Mondays to Fridays {key}") == set(range(5))
    assert cover("Brighton CWN \u2013 Saturdays only") == {5}
