"""Stage 12's map and Live words: a track's name on the hover card, platform numbers when zoomed in, and the note
on the speed restrictions held. Synthetic data only."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.livefeed import tsr  # noqa: E402
from rstools.network import model  # noqa: E402

NOW = 1_800_000_000.0
DAY = 86400.0


def _graph():
    """Two tracks side by side, 1 km long, as the shipped graph keeps them (grid metres, a track model row each)."""
    return {"nodes": [[500000, 200000], [501000, 200000], [500000, 200010], [501000, 200010]],
            "edges": [[0, 1, []], [2, 3, []]],
            "info": [("BTH1", "1100", 0, 10.0, 10.62137), ("BTH1", "3200", 40, 10.0, 10.62137)]}


def test_the_track_card_names_the_track_its_elr_and_mileage():
    g = _graph()
    north = 300000.0
    on_first = (500500 / model.UNIT, (north - 200000) / model.UNIT)
    rows = model.track_card(g, north, on_first, 0.05)
    assert rows == [("Up main", "title"), ("BTH1, track 1100", ""), ("Mileage: 10m 25ch", ""),
                    ("From Network Rail's track model", "")]
    rows = model.track_card(g, north, (on_first[0], (north - 200010) / model.UNIT), 0.05)
    assert rows[0] == ("Slow, both ways", "title") and ("Owned by a third party (40%)", "") in rows
    assert model.track_card(g, north, (on_first[0] + 50, on_first[1]), 0.05) == []     # (nothing that near)
    assert model.track_card({"nodes": g["nodes"], "edges": g["edges"]}, north, on_first, 0.05) == []


def test_a_platform_number_goes_in_its_middle():
    assert model.platform_label([(0.0, 0.0), (10.0, 0.0)], "3") == ((5.0, 0.0), "3")
    assert model.platform_label([(0.0, 0.0), (2.0, 0.0), (2.0, 8.0)], "1;2") == ((2.0, 3.0), "1/2")
    assert model.platform_label([(0.0, 0.0), (1.0, 0.0)], "") is None
    assert model.platform_label([(0.0, 0.0), (1.0, 0.0)], "Platform for the long way round") is None


def test_the_restrictions_note_names_the_route_groups_and_old_batches():
    assert tsr.coverage_note({}, NOW) == ""
    assert tsr.coverage_note({"Kent and Sussex": NOW - DAY}, NOW) == (
        "Note: speed restrictions are held for Kent and Sussex only; other route groups' are not shown.")
    said = tsr.coverage_note({"Anglia": NOW - DAY, "Wessex": NOW - 9 * DAY, "Western": 0.0}, NOW)
    assert said.startswith("Note: speed restrictions are held for 3 route groups (Anglia, Wessex and Western); ")
    assert " Those for Wessex are over a week old (received " in said
    assert said.endswith(" Those for Western have no date (kept by an older version).")
    assert "(Anglia; Kent and Sussex)" in tsr.coverage_note({"Anglia": NOW, "Kent and Sussex": NOW}, NOW)


def test_the_cover_dates_of_a_blank_chart():
    from cwn_compare.stock_state import cover_dates
    assert cover_dates("") == ("", "")
    assert cover_dates("17/05/2027 to 11/12/2027") == ("2027-05-17", "2027-12-11")
    assert cover_dates("17/05/2027 – 11/12/2027") == ("2027-05-17", "2027-12-11")
    for bad, words in (("17/05/2027", "Type the dates on the cover as the first and last"),
                       ("17/05/2027 to 31/02/2028", "31/02/2028 is not a date"),
                       ("11/12/2027 to 17/05/2027", "The last date on the cover is before the first.")):
        try:
            cover_dates(bad)
        except ValueError as exc:
            assert str(exc).startswith(words), exc
        else:
            raise AssertionError(bad)
