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


def test_one_colour_name_and_one_path_splitter():
    from cwn_compare.options import colour_name
    from rstools.fsutil import split_paths
    assert colour_name("ffff00") == "Yellow" and colour_name("FF92D050") == "Light green"
    assert colour_name("123456") == "#123456"
    assert split_paths(' "a.docx" ; b.docx;;') == ["a.docx", "b.docx"] and split_paths(None) == []
