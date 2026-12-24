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
    assert D.days_of_code("MX") == {1, 2, 3, 4, 5}
    assert D.days_of_code("FSX") == {0, 1, 2, 3}
    assert D.days_of_code("SuO") == {6} and D.days_of_code("Su") == {6}
    for code in ("MX", "FSX", "ThO", "MWFO", "TThO", "MTWThF", "TuO", "SaO", "TuThX"):
        assert D.timetable_days(code) == D.days_of_code(code), code
    assert D.timetable_days("SX") == {0, 1, 2, 3, 4} and D.timetable_days("DAILY") == set(range(7))
    assert D.timetable_days("Q") is None


def test_the_words_a_timetable_and_a_section_4_document_use_mean_what_they_did():
    """5.0.36 (TT-10): the timetable comparison and the Section 4 reader kept tables of their own; these are the days
    those tables gave."""
    was = {"SX": "01234", "MF": "01234", "SO": "5", "SM": "5", "SU": "6", "SUO": "6", "SUN": "6", "MO": "0", "TO": "1",
           "WO": "2", "THO": "3", "FO": "4", "MSX": "1234", "FSX": "0123", "MFO": "04", "TTHO": "13", "TWTHO": "123",
           "DAILY": "0123456", "MX": "12345", "FX": "01235", "MTWO": "012", "M SX": "1234"}
    for code, days in was.items():
        for spelt in (code, code.lower(), code.title()):
            assert D.timetable_days(spelt) == {int(d) for d in days}, spelt
    assert all(D.timetable_days(code) is None for code in ("", None, "Q", "Mon", "XO"))
    assert D.days_of_code("MF") == {0, 4} and D.days_of_code("SM") == {0, 5}      # (everywhere else)
    words = {0: "m mo mon monday", 1: "t tu tue tues tuesday", 2: "w we wed wednesday", 3: "th thu thur thurs thursday",
             4: "f fr fri friday", 5: "s sa sat saturday", 6: "su sun sunday"}
    assert D.DAY_WORDS == {word: day for day, text in words.items() for word in text.split()}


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


def test_new3_one_day_code_explained_on_the_cover_is_the_cwns_own_name():
    """(5.0.30, NEW-3) 'SO – Saturdays only' alone on a Saturday CWN's cover was taken as a key to the day codes
    (STK-25), so its days were assumed: all seven."""
    from cwn_compare.days import coverage
    from cwn_compare.model import Block, CWNModel, SheetModel

    def cover(text, *days):
        blocks = [Block("BTN", f"1A0{i}", f"1A0{i}", d, False, i, i, {}, {}, [], [], [], [], [])
                  for i, d in enumerate(days)]
        sheets = {"BTN": SheetModel("BTN", "BTN", 2, {}, 15, blocks)} if blocks else {}
        return coverage(CWNModel(sheets, [], [], text))
    assert cover("SO \u2013 Saturdays only") == ({5}, False)
    assert cover("Carriage Working Notice SO - Saturdays only 12/12/26 To 15/05/27", "") == ({5}, False)
    assert cover("SuO = Sundays only SuO = Sundays only") == ({6}, False)       # (said again above each tab)
    assert cover("FSX \u2013 Fridays and Saturdays excepted", "", "MO") == ({0, 1, 2, 3}, False)
    # a key still says nothing: several codes, or one code beside trains on other days
    assert cover("SX = Saturdays excepted SO = Saturdays only") == (set(range(7)), True)
    assert cover("SO \u2013 Saturdays only", "", "MO", "FO") == (set(range(5)), True)
    assert cover("Mondays to Fridays SO \u2013 Saturdays only", "") == (set(range(5)), False)


def test_day_letters_run_together_are_read_in_the_order_written():
    """TT-1: Section 4 writes a window's days as letters run together ('0105 TWThF to 0455 TWThF', 'FS to FS');
    each day is named, in order, so the first list's days pair with the second's."""
    assert D.days_in_order("TWThF") == [1, 2, 3, 4] and D.days_in_order("MTWTHF") == [0, 1, 2, 3, 4]
    assert D.days_in_order("FS") == [4, 5] and D.days_in_order("SSu") == [5, 6] and D.days_in_order("SuM") == [6, 0]
    assert D.days_in_order("TTh") == [1, 3] and D.days_in_order(" WF ") == [2, 4] and D.days_in_order("Th") == [3]
    # not day letters alone: a code with O or X (days_of_code's), a word, a day named twice
    for code in ("SX", "MO", "pts", "Down", "TWHFSa", "SS", ""):
        assert D.days_in_order(code) == [], code
