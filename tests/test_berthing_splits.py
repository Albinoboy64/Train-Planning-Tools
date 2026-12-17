"""A date split's alternate diagram numbers on a standard week's berthing chart, and departures no unit is linked
into (17 Dec 2026), from synthetic diagrams and stays only."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.berthing import chart as C, stays as S  # noqa: E402
from rstools.berthing.layout import Block, GridSheet  # noqa: E402
from rstools.berthing.xmlread import Move, UnitDiagram  # noqa: E402

SUMMER, REST = ("2027-07-20", "2027-08-24"), ("2027-05-18", "2027-07-13")


def diag(key, coupled, start, end, train="5B65"):
    return UnitDiagram(key, "377/4", {1}, "L", 0, [Move(train, train, "BOGNOR", "BOGNSDG", 3600, 4000,
                                                       list(coupled))], [], start=start, end=end)


def test_a_coupled_list_keeps_only_units_that_run_on_the_same_date():
    # Attune lists both date versions of the other unit (BI125 most of the year, BI214 in the summer)
    own = diag("BI138", ["BI125", "BI214", "BI138", "BI138"], "2027-05-18", "2027-12-07")
    pool = [own, diag("BI125", ["BI125", "BI138"], *REST), diag("BI125", ["BI125", "BI138"], "2027-08-31",
                                                                      "2027-12-07"),
            diag("BI214", ["BI214", "BI138"], *SUMMER)]
    fixed = S.one_date({(1, "BI138"): own}, pool)[(1, "BI138")]
    assert fixed.moves[0].coupled == ["BI125", "BI138"]             # two units on any date, not four
    assert own.moves[0].coupled == ["BI125", "BI214", "BI138", "BI138"]     # the diagram read is left as it was


def test_units_that_do_run_together_are_all_kept():
    own = diag("BI1", ["BI1", "BI2", "BI3"], "2027-05-18", "2027-12-07")
    pool = [own, diag("BI2", [], "2027-05-18", "2027-12-07"), diag("BI3", [], "2027-06-01", "2027-06-30")]
    assert S.one_date({(1, "BI1"): own}, pool)[(1, "BI1")].moves[0].coupled == ["BI1", "BI2", "BI3"]


def end(day, time, train, group, coupled=()):
    return S.End(day, time, train, "S3", True, False, (0, group), list(coupled))


def stay(unit, train_in="5B55", train_out="5B12"):
    return S.Stay(unit, "377/4", "BOGNSDG", "S3", 1, 1, end(1, 20 * 3600, train_in, "a"),
                  end(2, 6 * 3600, train_out, "b"))


def test_alternate_numbers_of_the_same_stay_are_one_unit_with_their_dates():
    ranges = {(1, "BI125", "5B55"): (REST, ("2027-08-31", "2027-12-07")), (1, "BI214", "5B55"): (SUMMER,)}
    joined = S.join_stays([stay("BI125"), stay("BI214")], ranges)
    assert len(joined) == 1 and joined[0].unit == "BI125"           # the number that runs on the most dates
    assert [k for k, _ in joined[0].versions] == ["BI125", "BI214"]
    told = C.about(joined[0])
    assert told.dates == ("BI125: 18/05/27 to 13/07/27 and 31/08/27 to 07/12/27",
                          "BI214: 20/07/27 to 24/08/27")


def test_stays_that_differ_or_run_on_the_same_dates_are_not_joined():
    ranges = {(1, "BI1", "5B55"): (REST,), (1, "BI2", "5B55"): (REST,), (1, "BI3", "5B55"): (SUMMER,)}
    # BI1 and BI2 run on the same dates: two units; BI3 leaves on another train: shown apart
    out = S.join_stays([stay("BI1"), stay("BI2"), stay("BI3", train_out="5B14")], ranges)
    assert [s.unit for s in out] == ["BI1", "BI2", "BI3"] and not any(s.versions for s in out)


def test_dates_read_as_words():
    assert C.version_dates((("2027-05-18", "2027-07-13"),)) == "18/05/27 to 13/07/27"
    assert C.version_dates((("2027-05-18", "2027-05-18"), ("2027-06-01", ""))) == "18/05/27 and from 01/06/27"
    assert C.version_dates((("", ""),)) == "every date"


def _cells(sheet):
    return {r: [c.text if c else None for c in cells] for r, cells in sorted(sheet.blocks[0].units.items())}


def _gap_case(stood):
    """A unit that comes in on Monday night and stays with no next working, and a departure no unit is linked into
    that leaves from the same road on Tuesday morning (stood: after standing there all Tuesday)."""
    came = S.Stay("BI140", "377/4", "BOGNSDG", "S3", 0, 1, end(0, 20 * 3600 + 42 * 60, "5B55", "a"), None)
    # (a departure only is on the night before it leaves; one that stood all day first, a night earlier still)
    left = S.Stay("BI107", "377/4", "BOGNSDG", "S3", stood, 1, end(stood, 0, "", "x"),
                  end(stood + 1, 5 * 3600 + 9 * 60, "5K04", "b"), flag="No unit is linked into it.", only="out",
                  stood=stood)
    sheet = GridSheet("Bognor", blocks=[Block("Sdg 3")])
    C._assign(sheet, [0], [came, left], C.Units())
    return _cells(sheet)


def test_a_departure_no_unit_is_linked_into_fills_the_gap_on_the_road():
    rows = _gap_case(stood=0)
    assert len(rows) == 1                                           # one row, not a row of its own
    row = rows[0]
    pair = C._pairs(0)[0]
    assert "20+42" in row[2 * pair] and "05+09" in row[2 * pair + 1]        # Monday night, Tuesday morning


def test_a_unit_berthed_all_day_shows_in_every_cell_unbracketed():
    rows = _gap_case(stood=1)
    assert len(rows) == 1
    row, mon, tue = rows[0], C._pairs(0)[0], C._pairs(1)[0]
    assert "20+42" in row[2 * mon]
    assert row[2 * mon + 1] == row[2 * tue] == "377 Berth"        # all Tuesday, in each cell, not bracketed
    assert "05+09" in row[2 * tue + 1]
