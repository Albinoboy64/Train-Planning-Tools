"""Batch 13 of the audit (TEST-48): the five owner-reported findings. Synthetic data only."""
import os
import sys
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))


# ------------------------------------------------------------------ LOW-139: a stay through a standing day
def _xml(diagrams, start="2026-12-13", end="2027-05-15"):
    from rstools.berthing.xmlread import BerthXML
    return BerthXML("a.xml", start, end, {}, {}, diagrams)


def test_a_stay_through_a_standing_day_keeps_its_nights():
    from rstools.berthing.stays import build
    from rstools.berthing.xmlread import Move, UnitDiagram
    arrive = Move("5H73BV", "1", "HOVE", "BRGHTN", 3600, 7200, [])
    monday = UnitDiagram("BI1", "387/3", {0}, "L", 0, [arrive], ["BI2 05:00"])

    def stay(*more):
        b = build([_xml([monday, *more])])
        (s,) = b.stays
        assert s.depart is None and b.unlinked == 1          # still counted as a stay that could not be followed
        return s.first_night, s.nights
    # Tuesday's diagram only stands, and names no working after it: Monday's night and Tuesday's
    assert stay(UnitDiagram("BI2", "387/3", {1}, "L", 0, [], [])) == (0, 2)
    # ...or names a Thursday diagram the XML does not have: Monday, Tuesday and Wednesday nights
    assert stay(UnitDiagram("BI2", "387/3", {1}, "L", 0, [], ["BI9 05:00 ThO"])) == (0, 3)
    # without a standing day, a stay that cannot be followed is one night, as before
    b = build([_xml([UnitDiagram("BI1", "387/3", {0}, "L", 0, [arrive], ["BI9 05:00 ThO"])])])
    assert [(s.first_night, s.nights) for s in b.stays] == [(0, 1)]


# ------------------------------------------------------------------ LOW-140: an LTP + STP chart in either order
def test_an_ltp_and_stp_chart_is_named_from_the_ltp_export_in_either_order(monkeypatch):
    from rstools.berthing import engine, notes
    from rstools.berthing.xmlread import UnitDiagram
    ltp = _xml([UnitDiagram("BI1", "387/3", {0}, "L", 0), UnitDiagram("BI2", "387/3", {1}, "L", 0)])
    stp = _xml([UnitDiagram("BI1", "387/3", {0}, "S", 1)], start="2027-02-01", end="2027-02-28")
    seen = []
    monkeypatch.setattr(notes, "apply", lambda layout, tt, operator="": seen.append(tt) or 0)
    for order in ([ltp, stp], [stp, ltp]):
        assert engine._ltp(order) is ltp
        assert engine._span(order) == ("2026-12-13", "2027-05-15")        # the dates every file covers
        assert engine._timetable(order) == engine._timetable([ltp]) != engine._timetable([stp])
        engine._location_notes(types.SimpleNamespace(), order, True, lambda m: None)
    assert len(seen) == 2 and seen[0] == seen[1] == notes.timetable_of_start(ltp.start)


# ------------------------------------------------------------------ LOW-141: track map label sizes
class _TextPage:
    def __init__(self, chars):
        self.chars = chars                              # [(text, (left, bottom, right, top))]

    def count_chars(self):
        return len(self.chars)

    def get_text_range(self, i, _n):
        return self.chars[i][0]

    def get_charbox(self, i):
        return self.chars[i][1]


def _labels(chars, turned):
    from rstools.trackmap.pdfmap import _labels
    page = types.SimpleNamespace(get_textpage=lambda: _TextPage(chars))
    return [(d["text"], d["size"]) for d in _labels(page, lambda x, y: (x, y), turned=turned)]


def test_track_map_label_sizes_on_level_and_turned_pages():
    # a level page, characters 4 wide and 10 high: two labels side by side ('AB', then 'C' just above) are both
    # measured by their height
    level = [("A", (0, 0, 4, 10)), ("B", (5, 0, 9, 10)), (" ", (0, 0, 0, 0)), ("C", (11, 12, 15, 22))]
    assert _labels(level, turned=False) == [("AB", 10.0), ("C", 10.0)]
    # a page stored turned (a strip-diagram book): a character's height is its box's width, for the whole label
    turned = [("A", (0, 0, 10, 4)), ("B", (0, 5, 10, 9)), ("C", (0, 10, 10, 14))]
    assert _labels(turned, turned=True) == [("ABC", 10.0)]


# ------------------------------------------------------------------ LOW-142: t="n" cells in a stats pack
def test_a_stats_pack_sheet_of_t_n_cells_reads_numbers():
    from rstools.statspack.compare import _sheet_cells
    data = (b'<worksheet><sheetData><row r="3"><c r="A3" t="n"><v>5</v></c><c r="B3"><v>7</v></c>'
            b'<c r="C3" t="n"><v>2.5</v></c><c r="D3" t="s"><v>0</v></c></row></sheetData></worksheet>')
    assert _sheet_cells(data, ["text"]) == {3: {1: 5, 2: 7, 3: 2.5, 4: "text"}}


def test_a_stats_pack_saved_by_excel_with_formulas_and_styles_reads():
    """A sheet not in the app's own simple form (a formula, a style, text stored in the cell, as Excel and other
    programs save) is read by the general path, with its numbers, times and text."""
    from rstools.statspack.compare import _sheet_cells
    from rstools.statspack.stats import Clock
    data = (b'<worksheet><sheetData><row r="3"><c r="A3" s="2"><f>2+3</f><v>5</v></c>'
            b'<c r="B3" s="1"><v>0.5</v></c><c r="C3" t="str"><f>"x"</f><v>x</v></c>'
            b'<c r="D3" t="s" s="2"><v>0</v></c><c r="E3" t="b"><v>1</v></c></row></sheetData></worksheet>')
    assert _sheet_cells(data, ["text"], {1: Clock}) == {3: {1: 5, 2: Clock(43200), 3: "x", 4: "text", 5: True}}


# ------------------------------------------------------------------ LOW-143: a Section 4 window's first minute
def test_a_zero_length_transit_at_a_windows_start_is_a_clash():
    from rstools.timetable.section4 import _in_window
    assert _in_window(100, 100, 100, 200)          # there the minute the possession begins
    assert not _in_window(200, 200, 100, 200)      # ...but not the minute it ends
    assert _in_window(150, 150, 100, 200)
    assert not _in_window(50, 100, 100, 200)       # a train leaving the section as it begins is not in it
    assert not _in_window(200, 250, 100, 200)      # nor one arriving as it ends
    assert _in_window(50, 150, 100, 200) and _in_window(150, 250, 100, 200)
