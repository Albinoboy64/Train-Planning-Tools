"""Small helpers that had copies (IMP-21), now one each (synthetic values only)."""


def test_possession_numbers_sort_naturally_with_their_letters():
    """One natural sort key for Section 4 possession numbers: letters count (12A before 12B; before, both were 12)
    and any mix of numbers and letters compares."""
    from rstools.timetable.section4 import natural_key
    assert sorted(["12B", "2", "12A", "12", "a12", "12a1"], key=natural_key) == ["2", "12", "12A", "12a1", "12B", "a12"]


def test_a_blocked_reversible_line_blocks_both_directions():
    """One reading of a possession's Blocked text: a reversible line is used both ways, so 'Down Reversible
    BLOCKED' does not leave Up trains clear (the line check read it as Down only before)."""
    from rstools.timetable.s4lines import blocked_direction, parse_blocked
    from rstools.timetable.section4 import Possession
    assert blocked_direction("Down Fast BLOCKED") == "Down" and blocked_direction("Up and Down Slow") == ""
    assert blocked_direction("Down Reversible BLOCKED") == ""
    assert parse_blocked("Down Reversible BLOCKED")[0] == ""
    assert Possession.direction.fget(type("P", (), {"blocked": "Down Reversible BLOCKED"})()) == ""


def test_berthing_sheet_names_are_cleaned_like_every_sheet_name():
    from rstools.berthing.auto import sheet_name
    assert sheet_name("Three Bridges: Up", "TBD", []) == "Three Bridges Up"
    assert sheet_name("Brighton", "BRGHTN", ["brighton"]) == "Brighton (BRGHTN)"
    assert sheet_name("   ", "HOVE", []) == "HOVE"
    assert sheet_name("History", "HIST", []).lower() != "history"           # Excel keeps 'History' for itself


def test_each_output_is_named_by_one_function():
    """IMP-22: the engines and the window take the default output names from the same functions."""
    from cwn_compare import other_trains, reorder, workings_berthing
    from rstools.berthing.engine import default_name
    from rstools.naming import compare_name
    assert default_name("make", ["ltp.xml"], "TLGN", "Issue 2", "May 2027") == "TLGN Berthing Chart May 2027 Issue 2"
    assert default_name("make", ["ltp.xml", "stp.xml"], timetable="May 2027") == "Berthing Chart May 2027 STP"
    assert default_name("blank", [], issue="Draft") == "Blank Berthing Chart Draft"
    assert default_name("round", [r"C:\x\Chart A.xlsx"], issue="R2") == "Chart A - R2"
    assert default_name("compare", ["a.xlsx", "b.xlsx"]) == compare_name("a.xlsx", "b.xlsx")
    assert workings_berthing.default_stem(r"C:\w\BTN PW.xlsx") == "BTN PW (berthing added)"
    assert other_trains.default_stem("") == "[CWN name] (other operators added)"
    assert reorder.default_stem("x/DEC26 CWN.xlsx", True, True) == "DEC26 CWN (variants by time, merged)"


def test_the_window_hint_shows_an_ltp_and_stp_charts_name(app):
    """The hint for a chart from an LTP and an STP XML ends ' STP', as the saved chart's name does (it did not)."""
    app.mode.set("berth_make")
    app._mode_changed()
    app.berth_vars["berth_make"][0].set("ltp.xml ; stp.xml")
    app._update_name_hint()
    assert app.name_hint.label.cget("text") == "Berthing Chart [timetable] STP"


def test_one_colour_name_and_one_path_splitter():
    from cwn_compare.options import colour_name
    from rstools.fsutil import split_paths
    assert colour_name("ffff00") == "Yellow" and colour_name("FF92D050") == "Light green"
    assert colour_name("123456") == "#123456"
    assert split_paths(' "a.docx" ; b.docx;;') == ["a.docx", "b.docx"] and split_paths(None) == []
