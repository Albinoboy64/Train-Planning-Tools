"""Next-day workings worked out from the berths, date splits on berthing charts and CWNs, and the next-day list
(synthetic Attune XML only)."""
import math
import datetime
import os
import sys
from types import SimpleNamespace

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools import datesplit as DS
from rstools.berthing import engine, nextday
from rstools.berthing.xmlread import read_xml
from test_berthing import diagram, train, xml

# Brighton stands for a place nearer London, Hove Yard for a siding further out: the trains come in from London
PLACES = nextday.Places({"BRGHTN": (530000.0, 170000.0), "HOVEY36": (530000.0, 150000.0)})
NO_MODEL = SimpleNamespace(tracks={}, chains=[])
CHART_ENDS = nextday.chart_ends          # (the plan fixture puts one that gives none in its place)


def dated(text, start, end):
    """A unit diagram with Attune's start and end dates."""
    return text.replace("<unitDiagram ", f'<unitDiagram startdate="{start}" enddate="{end}" ', 1)


def dead_end(front_note="BI3 05+00 (F)", rear_note="BI4 05+00 (R)"):
    """BI1 (front) and BI2 come into Hove Yard road S3 from London at night; in the morning BI3 (front) and BI4
    leave the same way. S3 is closed at the Country end, so the train reverses: BI2 is now at the front. BI4 has
    a CET at the end that BI3 has not, so which unit works which matters."""
    trains = [train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S3")]),
              train("5A02", "2", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "S3", "")])]
    diagrams = [diagram(1, "377/4", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [1, 2])],
                        front_note),
                diagram(2, "377/4", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [1, 2])],
                        rear_note),
                diagram(3, "377/4", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "5A02", "2", [3, 4])], "Stabld"),
                diagram(4, "377/4", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "5A02", "2", [3, 4])], "Stabld",
                        act="CET")]
    return trains, diagrams


def worked(path, mode, ends=None):
    return nextday.from_xmls([read_xml(str(path))], mode, set_ends=ends if ends is not None else {}, places=PLACES,
                             model=NO_MODEL)


def by_key(w, day=0):
    return {lk.key: lk for lk in w.links if lk.day == day}


def test_a_dead_end_road_reverses_the_order_units_leave_in(plan):
    w = worked(plan / "plan.xml", "berths")
    links = by_key(w)
    assert links["BI2"].next_key == "BI3" and links["BI1"].next_key == "BI4"     # the rear unit leaves in front
    assert links["BI2"].position == 1 and links["BI1"].position == 2
    assert links["BI1"].agrees is False and links["BI1"].attune == (1, "BI3")
    assert w.ends[("HOVEY36", "S3")] == ("C", "trains")                         # all in and out at the London end
    assert not links["BI1"].faults


def test_attune_mode_flags_the_wrong_order_and_keeps_attunes_links(plan):
    w = worked(plan / "plan.xml", "attune")
    links = by_key(w)
    assert links["BI1"].next_key == "BI3" and links["BI2"].next_key == "BI4"
    assert any(f.startswith("Would leave on 5A02 as its 2nd unit") for f in links["BI1"].faults)
    assert w.counts()["flagged"] >= 1


def test_a_swap_between_units_doing_the_same_work_all_day_is_not_flagged(plan):
    """BI3 and BI4 both work 5A02 and stable, with no CET on either: whichever unit works which, nothing runs
    otherwise, so the order is not flagged (the owner, 18 Dec 2026). With BI4's CET (dead_end), or once BI4 runs on
    alone, it is."""
    trains, diagrams = dead_end()
    diagrams[3] = diagrams[3].replace('id="CET"', 'id=" "')
    (plan / "same.xml").write_text(xml(trains, diagrams))
    links = by_key(worked(plan / "same.xml", "attune"))
    assert links["BI1"].next_key == "BI3" and links["BI2"].next_key == "BI4"
    assert not links["BI1"].faults and not links["BI2"].faults
    trains.append(train("5A03", "3", [("BRGHTN", "06:00:00", "HOVE", "06:10:00", "", "")]))
    diagrams[3] = diagram(4, "377/4", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "5A02", "2", [3, 4]),
                                       ("BRGHTN", "06:00:00", "HOVE", "06:10:00", "5A03", "3", [])], "Stabld")
    (plan / "apart.xml").write_text(xml(trains, diagrams))
    links = by_key(worked(plan / "apart.xml", "attune"))
    assert any(f.startswith("Would leave on 5A02 as its 2nd unit") for f in links["BI1"].faults)


def test_same_work_needs_the_same_type_trains_end_and_activities():
    from rstools.berthing.xmlread import Move, UnitDiagram

    def ud(fleet="377/4", dep=300, stops=()):
        return UnitDiagram("BI1", fleet, {0}, "L", 0, [Move("5A02", "2", "HOVEY36", "BRGHTN", dep, 900, [])],
                           static_loc="BRGHTN", stops=list(stops))
    assert nextday.same_work(ud(), ud())
    assert nextday.same_work(ud(stops=[(1, "BRGHTN", ("ATTACH",))]), ud())          # (who joined: not work)
    assert not nextday.same_work(ud(), ud(fleet="377/7"))
    assert not nextday.same_work(ud(), ud(dep=360))
    assert not nextday.same_work(ud(stops=[(1, "BRGHTN", ("CET",))]), ud())
    assert not nextday.same_work(ud(), None)


def test_a_road_open_at_the_far_end_keeps_the_order(plan):
    """Set as open at both ends, a train that comes in from London and leaves towards London still takes the
    units nearest London first; set closed at the London end, units come in and go out at the Country end."""
    w = worked(plan / "plan.xml", "berths", {("HOVEY36", "S3"): "L"})
    links = by_key(w)
    assert w.ends[("HOVEY36", "S3")] == ("L", "set")
    assert links["BI1"].next_key == "BI4" and links["BI2"].next_key == "BI3"


def test_road_ends_are_kept_and_merged(tmp_path):
    path = str(tmp_path / "ends.json")
    assert nextday.load_ends(path) == {}
    assert nextday.save_ends({("HOVEY36", "S3"): "C", ("BRGHTN", "7F"): "L"}, path)
    assert nextday.load_ends(path) == {("HOVEY36", "S3"): "C", ("BRGHTN", "7"): "L"}       # (7F is road 7)
    merged = nextday.merge_ends(nextday.load_ends(path), {("HOVEY36", "S3"): None, ("BRGHTN", "1"): ""})
    assert merged == {("BRGHTN", "7"): "L", ("BRGHTN", "1"): ""}


def test_road_ends_list_shows_the_guess_and_the_setting(plan):
    roads = nextday.road_ends([read_xml(str(plan / "plan.xml"))], {("HOVEY36", "S3"): "L"}, PLACES, NO_MODEL)
    assert [(r.loc, r.road, r.guess, r.source, r.set_to) for r in roads] == [("HOVEY36", "S3", "C", "trains", "L")]
    assert roads[0].guess_words() == "Closed at the Country end (the trains using it)"


def test_a_unit_nothing_takes_out_is_flagged_with_why(plan):
    trains, diagrams = dead_end(front_note="BI9 05+00 (F)")
    (plan / "odd.xml").write_text(xml(trains, diagrams))
    links = by_key(worked(plan / "odd.xml", "attune"))
    assert links["BI1"].faults and "BI9" in links["BI1"].faults[0]


def test_the_chart_marks_what_does_not_work_and_lists_it(plan):
    r = engine.generate([str(plan / "plan.xml")], out_dir=str(plan),
                        next_day="attune")
    assert any("checked against the berths" in w for w in r.warnings)
    wb = openpyxl.load_workbook(r.chart)
    notes = [c.value for row in wb["Notes"].iter_rows() for c in row if isinstance(c.value, str)]
    assert any("Would leave on 5A02" in n for n in notes)
    fills = {c.fill.fgColor.rgb for ws in wb.worksheets for row in ws.iter_rows() for c in row if c.value}
    assert "FFFCE4D6" in fills


def test_from_the_berths_the_chart_uses_the_worked_out_workings(plan):
    r = engine.generate([str(plan / "plan.xml")], out_dir=str(plan),
                        next_day="berths")
    assert any("worked out from the berths" in w and "differ" in w for w in r.warnings)


def test_an_unknown_next_day_mode_is_refused(plan):
    with pytest.raises(engine.BerthingError, match="not a way to find next-day workings"):
        engine.generate([str(plan / "plan.xml")], out_dir=str(plan), next_day="guess")


def test_the_next_day_list(plan):
    r = engine.next_day_list([str(plan / "plan.xml")], str(plan), next_day="berths")
    wb = openpyxl.load_workbook(r.chart)
    assert wb.sheetnames == ["Summary", "Next-day workings", "Road ends", "Unit order", "Formations to check",
                             "Roads to confirm", "Activities", "Berthing rules", "Rules read"]
    ws = wb["Next-day workings"]
    head = next(i for i in range(1, 10) if ws.cell(i, 1).value == "Night")
    rows = [[c.value for c in row] for row in ws.iter_rows(min_row=head + 1, values_only=False)]
    mon = [r for r in rows if r[0] == "Mon" and r[6] in ("BI1", "BI2")]
    assert {(r[6], r[10]) for r in mon} == {("BI1", "BI4"), ("BI2", "BI3")}
    assert all(r[15] == "No" for r in mon)                                  # not as Attune's notes have it
    assert "differ from Attune's notes" in r.summary


# ------------------------------------------------------------------------------------------- date splits
def test_date_splits_are_found_and_named():
    d = datetime.date
    items = [DS.Dated(d(2027, 5, 16), d(2027, 12, 11), frozenset(range(7)), "same"),
             DS.Dated(d(2027, 5, 16), d(2027, 9, 15), frozenset(range(7)), "summer"),
             DS.Dated(d(2027, 9, 16), d(2027, 12, 11), frozenset(range(7)), "autumn")]
    spans = DS.spans(items, d(2027, 5, 16), d(2027, 12, 11))
    assert [s.dates() for s in spans] == ["16/05/27 to 15/09/27", "16/09/27 to 11/12/27"]
    assert DS.main(spans).dates() == "16/05/27 to 15/09/27"
    named = DS.name_all(spans, {"16/09/27 to 11/12/27": "Autumn"})
    assert named[1].label() == "Autumn" and named[0].label() == spans[0].label()
    tab = DS.tab_name("Brighton Platforms and Wall Sidings", named[1], ["Brighton Platforms and Wall Si"])
    assert len(tab) <= 31 and tab.endswith("Autumn") and "/" not in tab
    assert DS.tab_name("BTN", spans[0]) == "BTN 16.05-15.09"


def test_date_split_names_are_kept(tmp_path):
    path = str(tmp_path / "names.json")
    assert DS.save_names({"16/09/27 to 11/12/27": " Autumn A ", "x": ""}, path)
    assert DS.load_names(path) == {"16/09/27 to 11/12/27": "Autumn A"}
    assert DS.merge_names({"a": "A", "b": "B"}, {"a": "", "c": "C"}) == {"b": "B", "c": "C"}


def split_plan():
    """BI1 berths at Hove Yard road S3 all timetable, but from 16/09/27 it comes in later (5A04) and works BI5 in the
    morning, not BI3."""
    trains = [train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S3")]),
              train("5A04", "4", [("BRGHTN", "22:30:00", "HOVEY36", "23:00:00", "", "S3")]),
              train("5A02", "2", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "S3", "")])]
    diagrams = [dated(diagram(1, "377/4", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [1])],
                              "BI3 05+00"), "2027-05-16", "2027-09-15"),
                dated(diagram(1, "377/4", [("BRGHTN", "22:30:00", "HOVEY36", "23:00:00", "5A04", "4", [1])],
                              "BI5 05+00"), "2027-09-16", "2027-12-11"),
                dated(diagram(3, "377/4", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "5A02", "2", [3])],
                              "Stabld"), "2027-05-16", "2027-09-15"),
                dated(diagram(5, "377/4", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "5A02", "2", [5])],
                              "Stabld"), "2027-09-16", "2027-12-11")]
    return xml(trains, diagrams, start="2027-05-16", end="2027-12-11")


def test_a_chart_gets_a_tab_for_each_date_split_that_changes_it(plan):
    (plan / "split.xml").write_text(split_plan())
    r = engine.generate([str(plan / "split.xml")], out_dir=str(plan),
                        split_dates=True, split_names={"16/09/27 to 11/12/27": "Autumn"})
    names = openpyxl.load_workbook(r.chart, read_only=True).sheetnames
    split = [n for n in names if n.endswith("Autumn") and n.startswith("Hove Yard")]   # (Brighton too: its
    #                                                                 departures no unit is linked into, 4.45.1)
    assert len(split) == 1 and names[names.index(split[0]) - 1] + " Autumn" == split[0]   # (after the base tab)
    assert any(w.startswith("Date splits:") for w in r.warnings)
    said = next(w for w in r.warnings if w.startswith("Date splits:"))
    assert said in r.notes and "Note: " + said in engine.log_lines(r)            # (only informs: a note)
    plain = engine.generate([str(plan / "split.xml")], out_dir=str(plan))
    assert any("has date splits" in w for w in plain.warnings)
    assert next(w for w in plain.warnings if "has date splits" in w) in plain.notes


def test_a_cwn_splits_causes_cover_only_its_days(plan):
    """The CWN split's note on what each part changes names only changes on the CWN's own weekdays."""
    from cwn_compare.datesplit import split_causes
    x = [read_xml(str((plan / "split.xml").write_text(split_plan()) and plan / "split.xml"), 0)]
    spans = engine.shown_parts(x)[0]
    every = split_causes(x, spans)
    assert every.startswith("The main part is 16/05/27 to 15/09/27. What the other parts change: 16/09/27 to "
                            "11/12/27: ") and "train" in every
    sat = split_causes(x, spans, {5})
    assert "on the CWN's days (Sat)" in sat
    for x0 in x:
        for d in x0.diagrams:
            d.days = [0, 1, 2, 3, 4]                                            # (a weekday-only change)
    assert "16/09/27 to 11/12/27: no change on these days" in split_causes(x, spans, {5})


def test_a_temporary_change_is_compared_on_the_days_both_parts_have():
    """A Monday to Friday part lacks the Saturday-only BI1: that is no temporary change."""
    from rstools.berthing.xmlread import Move, UnitDiagram
    d = datetime.date

    def one(key, days):
        return UnitDiagram(key, "377/4", set(days), "L", 0, [Move("1A01", "1A01", "BRGHTN", "HOVEY36", 0, 60, [])], [],
                           start="2027-05-16", end="2027-12-11")
    x = SimpleNamespace(start="2027-05-16", end="2027-12-11", diagrams=[one("BI1", {5}), one("BI2", range(5))])
    spans = [DS.Span(d(2027, 5, 16), d(2027, 10, 3)), DS.Span(d(2027, 10, 4), d(2027, 10, 8)),
             DS.Span(d(2027, 10, 9), d(2027, 12, 11))]
    assert engine.temporary_changes([x], spans) == []


def later_plan(headcode="5A09", arrive="22:30:00", road="S3"):
    """BI1 berths at Hove Yard all timetable; from 16/09/27 its train is `headcode`, arriving at `arrive` on road
    `road` (the defaults: only the headcode changes, which the chart does not show). BI7 (a passenger train in, 2A07)
    berths there only until 15/09/27: the XML has no later version of it (it has no date split of its own)."""
    end = int(arrive[:2]) * 60 + int(arrive[3:5]) - 30
    dep = f"{end // 60:02d}:{end % 60:02d}:00"
    trains = [train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S3")]),
              train(headcode, "9", [("BRGHTN", dep, "HOVEY36", arrive, "", road)]),
              train("5A02", "2", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "S3", "")]),
              train("2A07", "7", [("BRGHTN", "20:30:00", "HOVEY36", "21:00:00", "", "S3")]),
              train("5A08", "8", [("HOVEY36", "06:00:00", "BRGHTN", "06:30:00", "S3", "")])]
    diagrams = [dated(diagram(1, "377/4", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [1])],
                              "BI3 05+00"), "2027-05-16", "2027-09-15"),
                dated(diagram(1, "377/4", [("BRGHTN", dep, "HOVEY36", arrive, headcode, "9", [1])],
                              "BI3 05+00"), "2027-09-16", "2027-12-11"),
                diagram(3, "377/4", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "5A02", "2", [3])], "Stabld"),
                dated(diagram(7, "377/4", [("BRGHTN", "20:30:00", "HOVEY36", "21:00:00", "2A07", "7", [7])],
                              "BI8 06+00"), "2027-05-16", "2027-09-15"),
                diagram(8, "377/4", [("HOVEY36", "06:00:00", "BRGHTN", "06:30:00", "5A08", "8", [8])], "Stabld")]
    return xml(trains, diagrams, start="2027-05-16", end="2027-12-11")


def chart_tabs(plan, text, **kw):
    """The chart made from `text` with Split tabs by date: its date-split warning and, for each of Hove Yard's tabs
    the split made, every value on it."""
    (plan / "later.xml").write_text(text)
    r = engine.generate([str(plan / "later.xml")], out_dir=str(plan), split_dates=True, **kw)
    wb = openpyxl.load_workbook(r.chart, read_only=True)
    tabs = {n: {str(v) for row in wb[n].iter_rows(values_only=True) for v in row if v is not None}
            for n in wb.sheetnames if n.startswith("Hove Yard")
            if any(str(v).startswith("Runs ") for row in wb[n].iter_rows(max_row=3, values_only=True) for v in row)}
    wb.close()
    return next(w for w in r.warnings if w.startswith("Date splits:")), tabs


def test_a_split_only_in_what_the_chart_does_not_show_makes_no_tabs(plan):
    """A new headcode with the same times and road, and a diagram that simply ends (shown on as before), make one
    tab for the location, not one for each part."""
    said, tabs = chart_tabs(plan, later_plan())
    assert tabs == {} and "No sheet differs between them" in said
    assert "16/09/27 to 11/12/27 (2 diagrams – SNGX – 2A)" in said
    assert "16/05/27 to 15/09/27 (Main part)" in said


@pytest.mark.parametrize("change", [{"arrive": "22:45:00"}, {"road": "S9"}])
def test_a_visible_change_splits_the_tab_and_every_train_shows_on_each(plan, change):
    """A later arrival or another road gives the location a tab for each part, and BI7, which has no version in the
    later part, still shows on both (as the nearest part has it)."""
    said, tabs = chart_tabs(plan, later_plan(**change))
    assert len(tabs) == 2 and "between them, so each has its base tab" in said, said   # (Brighton too: chart_tabs)
    for values in tabs.values():
        assert any("2100" in v for v in values), values
        assert any("05+00" in v for v in values) and any("06+00" in v for v in values)
    later = next(v for n, v in tabs.items() if n.endswith("16.09-11.12"))
    if "arrive" in change:
        assert any("22+45" in v for v in later) and not any("22+30" in v for v in later)


def test_a_split_tab_is_in_its_parts_colour_and_the_base_tab_keeps_the_layouts(plan):
    """(22 Dec 2026, the owner) each date split's own tab takes its part's colour, as on the Calendar, never one of
    the layout's tab colours nor red; the base tab keeps the layout's colour."""
    (plan / "later.xml").write_text(later_plan(arrive="22:45:00"))
    r = engine.generate([str(plan / "later.xml")], out_dir=str(plan), split_dates=True)
    wb = openpyxl.load_workbook(r.chart)
    layout = {ws.sheet_properties.tabColor.rgb[-6:] for ws in wb.worksheets
              if ws.sheet_properties.tabColor is not None and "." not in ws.title}
    base = wb["Hove Yard"].sheet_properties.tabColor
    split = next(ws for ws in wb.worksheets if ws.title.startswith("Hove Yard 16.09"))
    colour = split.sheet_properties.tabColor.rgb[-6:]
    wb.close()
    assert colour in DS.COLOURS and colour not in layout and colour != engine.RED_TAB
    assert base is None or base.rgb[-6:] != colour


def test_a_chart_read_back_as_a_layout_drops_its_red_tab_and_fault_lines(plan):
    """A chart used as the next chart's layout does not carry its red tab nor its lines about faults or a suspect
    date split: they are worked out afresh each time."""
    from rstools.berthing.layout import read_chart
    from rstools.berthing.mapping import load
    (plan / "later.xml").write_text(later_plan(arrive="22:45:00"))
    r = engine.generate([str(plan / "later.xml")], out_dir=str(plan), split_dates=True)
    wb = openpyxl.load_workbook(r.chart)
    ws = next(w for w in wb.worksheets if w.title.startswith("Hove Yard 16.09"))
    ws.cell(1, 1).value = engine.ORDER_ONLY_LINE.format(base="Hove Yard")
    name = ws.title
    for w in (ws, wb["Brighton"]):
        w.sheet_properties.tabColor = "FF" + engine.RED_TAB
    notes = wb["Notes"] if "Notes" in wb.sheetnames else wb.create_sheet("Notes")
    notes.cell(notes.max_row + 2, 1).value = engine.red_note([name])
    wb.save(plan / "again.xlsx")
    back = {sh.name: sh for sh in read_chart(str(plan / "again.xlsx"), load()).sheets}
    assert back[name].tab == "" and not any("may only be due" in a for a, _b in back[name].preface)
    assert back["Brighton"].tab == engine.RED_TAB            # (red in the layout itself, not named red: kept)


def _sheet(*rows):
    """A one-berth sheet: each row's cells (column: (text, came, goes))."""
    from rstools.berthing.layout import Block, Cell, CellAbout, GridSheet
    units = {}
    for n, row in enumerate(rows):
        cells = [None] * 16
        for col, (text, came, goes, nxt) in row.items():
            cells[col] = Cell(text, about=CellAbout(came=came, goes=goes, next=nxt))
        units[n] = cells
    return GridSheet("Victoria", tab="00B0F0", blocks=[Block("Plat 15", units=units)])


IN_A = ("2F67", "BRGHTN", 84300)
IN_B = ("1L71", "LTLHMPT", 85980)
OUT_A = (("1L06", "BRGHTN", 25200, "157"),)


def test_a_split_only_in_unit_order_or_links_is_said_to_be_maybe_an_error():
    """(22 Dec 2026) Victoria's summer tab: the same trains in and out, at the same times on the same platform,
    only on other rows with other next-day workings. Another time or train is a real change."""
    base = _sheet({0: ("4 377 2325", IN_A, (), "BI157")}, {0: ("4 377 2333", IN_B, (), "BI156")})
    moved = _sheet({0: ("4 377 2333", IN_B, (), "BI157")}, {0: ("4 377 2325", IN_A, (), "BI156")})
    later = _sheet({0: ("4 377 2340", IN_A, (), "BI157")}, {0: ("4 377 2333", IN_B, (), "BI156")})
    assert engine._order_only(base, moved)
    assert not engine._order_only(base, later)
    assert not engine._order_only(base, _sheet({0: ("4 377 2325", IN_A, (), "")}))
    other = _sheet({0: ("4 377 2325", IN_A, (), "BI157")}, {0: ("4 377 2333", ("1L73", "LTLHMPT", 85980), (), "")})
    assert not engine._order_only(base, other)


def test_a_tab_with_a_unit_to_check_is_red_until_the_fault_is_gone():
    """(22 Dec 2026, the owner) a light orange cell or a broken berthing rule makes the tab red, with a line saying
    why; a missing activity or a note-only rule does not; a chart of the plan put right keeps the layout's colour."""
    from rstools.berthing.chart import FLAG_FILL
    from rstools.berthing import rules as R
    from rstools.berthing.rules import NOTE_KINDS
    sheet = _sheet({0: ("4 377 2325", IN_A, OUT_A, "BI157")})
    assert engine.red_tabs(engine.Layout("t", sheets=[sheet]), {R.OVER: "FF7C80"}) == []
    assert sheet.tab == "00B0F0" and not sheet.preface
    cell = sheet.blocks[0].units[0][0]
    cell.fill = "FFC000"                                        # (a missing activity: not a fault)
    assert engine.red_tabs(engine.Layout("t", sheets=[sheet]), {R.OVER: "FF7C80"}) == []
    cell.fill, cell.rule = "FF7C80", True
    note = next(iter(NOTE_KINDS))
    assert engine.red_tabs(engine.Layout("t", sheets=[sheet]), {note: "FF7C80"}) == []
    assert engine.red_tabs(engine.Layout("t", sheets=[sheet]), {R.OVER: "FF7C80"}) == ["Victoria"]
    assert sheet.tab == engine.RED_TAB and not sheet.preface
    fresh = _sheet({0: ("4 377 2325", IN_A, OUT_A, "BI157")})
    fresh.blocks[0].units[0][0].fill = FLAG_FILL
    assert engine.red_tabs(engine.Layout("t", sheets=[fresh])) == ["Victoria"]


def returning_plan(ranges):
    """BI1 berths at Hove Yard all timetable: arriving 22:30 (the base timetable) except over `ranges`
    ((start, end) dates), where it arrives at 22:45. Each 22:45 range is its own part of the date split."""
    trains = [train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S3")]),
              train("5A09", "9", [("BRGHTN", "22:15:00", "HOVEY36", "22:45:00", "", "S3")]),
              train("5A02", "2", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "S3", "")])]
    late = [(datetime.date.fromisoformat(a), datetime.date.fromisoformat(b)) for a, b in ranges]
    edges, day = [], datetime.date(2027, 5, 16)
    for a, b in late:
        edges.append((day, a - datetime.timedelta(days=1), "5A01", "22:00:00", "22:30:00", "1"))
        edges.append((a, b, "5A09", "22:15:00", "22:45:00", "9"))
        day = b + datetime.timedelta(days=1)
    edges.append((day, datetime.date(2027, 12, 11), "5A01", "22:00:00", "22:30:00", "1"))
    diagrams = [dated(diagram(1, "377/4", [("BRGHTN", dep, "HOVEY36", arr, hc, tid, [1])], "BI3 05+00"),
                      f"{a:%Y-%m-%d}", f"{b:%Y-%m-%d}") for a, b, hc, dep, arr, tid in edges]
    diagrams.append(diagram(3, "377/4", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "5A02", "2", [3])], "Stabld"))
    return xml(trains, diagrams, start="2027-05-16", end="2027-12-11")


def runs_lines(plan, text):
    """The chart made from `text` with Split tabs by date: each of Hove Yard's split tabs' name and its 'Runs ...'
    line (Brighton's departures, which no unit is linked into, have tabs of their own)."""
    (plan / "back.xml").write_text(text)
    r = engine.generate([str(plan / "back.xml")], out_dir=str(plan), split_dates=True)
    wb = openpyxl.load_workbook(r.chart, read_only=True)
    out = {}
    for n in [n for n in wb.sheetnames if n.startswith("Hove Yard")]:
        got = [str(v) for row in wb[n].iter_rows(max_row=3, values_only=True) for v in row
               if str(v).startswith("Runs ")]
        if got:
            out[n] = got[0]
    wb.close()
    return r, out


def test_a_return_to_the_base_timetable_shares_the_base_tab(plan):
    """The owner's choice (4.37.25): base timetable, a summer change, then the base timetable again: the location
    has its base tab (its own name, first) naming both base ranges, and one tab for the summer."""
    r, tabs = runs_lines(plan, returning_plan([("2027-07-16", "2027-08-31")]))
    assert list(tabs) == ["Hove Yard", "Hove Yard 16.07-31.08"], tabs
    assert tabs["Hove Yard"].startswith("Runs 16/05/27 to 15/07/27 and 01/09/27 to 11/12/27, week of Fri")
    assert tabs["Hove Yard 16.07-31.08"].startswith("Runs 16/07/27 to 31/08/27, week of Fri")
    said = next(w for w in r.warnings if w.startswith("Date splits:"))
    assert said.startswith("Date splits: 16/05/27 to 15/07/27 (Main part)") or "(Main part)" in said.split(",")[0]
    assert "base tab" in said


def test_parts_that_show_a_location_alike_share_one_tab(plan):
    """Two separate 22:45 periods show Hove Yard the same: one tab for both, naming both ranges."""
    _r, tabs = runs_lines(plan, returning_plan([("2027-06-11", "2027-07-01"), ("2027-08-13", "2027-09-02")]))
    assert len(tabs) == 2, tabs
    other = next(v for n, v in tabs.items() if n != "Hove Yard")
    assert other.startswith("Runs 11/06/27 to 01/07/27 and 13/08/27 to 02/09/27, week of Fri"), other
    assert tabs["Hove Yard"].startswith("Runs 16/05/27 to 10/06/27, 02/07/27 to 12/08/27 and 03/09/27 to 11/12/27")


def test_the_next_day_list_has_the_base_timetable_first_with_its_return(plan):
    """4.37.25, as on the berthing chart: the next-day list's first sheet is the base timetable's, named by its
    first dates and listing every part whose list is the same (its return after the summer, too)."""
    (plan / "b.xml").write_text(returning_plan([("2027-07-16", "2027-08-31")]))
    r = engine.next_day_list([str(plan / "b.xml")], out_dir=str(plan), split_dates=True, check_rules=False)
    wb = openpyxl.load_workbook(r.chart)
    assert wb.sheetnames[:3] == ["Summary", "16-05-27 to 15-07-27", "16-07-27 to 31-08-27"]
    assert wb["16-05-27 to 15-07-27"]["A1"].value == ("Next-day diagram numbers – 16/05/27 to 15/07/27 and "
                                                       "01/09/27 to 11/12/27")
    said = [str(row[0]) for row in wb["Summary"].iter_rows(values_only=True)]
    assert "16/05/27 to 15/07/27 and 01/09/27 to 11/12/27: next-day workings found" in said


def test_each_part_is_shown_for_a_whole_week_inside_it(plan):
    """The week runs from a Friday night to the next Saturday morning, both inside the part; a part too short for
    one says so. The split tabs name the week."""
    d = datetime.date
    assert engine.week_words(DS.Span(d(2027, 9, 16), d(2027, 12, 11))) == "week of Fri 17/09/27 to Sat 25/09/27"
    assert engine.week_of(DS.Span(d(2027, 9, 17), d(2027, 9, 25))) == DS.Span(d(2027, 9, 17), d(2027, 9, 25))
    assert engine.week_of(DS.Span(d(2027, 9, 18), d(2027, 9, 27))) is None
    assert engine.week_words(DS.Span(d(2027, 9, 18), d(2027, 9, 27))).startswith("shorter than a week")
    _said, tabs = chart_tabs(plan, later_plan(arrive="22:45:00"))
    later = next(v for n, v in tabs.items() if n.endswith("16.09-11.12"))
    assert any(v.endswith("week of Fri 17/09/27 to Sat 25/09/27") for v in later), later


def test_a_part_shows_its_week_s_diagrams_first():
    """Within a part, the diagram of the week shown wins over another version the part also has."""
    from rstools.berthing.stays import _choose
    from types import SimpleNamespace as NS
    span = DS.Span(datetime.date(2027, 9, 16), datetime.date(2027, 12, 11))

    def diag(start, end, plan):
        return NS(key="BI1", days={4}, start=start, end=end, plan=plan, source=0, moves=[])
    early = diag("2027-09-16", "2027-09-30", "L")
    late = diag("2027-10-01", "2027-12-11", "L")
    best = _choose([NS(diagrams=[late, early])], engine._keep_for(span, [span]))
    assert best[(4, "BI1")] is early


def test_a_sheet_compares_only_what_the_chart_shows():
    """Which row a unit is on and the STP or check marking are not differences; a time, the unit type (its
    colour too) and the berth are."""
    from rstools.berthing.layout import Block, Cell, GridSheet

    def sheet(rows, label="S3"):
        return GridSheet("Hove", blocks=[Block(label, units=dict(enumerate(rows)))])
    a = [Cell("4 377 22+30"), None], [Cell("4 387 21+00", "00B050"), Cell("4 387 05+00")]
    base = engine._sheet_sig(sheet(a))
    assert engine._sheet_sig(sheet(a[::-1])) == base
    assert engine._sheet_sig(sheet([[Cell("4 377 22+30", bold=True, fill="E4DFEC"), None], a[1]])) == base
    assert engine._sheet_sig(sheet([[Cell("4 377 22+45"), None], a[1]])) != base
    assert engine._sheet_sig(sheet([a[0], [Cell("4 387 21+00", "FF0000"), Cell("4 387 05+00")]])) != base
    assert engine._sheet_sig(sheet(a, "S4")) != base


def test_the_date_splits_say_what_each_changes(plan):
    (plan / "later.xml").write_text(later_plan())
    spans, info = engine.describe_date_splits([str(plan / "later.xml")])
    main, later = (info[s.dates()] for s in spans)
    assert main.main and main.text() == "Main part"
    assert (later.diagrams, later.missing, later.operators, later.groups) == (2, 1, ("SNGX",), ("2A",))
    assert "1 diagram has no version in these dates" in later.detail()
    many = engine.SplitInfo(3, 0, ("SNGX", "TLGN"), ("1A", "1B", "2C"))
    assert many.text(most=2) == "3 diagrams – SNGX, TLGN – 1A, 1B, 1 more"


def write_cwn(path, diag="3"):
    """A CWN tab for Hove Yard: 5A02 worked by diagram 3 (`diag`), and 5Z99 (not in the XML)."""
    wb = openpyxl.Workbook()
    wb.active.title = "Cover"
    ws = wb.create_sheet("HOVEY36")
    ws["A1"] = "Hove Yard (HOVEY36)"
    for c, h in enumerate(["ID", "DAYS", "TIME", "PL", "DESTINATION", "UNIT", "AM", "PM", "DIAG"], 1):
        ws.cell(2, c, h)
    for c, v in enumerate(["5A02", "", "05/00", "S3", "Brighton", "377/4", "", "XBI", diag], 1):
        ws.cell(3, c, v)
    for c, v in enumerate(["5Z99", "", "06/00", "S3", "Brighton", "377/4", "", "XBI", "77"], 1):
        ws.cell(4, c, v)
    link = wb["Cover"].cell(1, 1, "Hove Yard")
    link.hyperlink = "#'HOVEY36'!A1"
    wb.save(path)


def test_a_cwn_is_split_by_date(plan):
    from cwn_compare.datesplit import split_cwn
    (plan / "split.xml").write_text(split_plan())
    write_cwn(str(plan / "cwn.xlsx"))
    r = split_cwn(str(plan / "cwn.xlsx"), [str(plan / "split.xml")], str(plan), colour="92D050",
                  names={"16/09/27 to 11/12/27": "Autumn"})
    wb = openpyxl.load_workbook(r["path"])
    assert wb.sheetnames == ["Cover", "HOVEY36", "HOVEY36 Autumn"]          # (the base tab keeps its name)
    own, autumn = wb["HOVEY36"], wb["HOVEY36 Autumn"]
    assert own["I3"].value == "3" and autumn["I3"].value == "5"
    assert autumn["I3"].fill.fgColor.rgb == "FF92D050"
    assert autumn["I4"].value == "77"                                       # not in the XML: the same
    assert autumn["A1"].value == "Hove Yard (HOVEY36) – Autumn (16/09/27 to 11/12/27)"
    link = wb["Cover"]["A1"].hyperlink
    assert (link.location or link.target).lstrip("#") == "'HOVEY36'!A1"    # links still find the base tab
    assert own["A1"].value == "Hove Yard (HOVEY36) – 16/05/27 to 15/09/27"
    assert r["warnings"] and "could not be matched" in r["warnings"][0]
    assert r["notes"][0].startswith("The main part is 16/05/27 to 15/09/27. What the other parts change: Autumn:")


def test_a_cwn_diagram_with_a_letter_is_the_xmls_diagram(plan):
    """The CWN writes diagram 3 as '3A': it is matched to the XML's BI3, and the letter stays on the new number."""
    from cwn_compare.datesplit import split_cwn
    (plan / "split.xml").write_text(split_plan())
    write_cwn(str(plan / "cwn.xlsx"), "3A")
    r = split_cwn(str(plan / "cwn.xlsx"), [str(plan / "split.xml")], str(plan))
    wb = openpyxl.load_workbook(r["path"])
    assert wb["HOVEY36"]["I3"].value == "3A" and wb["HOVEY36 16.09-11.12"]["I3"].value == "5A"
    assert "1 unit row could not" in r["warnings"][0]                       # 5Z99 only


def test_a_cwn_without_date_splits_is_left_alone(plan):
    from cwn_compare.datesplit import split_cwn
    write_cwn(str(plan / "cwn.xlsx"))
    r = split_cwn(str(plan / "cwn.xlsx"), [str(plan / "plan.xml")], str(plan))
    assert r["path"] == "" and "no date splits" in r["summary"]


def make_smoke(folder):
    """The exe smoke tests' files: an XML with a date split and a CWN made from it."""
    with open(os.path.join(folder, "split.xml"), "w") as fh:
        fh.write(split_plan())
    write_cwn(os.path.join(folder, "split_cwn.xlsx"))


def test_rows_left_off_move_the_rest_up_with_their_links_and_heights():
    from cwn_compare.datesplit import _drop_rows
    wb = openpyxl.Workbook()
    ws = wb.active
    for r in range(1, 11):
        ws.cell(r, 1, f"r{r}")
    ws.cell(8, 2, "link").hyperlink = "#'Other'!A1"
    ws.row_dimensions[9].height = 30
    ws.merge_cells("C9:D10")
    ws.merge_cells("C3:D3")
    _drop_rows(ws, [(7, 7), (3, 4)])
    assert [ws.cell(r, 1).value for r in range(1, 8)] == ["r1", "r2", "r5", "r6", "r8", "r9", "r10"]
    assert ws.cell(5, 2).hyperlink.ref == "B5" and ws.row_dimensions[6].height == 30
    assert [str(m) for m in ws.merged_cells.ranges] == ["C6:D7"]


def test_split_tabs_keep_frozen_headings_print_titles_filter_validations_and_formats(plan):
    """openpyxl's copy left these behind on every split tab; rows left off a part take theirs with them."""
    from openpyxl.formatting.rule import CellIsRule
    from openpyxl.styles import PatternFill
    from openpyxl.worksheet.datavalidation import DataValidation
    from cwn_compare.datesplit import split_cwn
    text = split_plan()
    start = text.index('<unitDiagram startdate="2027-09-16" enddate="2027-12-11" id="5"')
    text = text[:start] + text[text.index("</unitDiagram>", start) + len("</unitDiagram>"):]
    (plan / "ends.xml").write_text(text.replace('<train id="5A02"', '<train validFrom="2027-05-16" '
                                                'validUntil="2027-09-15" id="5A02"'))
    write_cwn(str(plan / "cwn.xlsx"))
    wb = openpyxl.load_workbook(plan / "cwn.xlsx")
    ws = wb["HOVEY36"]
    ws.freeze_panes = "A3"
    ws.print_title_rows = "2:2"
    ws.auto_filter.ref = "A2:I4"
    ws.oddHeader.center.text = "Hove Yard"
    dv = DataValidation(type="list", formula1='"S3,S4"')
    ws.add_data_validation(dv)
    dv.add("D3:D4")
    ws.conditional_formatting.add("A3:A4", CellIsRule(operator="equal", formula=['"5Z99"'],
                                                      fill=PatternFill("solid", fgColor="FFFF0000")))
    wb.save(plan / "cwn.xlsx")
    r = split_cwn(str(plan / "cwn.xlsx"), [str(plan / "ends.xml")], str(plan), name="kept")
    wb = openpyxl.load_workbook(r["path"])
    own, autumn = wb["HOVEY36"], wb["HOVEY36 16.09-11.12"]
    assert autumn["A3"].value == "5Z99"                                 # 5A02 left off: 5Z99 moved up a row
    for tab, last, rows in ((own, 4, "3:4"), (autumn, 3, "3")):
        assert tab.freeze_panes == "A3" and tab.print_title_rows == "$2:$2" and tab.oddHeader.center.text == "Hove Yard"
        assert tab.auto_filter.ref == f"A2:I{last}"
        validations = [str(d.sqref) for d in tab.data_validations.dataValidation]
        assert validations == [":".join("D" + r for r in rows.split(":"))]
        assert [str(cf.sqref) for cf in tab.conditional_formatting] == [":".join("A" + r for r in rows.split(":"))]
    assert not autumn.sheet_view.tabSelected


def test_a_cwn_split_has_its_base_tab_first_and_parts_alike_share_a_tab(plan, monkeypatch):
    """The owner's choice (4.37.25), as on the berthing chart: the base tab keeps the tab's own name and lists
    every part that runs it as the base timetable does (a return to it after a change, too); parts that change it
    alike share one tab, which lists all their dates; so do their separate files."""
    from cwn_compare import datesplit as CS
    d = datetime.date
    a, b, c, e, f = (DS.Span(d(2027, 5, 16), d(2027, 6, 10)), DS.Span(d(2027, 6, 11), d(2027, 7, 1)),
                     DS.Span(d(2027, 7, 2), d(2027, 8, 12)), DS.Span(d(2027, 8, 13), d(2027, 9, 2)),
                     DS.Span(d(2027, 9, 3), d(2027, 12, 11)))
    tabs = {"HOVEY36": {b.dates(): CS.TabPlan(diag={3: "5"}), c.dates(): CS.TabPlan(),
                        e.dates(): CS.TabPlan(diag={3: "5"}), f.dates(): CS.TabPlan(diag={3: "7"})}}
    monkeypatch.setattr(CS, "plan", lambda *_a, **_k: CS.Plan([a, b, c, e, f], c, tabs))
    (plan / "split.xml").write_text(split_plan())
    write_cwn(str(plan / "cwn.xlsx"))
    r = CS.split_cwn(str(plan / "cwn.xlsx"), [str(plan / "split.xml")], str(plan), name="alike")
    wb = openpyxl.load_workbook(r["path"])
    assert wb.sheetnames == ["Cover", "HOVEY36", "HOVEY36 11.06-01.07", "HOVEY36 03.09-11.12"]
    assert wb["HOVEY36"]["A1"].value.endswith(" – 16/05/27 to 10/06/27 and 02/07/27 to 12/08/27")
    assert wb["HOVEY36"]["I3"].value == "3"
    shared = wb["HOVEY36 11.06-01.07"]
    assert shared["A1"].value.endswith(" – 11/06/27 to 01/07/27 and 13/08/27 to 02/09/27")
    assert shared["I3"].value == "5" and wb["HOVEY36 03.09-11.12"]["I3"].value == "7"
    r = CS.split_cwn(str(plan / "cwn.xlsx"), [str(plan / "split.xml")], str(plan), name="each", separate=True)
    assert len(r["paths"]) == 3
    heads = [openpyxl.load_workbook(x)["HOVEY36"]["A1"].value for x in r["paths"]]
    assert heads[0].endswith("16/05/27 to 10/06/27 and 02/07/27 to 12/08/27")
    assert heads[1].endswith("11/06/27 to 01/07/27 and 13/08/27 to 02/09/27")
    assert heads[2].endswith("03/09/27 to 11/12/27")


def test_parts_are_grouped_base_first():
    """rstools.datesplit.grouped: the main part and those shown as it first, then each other way, in date order."""
    d = datetime.date
    p = [DS.Span(d(2027, 1, 1 + 3 * i), d(2027, 1, 3 + 3 * i)) for i in range(5)]
    way = {p[0]: "x", p[1]: None, p[3]: "x", p[4]: "y"}
    assert DS.grouped(p[2], p, way.get) == [[p[2], p[1]], [p[0], p[3]], [p[4]]]
    assert DS.grouped(p[2], [], way.get) == [[p[2]]]
    named = DS.Span(d(2027, 1, 7), d(2027, 1, 9), "Summer")
    assert DS.parts_words([p[4], named, p[0]]) == ("01/01/27 to 03/01/27, Summer (07/01/27 to 09/01/27) and "
                                                   "13/01/27 to 15/01/27")


def test_a_train_with_no_diagram_in_a_part_is_marked_or_left_off(plan):
    """With no diagram for 5A02 from 16/09/27: kept and marked while the train runs, left off once it ends."""
    from cwn_compare.datesplit import split_cwn
    text = split_plan()
    start = text.index('<unitDiagram startdate="2027-09-16" enddate="2027-12-11" id="5"')
    text = text[:start] + text[text.index("</unitDiagram>", start) + len("</unitDiagram>"):]
    (plan / "bare.xml").write_text(text)
    (plan / "ends.xml").write_text(text.replace('<train id="5A02"', '<train validFrom="2027-05-16" '
                                                'validUntil="2027-09-15" id="5A02"'))
    write_cwn(str(plan / "cwn.xlsx"))
    r = split_cwn(str(plan / "cwn.xlsx"), [str(plan / "bare.xml")], str(plan), name="bare")
    autumn = openpyxl.load_workbook(r["path"])["HOVEY36 16.09-11.12"]
    assert autumn["A3"].value == "5A02" and autumn["I3"].value == "3" and "No unit diagram" in autumn["I3"].comment.text
    assert any("no diagram in the XML" in w for w in r["warnings"])
    r = split_cwn(str(plan / "cwn.xlsx"), [str(plan / "ends.xml")], str(plan), name="ends")
    autumn = openpyxl.load_workbook(r["path"])["HOVEY36 16.09-11.12"]
    assert autumn["A3"].value == "5Z99"                                   # 5A02 has stopped running: left off


def test_arrivals_right_departures_left_and_no_gap_between_units_leaving_together(plan):
    """BI6 (21:30) and BI1 (22:30) come in apart, with BI8 (22:00) between them, and leave coupled on 5A02: they
    sit on rows next to each other, BI8 after them; FINISH cells are aligned right, START cells left."""
    trains = [train("5A05", "5", [("BRGHTN", "21:00:00", "HOVEY36", "21:30:00", "", "S3")]),
              train("5A06", "6", [("BRGHTN", "21:30:00", "HOVEY36", "22:00:00", "", "S3")]),
              train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S3")]),
              train("5A02", "2", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "S3", "")]),
              train("5A07", "7", [("HOVEY36", "06:00:00", "BRGHTN", "06:30:00", "S3", "")])]
    dg = [diagram(1, "377/4", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [])], "BI3 05+00 (F)"),
          diagram(6, "377/4", [("BRGHTN", "21:00:00", "HOVEY36", "21:30:00", "5A05", "5", [])], "BI4 05+00 (R)"),
          diagram(8, "377/4", [("BRGHTN", "21:30:00", "HOVEY36", "22:00:00", "5A06", "6", [])], "BI9 06+00"),
          diagram(3, "377/4", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "5A02", "2", [3, 4])], "Stabld"),
          diagram(4, "377/4", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "5A02", "2", [3, 4])], "Stabld"),
          diagram(9, "377/4", [("HOVEY36", "06:00:00", "BRGHTN", "06:30:00", "5A07", "7", [])], "Stabld")]
    (plan / "gap.xml").write_text(xml(trains, dg))
    ws = openpyxl.load_workbook(engine.generate([str(plan / "gap.xml")], out_dir=str(plan)).chart)["Hove Yard"]
    mon = [c.value for c in ws[1]].index("MON FINISH") + 1
    rows = {ws.cell(r, mon).value: r for r in range(2, ws.max_row + 1) if ws.cell(r, mon).value}
    assert rows["4 377 21+30"] == rows["4 377 22+30"] + 1 and rows["4 377 22+00"] == rows["4 377 21+30"] + 1
    assert ws.cell(rows["4 377 22+30"], mon).alignment.horizontal == "right"
    assert ws.cell(rows["4 377 22+30"], mon + 1).alignment.horizontal == "left"


def test_a_coupled_arrivals_later_unit_sits_right_under_the_first(plan):
    """BI1 and BI6 come in coupled on 5A01 at 22:30: the first row shows '(4 377) 22+30' aligned right, the second
    '(4 377)' with blank room as wide as ' 22+30' after it, so the two units line up."""
    from rstools.berthing.writer import pad_format
    trains = [train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S3")]),
              train("5A02", "2", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "S3", "")]),
              train("5A07", "7", [("HOVEY36", "06:00:00", "BRGHTN", "06:30:00", "S3", "")])]
    dg = [diagram(1, "377/4", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [1, 6])], "BI3 06+00"),
          diagram(6, "377/4", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [1, 6])], "BI4 05+00"),
          diagram(3, "377/4", [("HOVEY36", "06:00:00", "BRGHTN", "06:30:00", "5A07", "7", [])], "Stabld"),
          diagram(4, "377/4", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "5A02", "2", [])], "Stabld")]
    (plan / "pair.xml").write_text(xml(trains, dg))
    ws = openpyxl.load_workbook(engine.generate([str(plan / "pair.xml")], out_dir=str(plan)).chart)["Hove Yard"]
    mon = [c.value for c in ws[1]].index("MON FINISH") + 1
    rows = [r for r in range(2, ws.max_row + 1) if ws.cell(r, mon).value]
    first, second = ws.cell(rows[0], mon), ws.cell(rows[1], mon)
    assert first.value == "(4 377) 22+30" and second.value == "(4 377)" and rows[1] == rows[0] + 1
    assert second.alignment.horizontal == "right" and second.number_format == pad_format(" 22+30") == "@_ _2_2_+_3_0"
    assert first.number_format == "General"
    for c in range(3, 19, 2):                                           # every FINISH column, every night
        if ws.cell(rows[1], c).value:
            assert ws.cell(rows[1], c).number_format.startswith("@_ ")


def test_the_next_day_summary_leaves_out_zero_counts_and_agrees():
    assert engine.next_day_summary(0, 0, 7) == "0 next-day workings listed: 7 need checking."
    assert engine.next_day_summary(5, 1, 1) == ("5 next-day workings listed: 1 differs from Attune's notes, "
                                                "1 needs checking.")
    assert engine.next_day_summary(1, 0, 0) == "1 next-day working listed."


def test_the_charts_notes_line_leaves_out_zero_counts_and_agrees():
    """Audit 4 (the owner's choice): the chart's Notes line on next-day workings worked out from the berths said
    '0 agree with Attune's notes and 1 differ.'; it now words its counts as the run summary does."""
    head = ("The chart shows Attune's next-day workings. They were also worked out from the berths (each road's "
            "platform or siding, the order units came in and which end each road is left by)")
    assert engine.berths_note(5, 1) == head + ": 5 agree with Attune's notes, 1 differs from Attune's notes."
    assert engine.berths_note(0, 1) == head + ": 1 differs from Attune's notes."
    assert engine.berths_note(1, 0) == head + ": 1 agrees with Attune's notes."
    assert engine.berths_note(1200, 2) == head + ": 1,200 agree with Attune's notes, 2 differ from Attune's notes."
    assert engine.berths_note(0, 0) == head + "."


def test_a_branch_that_curves_back_takes_its_ends_from_the_mileage():
    """Tattenham Corner's neighbour is further from London as the crow flies, but nearer by the line's mileage: the
    mileage wins where the place is on one route only; where routes meet, the crow's way is kept."""
    at = {"END": (520000.0, 158000.0), "NEXT": (521500.0, 156500.0), "JN": (500000.0, 150000.0),
          "W": (498000.0, 150000.0)}
    branch = ("TAT", [(523000.0, 155000.0, 22.0), (521500.0, 156500.0, 22.5), (520000.0, 158000.0, 23.4)])
    places = nextday.Places(at, [branch])
    assert math.dist(at["NEXT"], nextday.LONDON) > math.dist(at["END"], nextday.LONDON)
    assert places.side("END", "NEXT") == "L" and places.side("NEXT", "END") == "C"
    assert nextday.Places(at).side("END", "NEXT") == "C"               # (the crow's way, with no mileage)
    meet = nextday.Places(at, [("AAA", [(497000.0, 150000.0, 1.0), (501000.0, 150000.0, 3.5)]),
                               ("BBB", [(500000.0, 149000.0, 9.0), (500000.0, 151000.0, 10.0)])])
    assert meet.side("JN", "W") == nextday.Places(at).side("JN", "W")


def test_the_charts_le_and_ce_notes_give_a_roads_closed_end(plan, monkeypatch):
    """A berth's LE / CE note says which end is closed; it comes after the planner's setting and before the track
    model and the trains (which here say closed at the Country end). A berth whose notes say both is left out."""
    from rstools.berthing import rules
    from rstools.berthing.xmlread import platform
    lay = SimpleNamespace(sheets=[SimpleNamespace(name="Hove Yard", blocks=[
        SimpleNamespace(label="No 3", notes={1: ("LE", "")}),
        SimpleNamespace(label="No 4", notes={1: ("LE CET", "CE")}),
        SimpleNamespace(label="No 5", notes={1: ("CELL", "")})])])
    monkeypatch.setattr(rules, "berth_ids", lambda layout: {
        ("Hove Yard", "No 3"): ("HOVEY36", ("S3",)), ("Hove Yard", "No 4"): ("HOVEY36", ("S4",)),
        ("Hove Yard", "No 5"): ("HOVEY36", ("S5",))})
    assert CHART_ENDS(lay) == {("HOVEY36", "S3"): "L"}
    evs = nextday.events(*nextday.chosen([read_xml(str(plan / "plan.xml"))]), PLACES, platform)
    road = ("HOVEY36", "S3")
    assert nextday.guess_ends(evs, {}, PLACES, NO_MODEL, {})[road] == ("C", "trains")
    assert nextday.guess_ends(evs, {}, PLACES, NO_MODEL, {road: "L"})[road] == ("L", "chart")
    assert nextday.guess_ends(evs, {}, PLACES, NO_MODEL, {("HOVEY36", "*"): "L"})[road] == ("L", "chart")
    assert nextday.guess_ends(evs, {road: "C"}, PLACES, NO_MODEL, {road: "L"})[road] == ("C", "set")


def short_week_plan():
    """later_plan with its second part only the export's last week (05/12/27 to 11/12/27): BI1 arrives at 23:30
    from then, as the next timetable has it."""
    return (later_plan(arrive="23:30:00").replace("2027-09-16", "2027-12-05").replace("2027-09-15", "2027-12-04"))


def test_a_short_week_is_left_out_unless_asked_for(plan):
    from rstools import datesplit as DS
    (plan / "x.xml").write_text(short_week_plan())
    xmls = [read_xml(str(plan / "x.xml"))]
    found = engine.date_spans(xmls)
    assert [s.dates() for s in found] == ["16/05/27 to 04/12/27", "05/12/27 to 11/12/27"]
    assert DS.short_weeks(found) == [found[1]] and DS.without_short_weeks(found, show=True) == (found, [])
    r = engine.generate([str(plan / "x.xml")], out_dir=str(plan), split_dates=True)
    wb = openpyxl.load_workbook(r.chart, read_only=True)
    names = wb.sheetnames
    text = {str(v) for n in names for row in wb[n].iter_rows(values_only=True) for v in row if v is not None}
    wb.close()
    assert not any(n.endswith("05.12-11.12") for n in names)
    assert any("crossover week (05/12/27 to 11/12/27) was left out" in w for w in r.warnings)
    assert "4 377 22+30" in text and "4 377 23+30" not in text        # the next timetable's arrival not shown
    whole = engine.generate([str(plan / "x.xml")], out_dir=str(plan), name="whole")
    wb = openpyxl.load_workbook(whole.chart, read_only=True)
    text = {str(v) for n in wb.sheetnames for row in wb[n].iter_rows(values_only=True) for v in row if v is not None}
    wb.close()
    assert "4 377 23+30" not in text and not any("has date splits" in w for w in whole.warnings)
    shown = engine.generate([str(plan / "x.xml")], out_dir=str(plan), name="shown", split_dates=True,
                            short_weeks=True)
    wb = openpyxl.load_workbook(shown.chart, read_only=True)
    assert any(n.endswith("05.12-11.12") for n in wb.sheetnames)
    wb.close()
    lst = engine.next_day_list([str(plan / "x.xml")], str(plan), next_day="berths")
    assert any("crossover week" in w for w in lst.warnings)


def _year(n, change=None):
    """n diagrams (keys 0..n-1) running every day of 2027; `change`: (key, from, to) a version of that diagram
    for those dates, the usual one around it."""
    import datetime as dt
    out = []
    for k in range(n):
        if change and k == change[0]:
            a, b = change[1], change[2]
            out += [DS.Dated(dt.date(2027, 1, 1), a - dt.timedelta(days=1), frozenset(range(7)), (k, "usual")),
                    DS.Dated(a, b, frozenset(range(7)), (k, "changed")),
                    DS.Dated(b + dt.timedelta(days=1), dt.date(2027, 12, 31), frozenset(range(7)), (k, "usual"))]
        else:
            out.append(DS.Dated(dt.date(2027, 1, 1), dt.date(2027, 12, 31), frozenset(range(7)), (k, "usual")))
    return out


def test_a_small_split_is_taken_into_the_part_beside_it_unless_shown():
    """One diagram of 30 changes for ten days: a small split, taken into the part before it, which shows its own
    diagrams over those dates. For thirty days, or one diagram of five, it is a part of its own."""
    import datetime as dt
    a, b = dt.date(2027, 6, 1), dt.date(2027, 6, 10)
    items = _year(30, (3, a, b))
    found = DS.spans(items, dt.date(2027, 1, 1), dt.date(2027, 12, 31))
    assert len(found) == 3
    shown, short, small = DS.settle(found, items)
    assert short == [] and [s.dates() for s in small] == ["01/06/27 to 10/06/27"]
    assert [s.dates() for s in shown] == ["01/01/27 to 31/12/27"]               # one part again
    assert not DS.runs_in(items[4], shown[0]) and DS.runs_in(items[5], shown[0])  # the usual versions shown
    assert DS.settle(found, items, show=True) == (found, [], [])
    longer = _year(30, (3, a, dt.date(2027, 6, 30)))
    assert DS.settle(DS.spans(longer, dt.date(2027, 1, 1), dt.date(2027, 12, 31)), longer)[2] == []
    few = _year(5, (3, a, b))
    assert DS.settle(DS.spans(few, dt.date(2027, 1, 1), dt.date(2027, 12, 31)), few)[2] == []


def test_the_main_part_counts_the_parts_nearly_the_same_as_it():
    """The usual timetable runs May and June (61 days) and September and October (61) around a summer that
    changes 10 of 30 diagrams (July and August, 62 days): the longest part alone, but the usual timetable, counted
    together, is the main part."""
    import datetime as dt
    items = []
    for k in range(30):
        if k < 10:
            items += [DS.Dated(dt.date(2027, 5, 1), dt.date(2027, 6, 30), frozenset(range(7)), (k, "usual")),
                      DS.Dated(dt.date(2027, 7, 1), dt.date(2027, 8, 31), frozenset(range(7)), (k, "summer")),
                      DS.Dated(dt.date(2027, 9, 1), dt.date(2027, 10, 31), frozenset(range(7)), (k, "usual"))]
        else:
            items.append(DS.Dated(dt.date(2027, 5, 1), dt.date(2027, 10, 31), frozenset(range(7)), (k, "usual")))
    found = DS.spans(items, dt.date(2027, 5, 1), dt.date(2027, 10, 31))
    assert DS.main(found).dates() == "01/07/27 to 31/08/27"
    assert DS.main(DS.settle(found, items)[0]).dates() == "01/05/27 to 30/06/27"


def test_parts_are_compared_on_the_weekdays_both_have():
    """A part of six days, Sunday to Friday, has no Saturday diagrams: that is no change."""
    import datetime as dt
    sat = DS.Dated(dt.date(2027, 1, 1), dt.date(2027, 12, 31), frozenset({5}), ("SO", "usual"))
    week = DS.Dated(dt.date(2027, 1, 1), dt.date(2027, 12, 31), frozenset(range(5)), ("SX", "usual"))
    six = DS.Span(dt.date(2027, 10, 3), dt.date(2027, 10, 8))
    assert DS.changed([sat, week], six, DS.Span(dt.date(2027, 9, 1), dt.date(2027, 9, 30))) == 0


def test_name_the_date_splits_and_each_file_leave_a_short_week_out_unless_shown(plan):
    """Name the date splits... and Save each date split as its own file list the parts the runs show."""
    (plan / "x.xml").write_text(short_week_plan())
    path = [str(plan / "x.xml")]
    spans, info = engine.describe_date_splits(path)
    assert [s.dates() for s in spans] == ["16/05/27 to 04/12/27"] and engine.part_dates(path) == [spans[0].dates()]
    spans, info = engine.describe_date_splits(path, short_weeks=True)
    assert [s.dates() for s in spans] == ["16/05/27 to 04/12/27", "05/12/27 to 11/12/27"]
    assert info["05/12/27 to 11/12/27"].kind == "crossover"
    assert len(engine.part_dates(path, short_weeks=True)) == 2


def test_an_stp_version_makes_no_date_split_and_still_replaces_the_ltp_one(plan):
    """An STP export attached (a week's STP versions of BI1 and BI3) makes no part of its own: the STP version wins
    on its dates as always (on_day)."""
    ltp = later_plan()
    stp = xml([train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S3")])],
              [dated(diagram(1, "377/4", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [1])],
                             "BI3 05+00", plan="S"), "2027-05-16", "2027-05-22")],
              start="2027-05-16", end="2027-05-22")
    (plan / "ltp.xml").write_text(ltp)
    (plan / "stp.xml").write_text(stp)
    paths = [str(plan / "ltp.xml"), str(plan / "stp.xml")]
    spans, _ = engine.describe_date_splits(paths)
    assert [s.dates() for s in spans] == ["16/05/27 to 15/09/27", "16/09/27 to 11/12/27"]
    xmls = [read_xml(p, i) for i, p in enumerate(paths)]
    keep = engine.timetable_keep(xmls)[0]
    assert keep is not None and any(f(d) for f in keep for x in xmls[1:] for d in x.diagrams)


def test_two_timetable_periods_that_overlap_are_flagged():
    """BI1 changes from 16/09 (one route's leaf-fall timetable); while that runs, BI2 changes from 07/10 (another
    route's)."""
    from rstools import datesplit as DS
    from rstools.berthing.xmlread import Move, UnitDiagram

    def d(key, hc, start, end):
        return UnitDiagram(key, "377/4", set(range(7)), "L", 0, [Move(hc, hc, "BRGHTN", "HOVEY36", 0, 60, [])], [],
                           start=start, end=end)
    plan_ = SimpleNamespace(diagrams=[d("BI1", "1A01", "2027-05-16", "2027-09-15"),
                                      d("BI1", "1A51", "2027-09-16", "2027-12-11"),
                                      d("BI2", "2B01", "2027-05-16", "2027-10-06"),
                                      d("BI2", "2B51", "2027-10-07", "2027-12-11")])
    spans = [DS.Span(datetime.date(2027, 5, 16), datetime.date(2027, 9, 15)),
             DS.Span(datetime.date(2027, 9, 16), datetime.date(2027, 10, 6)),
             DS.Span(datetime.date(2027, 10, 7), datetime.date(2027, 12, 11))]
    said = engine.period_overlaps([plan_], spans)
    assert len(said) == 1 and "1 diagram change from 16/09/27 (1A)" in said[0]
    assert "1 more change from 07/10/27 (2B)" in said[0]
    # one change that ends again is no overlap
    plan_.diagrams[3:] = []
    plan_.diagrams[2] = d("BI2", "2B01", "2027-05-16", "2027-12-11")
    plan_.diagrams[1] = d("BI1", "1A51", "2027-09-16", "2027-10-06")
    plan_.diagrams.append(d("BI1", "1A01", "2027-10-07", "2027-12-11"))
    assert engine.period_overlaps([plan_], spans) == []


def test_only_the_charts_diagrams_make_its_date_splits():
    """An SNGX chart counts SNGX diagrams and another operator's that berth at a place on the chart; a TLGN chart
    made from the XML, its own and others that berth where its own do."""
    from rstools.berthing.xmlread import BerthXML, Move, UnitDiagram

    def d(key, fleet, origin, dest):
        return UnitDiagram(key, fleet, {0}, "L", 0, [Move("5A01", "1", origin, dest, 0, 60, [])], [])
    x = BerthXML("", "", "", {}, {}, [d("BI1", "377/4", "LOVRSWS", "HOVEY36"), d("HE1", "700/0", "BEDFDM", "HOVEY36"),
                                      d("HE2", "700/0", "BEDFDM", "BEDFDM"), d("TB1", "700/0", "BRGHTN", "BRGHTN")])
    lay = SimpleNamespace(sheets=[])
    keys = lambda xs: sorted(dd.key for dd in xs[0].diagrams)
    assert keys(engine.on_chart([x], "TLGN", lay, None)) == ["BI1", "HE1", "HE2", "TB1"]   # BI1 berths where HE1 does
    assert keys(engine.on_chart([x], "SNGX", lay, None)) == ["BI1", "HE1"]
    assert len(x.diagrams) == 4                                       # (the XML read is shared: never changed)


def test_each_date_split_can_be_saved_as_its_own_file(plan):
    """The CWN split, the chart and the next-day list each save a file for each part, named with the part."""
    from cwn_compare.datesplit import split_cwn
    (plan / "split.xml").write_text(split_plan())
    write_cwn(str(plan / "cwn.xlsx"))
    r = split_cwn(str(plan / "cwn.xlsx"), [str(plan / "split.xml")], str(plan), colour="92D050",
                  names={"16/09/27 to 11/12/27": "Autumn"}, separate=True)
    assert [os.path.basename(p) for p in r["paths"]] == ["cwn – date splits – 16.05-15.09.xlsx",
                                                         "cwn – date splits – Autumn.xlsx"]
    first, autumn = (openpyxl.load_workbook(p) for p in r["paths"])
    assert first.sheetnames == autumn.sheetnames == ["Cover", "HOVEY36"]
    assert first["HOVEY36"]["I3"].value == "3" and autumn["HOVEY36"]["I3"].value == "5"
    assert autumn["HOVEY36"]["A1"].value == "Hove Yard (HOVEY36) – Autumn (16/09/27 to 11/12/27)"
    xml = [str(plan / "split.xml")]
    for run in (lambda part: engine.generate(xml, out_dir=str(plan), part=part),
                lambda part: engine.next_day_list(xml, str(plan), part=part)):
        res = engine.each_part(xml, run)
        assert res.summary.startswith("2 files saved, one for each date split")
        assert "16.05-15.09" in os.path.basename(res.chart)
    chart = engine.generate(xml, out_dir=str(plan), name="mine", part="16/09/27 to 11/12/27")
    assert os.path.basename(chart.chart) == "mine – 16.09-11.12.xlsx"
    assert any("one part of the timetable's date splits: 16/09/27 to 11/12/27" in w for w in chart.warnings)
    with pytest.raises(engine.BerthingError, match="no date split"):
        engine.generate(xml, out_dir=str(plan), part="01/01/27 to 02/01/27")
    one = [str(plan / "plan.xml")]                                     # (no date splits: one file)
    res = engine.each_part(one, lambda part: engine.next_day_list(one, str(plan), part=part))
    assert any("no date splits" in w for w in res.warnings)


def test_the_date_splits_check_lists_each_part_and_what_to_check(plan):
    """The report: each part, its kind and what it changes, every diagram that changes, and the flags: a temporary
    change that goes back as it was (BI2 changed only from 16/09 to 30/09) and parts changing very few diagrams."""
    from rstools.berthing import splitcheck
    (plan / "x.xml").write_text(later_plan(arrive="23:30:00"))
    plain = splitcheck.check([str(plan / "x.xml")], str(plan), name="plain")
    assert openpyxl.load_workbook(plain.chart).sheetnames == ["Summary", "Parts", "Patterns", "Diagrams"]
    r = splitcheck.check([str(plan / "x.xml")], str(plan), names={"16/09/27 to 11/12/27": "Autumn"},
                         tabs=["trains", "crew"])
    wb = openpyxl.load_workbook(r.chart)
    assert wb.sheetnames == ["Summary", "Parts", "Train changes", "Patterns", "Diagrams", "Crew – shared parts",
                             "Crew – what splits", "Unit starts and finishes", "Crew turns", "Crew rules",
                             "Route knowledge", "Crew turn splits"]
    about = {row[0]: row[1] for row in wb["Summary"].iter_rows(values_only=True)}
    assert about["Crew prints"].startswith("No crew prints read")
    assert about["Crew turn splits"].startswith("No crew prints read")
    trains = [row for row in wb["Train changes"].iter_rows(min_row=4, values_only=True) if row[1]][1:]
    assert trains and {row[0] for row in trains} == {"Autumn"} and {"Added", "Removed"} <= {row[6] for row in trains}
    ws = wb["Parts"]
    assert (ws["G3"].value, ws["M3"].value) == ("Against the main part", "Against the part before")
    assert [c.value for c in ws[4]][:7] == ["Part", "From", "To", "Days", "Kind", "A run", "Diagrams"]
    parts = [row for row in ws.iter_rows(min_row=5, values_only=True) if row[1]]
    assert [(p[0], p[4], p[5]) for p in parts] == [(None, "Main part", "Shows it"), ("Autumn", "Part", "Shows it")]
    assert parts[1][6] and "train" in parts[1][10] and "Hove" in parts[1][11]        # diagrams, what, area
    assert parts[1][9] is None and parts[1][14] == "Every day" and "taken out" in parts[1][16]  # (no cause)
    assert parts[0][6] is None and parts[0][12] is None                              # (the main part: nothing)
    pats = [row for row in wb["Patterns"].iter_rows(min_row=4, values_only=True) if row[0]]
    assert {(row[3], row[4]) for row in pats} >= {("A", "A"), ("A", "B")}
    diagrams = {row[0]: row[3:] for row in wb["Diagrams"].iter_rows(min_row=4, values_only=True) if row[0]}
    assert diagrams["BI1"] == ("Main part", "Changed") and diagrams["BI7"] == ("Main part", "Not running")
    wb.close()
    assert r.summary.startswith("2 date splits: 16/05/27 to 15/09/27, Autumn")
    assert any("only 2 diagrams differ" in w for w in r.warnings)

    def d(key, hc, start, end):
        from rstools.berthing.xmlread import Move, UnitDiagram
        return UnitDiagram(key, "377/4", set(range(7)), "L", 0, [Move(hc, hc, "BRGHTN", "HOVEY36", 0, 60, [])], [],
                           start=start, end=end)
    x = SimpleNamespace(start="2027-05-16", end="2027-12-11", diagrams=[d("BI1", "1A01", "2027-05-16", "2027-12-11"),
                                  d("BI2", "2B01", "2027-05-16", "2027-09-15"),
                                  d("BI2", "2B51", "2027-09-16", "2027-09-30"),
                                  d("BI2", "2B01", "2027-10-01", "2027-12-11")])
    spans = engine.date_spans([x])
    assert [s.dates() for s in spans] == ["16/05/27 to 15/09/27", "16/09/27 to 30/09/27", "01/10/27 to 11/12/27"]
    said = engine.temporary_changes([x], spans)
    assert len(said) == 1 and "from 16/09/27 to 30/09/27, 1 diagram changes and then goes back as it was" in said[0]


def test_a_cwn_row_is_matched_to_the_diagram_on_its_days():
    """Two diagrams share number 102: a Saturday one and a weekday one. A Saturday CWN's row is matched to the
    Saturday one, unless no diagram of that number runs on its days."""
    from cwn_compare.datesplit import _on_days
    sat = (SimpleNamespace(days=[5]), None)
    week = (SimpleNamespace(days=[0, 1, 2, 3, 4]), None)
    assert _on_days([week, sat], frozenset({5})) == [sat]
    assert _on_days([week], frozenset({5})) == [week]
    assert _on_days([week, sat], frozenset()) == [week, sat]


def test_a_staggered_change_is_folded_into_its_part_unless_shown(plan, monkeypatch):
    """A leaf-fall change from Monday 4 October for weekdays and Saturday 9 October for Saturdays: the report shows
    two parts, the second from 04/10/27, as a chart does; with show_staggers, the stagger is a part of its own."""
    import datetime as dt
    from rstools.berthing import splitcheck
    from rstools.berthing.xmlread import Move, UnitDiagram

    def d(key, days, dep, start, end):
        return UnitDiagram(key, "377/4", set(days), "L", 0, [Move(f"1A{key[2:]}", "k", "BRGHTN", "VICTRIC", dep,
                                                                    dep + 3600, [])], [], start=start, end=end)
    diagrams = []
    for k in range(12):
        days, start = ({5}, dt.date(2027, 10, 9)) if k < 4 else (set(range(5)), dt.date(2027, 10, 4))
        diagrams += [d(f"BI{k}", days, 36000, "2027-05-16", str(start - dt.timedelta(days=1))),
                     d(f"BI{k}", days, 36300, str(start), "2027-12-11")]
    x = SimpleNamespace(path="x.xml", start="2027-05-16", end="2027-12-11", diagrams=diagrams, trains={},
                        locations={})
    monkeypatch.setattr(splitcheck, "read_xml", lambda p, n=0: x)
    (plan / "x.xml").write_text("<x/>")
    got = splitcheck.survey([str(plan / "x.xml")])
    assert [s.dates() for s in got.spans] == ["16/05/27 to 03/10/27", "04/10/27 to 11/12/27"]
    shown = splitcheck.survey([str(plan / "x.xml")], show_staggers=True)
    assert [s.dates() for s in shown.spans] == ["16/05/27 to 03/10/27", "04/10/27 to 08/10/27", "09/10/27 to 11/12/27"]
    r = splitcheck.check([str(plan / "x.xml")], str(plan))
    rows = [row for row in openpyxl.load_workbook(r.chart)["Parts"].iter_rows(min_row=4, values_only=True)
            if row[0] and row[0] != "From"]
    assert len(rows) == 2 and rows[1][0] == dt.datetime(2027, 10, 4) and rows[1][3] == "Part"


def test_the_date_splits_report_covers_only_the_operators_chosen(plan, monkeypatch):
    from rstools.berthing import splitcheck
    from rstools.berthing.xmlread import Move, UnitDiagram
    x = SimpleNamespace(path="x.xml", start="2027-05-16", end="2027-12-11", locations={},
                        trains={"a": "A", "b": "B"},
                        diagrams=[UnitDiagram("BI1", "377/4", {0}, "L", 0, [Move("1A01", "a", "X", "Y", 0, 60, [])]),
                                  UnitDiagram("HE1", "700/0", {0}, "L", 0, [Move("1B01", "b", "X", "Y", 0, 60, [])])])
    x = __import__("dataclasses").make_dataclass("X", list(vars(x)))(**vars(x))
    kept = splitcheck.only_operators(x, ["TLGN"])
    assert [d.key for d in kept.diagrams] == ["HE1"] and kept.trains == {"b": "B"}
    assert splitcheck.only_operators(x, []) is x
    monkeypatch.setattr(splitcheck, "read_xml", lambda p, n=0: x)
    (plan / "x.xml").write_text("<x/>")
    with pytest.raises(engine.BerthingError, match="no unit diagrams of Other"):
        splitcheck.survey([str(plan / "x.xml")], operators=["Other"])
    r = splitcheck.check([str(plan / "x.xml")], str(plan), operators=["SNGX"])
    about = {row[0]: row[1] for row in openpyxl.load_workbook(r.chart)["Summary"].iter_rows(values_only=True)}
    assert about["Operators"] == "SNGX only"


def test_the_report_tabs_the_window_offers_are_those_the_report_adds():
    from cwn_compare.stock_state import SPLIT_TABS
    from rstools.berthing.splitcheck import TABS
    assert tuple(SPLIT_TABS) == TABS


# ------------------------------------------------------------------------- 4.37.31: calendar, operators, notes
def test_a_chart_and_a_split_cwn_can_add_a_calendar_of_the_date_splits(plan):
    from cwn_compare.datesplit import split_cwn
    (plan / "split.xml").write_text(split_plan())
    r = engine.generate([str(plan / "split.xml")], out_dir=str(plan), split_dates=True, calendar=True, name="cal")
    names = openpyxl.load_workbook(r.chart, read_only=True).sheetnames
    assert names[1] == "Calendar"                                           # (after the cover)
    plain = engine.generate([str(plan / "split.xml")], out_dir=str(plan), split_dates=True, name="plain")
    assert "Calendar" not in openpyxl.load_workbook(plain.chart, read_only=True).sheetnames
    write_cwn(str(plan / "cwn.xlsx"))
    got = split_cwn(str(plan / "cwn.xlsx"), [str(plan / "split.xml")], str(plan), name="cwncal", calendar=True)
    wb = openpyxl.load_workbook(got["path"])
    assert wb.sheetnames == ["Cover", "HOVEY36", "HOVEY36 16.09-11.12", "Calendar"]       # (at the end)
    cal = wb["Calendar"]
    filled = {c.fill.fgColor.rgb for row in cal.iter_rows(min_row=4) for c in row[1:8] if c.value}
    assert len(filled - {"00000000"}) == 2                                  # (two parts, a colour each)


def _list_rows(path):
    ws = openpyxl.load_workbook(path)["Next-day workings"]
    head = next(i for i in range(1, 10) if ws.cell(i, 1).value == "Night")
    return ws, head, [[c.value for c in row] for row in ws.iter_rows(min_row=head + 1)]


def test_the_next_day_list_can_cover_some_operators_only(plan):
    every = engine.next_day_list([str(plan / "plan.xml")], str(plan), next_day="berths", name="every")
    sngx = engine.next_day_list([str(plan / "plan.xml")], str(plan), next_day="berths", name="sngx",
                                operators=["SNGX"])
    assert _list_rows(every.chart)[2] == _list_rows(sngx.chart)[2]          # (BI diagrams are SNGX's)
    tlgn = engine.next_day_list([str(plan / "plan.xml")], str(plan), next_day="berths", name="tlgn",
                                operators=["TLGN"], check_rules=False)
    assert not [r for r in _list_rows(tlgn.chart)[2] if r[6]]
    summary = openpyxl.load_workbook(tlgn.chart)["Summary"]
    assert ["Operators", "TLGN only"] in [[c.value for c in row][:2] for row in summary.iter_rows()]
    with pytest.raises(engine.BerthingError, match="'GWR' is not an operator"):
        engine.next_day_list([str(plan / "plan.xml")], str(plan), operators=["GWR"])


def test_the_next_day_list_can_have_hover_notes(plan):
    r = engine.next_day_list([str(plan / "plan.xml")], str(plan), next_day="berths", name="notes",
                             cell_notes=["units", "trains"], check_rules=False)
    ws, head, rows = _list_rows(r.chart)
    at = next(i for i, row in enumerate(rows) if row[0] == "Mon" and row[6] == "BI1")
    note = ws.cell(head + 1 + at, 7).comment
    assert note is not None and note.text.split("\n")[0] == "BI1 + BI2"
    # (the berths pair BI1 with BI4, Attune's notes with BI3: both are named, then the trains, in and out)
    assert note.text.split("\n")[1] == "Next day BI3 (Tue) in Attune's notes, BI4 (Tue) from the berths"
    assert note.text.split("\n")[2].startswith("5A01 Brighton in 22:30 → 5A02")
    plain = engine.next_day_list([str(plan / "plan.xml")], str(plan), next_day="berths", name="plain",
                                 check_rules=False)
    ws2, head2, _rows = _list_rows(plain.chart)
    assert not any(c.comment for row in ws2.iter_rows(min_row=head2 + 1) for c in row)


def test_a_split_cwn_can_mark_only_the_changed_words(plan):
    from cwn_compare.datesplit import split_cwn
    (plan / "split.xml").write_text(split_plan())
    write_cwn(str(plan / "cwn.xlsx"))
    r = split_cwn(str(plan / "cwn.xlsx"), [str(plan / "split.xml")], str(plan), colour="92D050", name="words",
                  only_changed=True)
    wb = openpyxl.load_workbook(r["path"], rich_text=True)
    cell = wb[wb.sheetnames[2]]["I3"]
    assert str(cell.value) == "5" and cell.fill.fgColor.rgb in ("00000000", None)       # (no fill)
    run = cell.value[0]
    assert run.font.b and run.font.color.rgb == "FF496828"                 # (92D050 half way to black)
    plain = openpyxl.load_workbook(split_cwn(str(plan / "cwn.xlsx"), [str(plan / "split.xml")], str(plan),
                                             colour="92D050", name="filled")["path"])
    assert plain[plain.sheetnames[2]]["I3"].fill.fgColor.rgb == "FF92D050"


# ------------------------------------------------- the chart shows Attune's plan as it is (the owner, 16 Dec 2026)
def test_the_chart_keeps_attunes_pairing_with_the_berths_choice(plan):
    """With Next-day workings from The berths the chart still pairs units as Attune's notes do; where the berths
    would pair them otherwise, the Notes say so."""
    _x, attune = engine._stays([str(plan / "plan.xml")], lambda m: None, "attune")
    _x, berths = engine._stays([str(plan / "plan.xml")], lambda m: None, "berths")
    pairs = {s.unit: s.depart.unit for s in berths.stays if s.depart is not None}
    assert pairs == {s.unit: s.depart.unit for s in attune.stays if s.depart is not None}
    assert pairs["BI1"] == "BI3" and pairs["BI2"] == "BI4"
    assert any("worked out from the berths to BI4 (Tue); Attune's notes give BI3 (Tue), as the chart shows." in n
               for n in berths.notes)
    assert berths.warnings[-1].startswith("The chart shows Attune's next-day workings.")


def moved_plan():
    """BI1 comes into Hove Yard road S3 at night; Attune's notes send it to BI3, which leaves from road S4. BI5
    leaves road S5 in the morning with no unit linked into it, and BI7 leaves S6 after standing there all Monday
    (BI6, a diagram with no moves)."""
    trains = [train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S3")]),
              train("5A02", "2", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "S4", "")]),
              train("5A05", "5", [("HOVEY36", "06:00:00", "BRGHTN", "06:30:00", "S5", "")]),
              train("5A07", "7", [("HOVEY36", "07:00:00", "BRGHTN", "07:30:00", "S6", "")])]
    diagrams = [diagram(1, "377/4", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [1])], "BI3 05+00"),
                diagram(3, "377/4", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "5A02", "2", [3])], "Stabld"),
                diagram(5, "377/4", [("HOVEY36", "06:00:00", "BRGHTN", "06:30:00", "5A05", "5", [5])], "Stabld"),
                diagram(6, "377/4", [], "BI7 07+00", days="NNYNNNNNN"),
                diagram(7, "377/4", [("HOVEY36", "07:00:00", "BRGHTN", "07:30:00", "5A07", "7", [7])], "Stabld",
                        days="NNNYNNNNN")]
    return xml(trains, diagrams)


def test_each_end_shows_where_attune_plans_it(plan):
    """A unit that leaves from another road than it berthed on is shown arriving on its own road and leaving from
    the other, both flagged; a departure no unit is linked into is shown on its own, after any days it stands."""
    from rstools.berthing import chart
    (plan / "moved.xml").write_text(moved_plan())
    _x, b = engine._stays([str(plan / "moved.xml")], lambda m: None, "attune")
    stay = next(s for s in b.stays if s.unit == "BI1" and s.first_night == 0)
    assert stay.depart is not None and (stay.depart.loc, stay.depart.plat) == ("HOVEY36", "S4")
    came, went = chart.split_ends(stay)
    assert (came.only, came.plat, came.depart) == ("in", "S3", None)
    assert (went.only, went.plat, went.first_night, went.nights) == ("out", "S4", 0, 1)
    assert came.flag == went.flag == "Berthed on road S3, but 5A02 leaves from road S4."
    alone = {(s.unit, s.depart.day): s for s in b.alone}
    bi5 = alone[("BI5", 2)]
    assert (bi5.only, bi5.plat, bi5.first_night, bi5.stood, bi5.depart.train) == ("out", "S5", 1, 0, "5A05")
    assert bi5.flag.startswith("Leaves on 5A05, but no unit is linked into it")
    bi7 = alone[("BI7", 1)]
    assert (bi7.first_night, bi7.nights, bi7.stood) == (0, 1, 1)         # (stands Monday, leaves Tuesday)
    assert ("BI3", 1) not in alone                                        # (BI1 forms it)
    r = engine.generate([str(plan / "moved.xml")], out_dir=str(plan))
    assert any("leave from another road than the one they berthed on" in w for w in r.warnings), r.warnings
    assert any("have no unit linked into them in Attune's notes" in w for w in r.warnings), r.warnings
    wb = openpyxl.load_workbook(r.chart, read_only=True)
    texts = [str(v) for ws in wb for row in ws.iter_rows(values_only=True) for v in row if v]
    wb.close()
    assert "Departures no unit is linked into:" in texts
    assert any(t.startswith("Hove Yard Sidings 3-6, road S5, Tuesday: BI5 (377/4) leaves at 06:00 on 5A05")
               for t in texts), [t for t in texts if "BI5" in t]
    assert any(t.endswith("Berth") for t in texts)                       # (BI7 stands Monday on S6)


# ------------------------------------------------------------------------------------------- 5.0.20: real-file review
def _calls(*locs):
    return SimpleNamespace(calls=[SimpleNamespace(loc=loc) for loc in locs])


def test_a_signal_timing_point_is_placed_at_its_signal_near_where_its_trains_run(monkeypatch):
    """'Barnham Signal BH115' is placed at the BH115 nearest the places its trains run to and from, not one of
    the same plate far away; a plate given by its number alone ('Signal 658') takes the one signal of that
    number near enough, and none when two are."""
    monkeypatch.setattr(nextday, "_SIGNALS", {"BH115": [(530000.0, 170700.0), (400000.0, 100000.0)]})
    monkeypatch.setattr(nextday, "_NUMBERS", {"115": [(530000.0, 170700.0), (400000.0, 100000.0)],
                                              "658": [(530000.0, 150500.0)], "77": [(530100.0, 170100.0),
                                                                                  (529900.0, 169900.0)]})
    places = nextday.Places({"BRGHTN": (530000.0, 170000.0), "HOVEY36": (530000.0, 150000.0)})
    names = {"BRGH115": "Brighton Signal BH115", "HOVE658": "Hove Signal 658", "BRGH77": "Brighton Signal 77",
             "FAR9": "Nowhere Signal ZZ9"}
    trains = [_calls("HOVEY36", "HOVE658", "HOVEY36"), _calls("BRGHTN", "BRGH77"), _calls("BRGHTN", "BRGH115")]
    assert places.add_signals(names, trains) == 2
    assert places.at["BRGH115"] == (530000.0, 170700.0)          # (the one near Brighton, where its train runs)
    assert places.at["HOVE658"] == (530000.0, 150500.0)
    assert "BRGH77" not in places.at and "FAR9" not in places.at
    # a signal's place is exact: 700 m tells which side, where two stations that near would not
    assert places.side("BRGHTN", "BRGH115") == places.side_of_point((530000.0, 170000.0), (530000.0, 170700.0),
                                                                    nextday.SIGNAL_MARGIN)
    assert places.side("BRGHTN", "BRGH115")


def test_a_train_that_turns_back_at_a_signal_comes_in_from_its_side_but_not_through_a_yard(monkeypatch):
    """Barnham: in from the west to platform 3, out to signal BH115 on the London side and back into platform 1:
    it comes in at the London end. Streatham Hill: through the Up Sidings to signal 658 and back through them into
    the shed: the yard between may lead to either end, so which end is not known."""
    places = nextday.Places({"STN": (500000.0, 100000.0), "WEST": (490000.0, 100000.0),
                             "SIG": (500700.0, 100000.0), "LONDON": (530000.0, 180000.0),
                             "SHED": (500000.0, 100200.0)})
    places.signals.add("SIG")
    monkeypatch.setattr(places, "side_of_point",
                        lambda here, there, margin: "L" if there[0] > here[0] else "C")
    assert nextday._side_of(_calls("WEST", "STN", "SIG", "STN"), "STN", places, True) == "L"
    assert nextday._side_of(_calls("WEST", "STN", "SIG", "STN"), "STN", places, False) == "L"   # (from P3)
    assert nextday._side_of(_calls("WEST", "YARD", "SIG", "YARD", "SHED"), "SHED", places, True) == ""
    assert nextday._side_of(_calls("SHED", "YARD", "SIG", "LONDON"), "SHED", places, False) == "L"


def test_from_the_berths_a_swap_of_units_doing_the_same_work_agrees_with_attune(plan):
    """BI3 and BI4 work 5A02 together all day: the berths put BI1 on BI4 where Attune's notes say BI3, which is no
    difference (East Grinstead's 1L03, 5.0.20). With BI4's CET they no longer do the same work, and it is one."""
    trains, diagrams = dead_end()
    diagrams[3] = diagrams[3].replace('id="CET"', 'id=" "')
    (plan / "same.xml").write_text(xml(trains, diagrams))
    links = by_key(worked(plan / "same.xml", "berths"))
    assert links["BI1"].next_key == "BI4" and links["BI1"].attune == (1, "BI3")
    assert links["BI1"].agrees is True and links["BI1"].alike
    links = by_key(worked(plan / "plan.xml", "berths"))
    assert links["BI1"].agrees is False and not links["BI1"].alike


def test_from_the_berths_a_unit_attune_keeps_for_later_is_not_taken_where_no_road_is_given():
    """A place with no roads says nothing of order: a departure takes the unit Attune's notes name, else one they
    send nowhere else, and none when every unit there is kept for another working (St Leonards' depot, where each
    unit stands two nights)."""
    yard = nextday._Yard("STLNDEM", {})
    kept = nextday.OnRoad(0, "SU852", "171/8", 100, "5D67", "")
    yard.roads[""] = [kept]
    e = nextday.Event(90000, False, "STLNDEM", "", "", "5D14", [("SU861", "171/8")], 1)
    attune = {(0, "SU852"): (2, "SU861")}
    taken, _end = nextday._berths_take(yard, e, "L", {}, attune)
    assert taken == [(None, "none")]
    free = nextday.OnRoad(0, "SU853", "171/8", 50, "5D69", "")
    yard.roads[""].append(free)
    taken, _end = nextday._berths_take(yard, e, "L", {}, attune)
    assert taken == [(free, "")]
    taken, _end = nextday._berths_take(yard, e, "L", {(1, "SU861"): (0, "SU852")}, attune)
    assert taken == [(kept, "")]                                    # (the one Attune's notes name)


def test_a_date_split_lists_only_its_own_notes(plan):
    """A part's note the main part already has is listed once, without the part's dates (5.0.20: the real
    chart listed every one twice); its own notes keep their dates."""
    from rstools.berthing import activities
    (plan / "split.xml").write_text(split_plan())
    r = engine.generate([str(plan / "split.xml")], out_dir=str(plan), split_dates=True,
                        activity_colours=dict(activities.COLOURS))
    lines = [str(row[0]) for row in openpyxl.load_workbook(r.chart)["Notes"].iter_rows(values_only=True) if row[0]]
    part = "16/09/27 to 11/12/27: "
    assert any(n.startswith(part) and "5A04" in n for n in lines)
    assert not [n for n in lines if n.startswith(part) and n[len(part):] in lines]
    assert any(n.startswith("Brighton, MTWThFSSuO: BI3 (5A02): Stabled") for n in lines)


def test_a_turn_back_far_off_does_not_hide_which_end_a_train_comes_in_at():
    """Redhill: out through Earlswood to Gatwick, back through Earlswood and into Redhill. Earlswood is passed
    twice, but the train turned 10 km away, so it comes in from Earlswood's side as before."""
    places = nextday.Places({"REDHILL": (528000.0, 150000.0), "EARLSWD": (528000.0, 149000.0),
                             "GTWK": (528000.0, 140000.0), "LONDON": (530000.0, 180000.0)})
    assert nextday._side_of(_calls("REDHILL", "EARLSWD", "GTWK", "EARLSWD", "REDHILL"), "REDHILL", places,
                            True) == "C"
    assert nextday._side_of(_calls("REDHILL", "EARLSWD", "YARD", "EARLSWD", "REDHILL"), "REDHILL", places,
                            True) == ""


def test_ber4_notes_edited_for_a_timetable_reach_every_tab_of_a_date_split(plan):
    """On a new chart and after a round of changes, read back from the saved chart."""
    from rstools.berthing import notes
    from rstools.berthing.layout import read_chart
    (plan / "later.xml").write_text(later_plan(arrive="22:45:00"))
    path = str(plan / "later.xml")
    notes.save({"MAY27": {"Hove Yard|Siding 6": notes.entry("", ["MY EDITED NOTE"])}})

    def shown(chart):
        wb = openpyxl.load_workbook(chart)
        return {n: any(c.value == "MY EDITED NOTE" for (c,) in wb[n].iter_rows(max_col=1)) for n in wb.sheetnames
                if n.startswith("Hove Yard")}
    r = engine.generate([path], out_dir=str(plan), split_dates=True)
    assert shown(r.chart) == {"Hove Yard": True, "Hove Yard 16.09-11.12": True}
    back = {s.name: s.base for s in read_chart(r.chart).sheets if s.base}
    assert back == {"Hove Yard 16.09-11.12": "Hove Yard", "Brighton 16.09-11.12": "Brighton"}
    notes.save({})
    plain = engine.generate([path], out_dir=str(plan), name="plain", split_dates=True).chart
    assert not any(shown(plain).values())
    notes.save({"MAY27": {"Hove Yard|Siding 6": notes.entry("", ["MY EDITED NOTE"])}})
    r = engine.add_round(plain, [path], [path], "92D050", str(plan), "round")
    assert shown(r.chart) == {"Hove Yard": True, "Hove Yard 16.09-11.12": True}


def test_ber4_a_split_tab_with_a_cut_name_finds_its_base():
    from rstools.berthing import layout
    from rstools.datesplit import Span, tab_name
    span = Span(datetime.date(2027, 9, 16), datetime.date(2027, 12, 11))
    names = ["Selhurst Field Siding", "Selhurst Field Siding North Yard", "Hove", "Hove Yard"]
    sheets = []
    for n in names:
        sheets += [layout.GridSheet(n, preface=[("Runs A, week of Fri 1", "")]),
                   layout.GridSheet(tab_name(n, span, [s.name for s in sheets]),
                                    preface=[("Runs B, week of Fri 2", "")])]
    layout._find_bases(layout.Layout("", sheets=sheets))
    assert [s.base for s in sheets[1::2]] == names and not any(s.base for s in sheets[::2])
    assert sheets[3].name == "Selhurst Field 16.09-11.12 (2)"
    moved = sheets[::2] + sheets[5::2]                      # (tabs moved to the end in Excel)
    for s in moved:
        s.base = ""
    layout._find_bases(layout.Layout("", sheets=moved))
    assert [s.base for s in moved[4:]] == names[2:]


# ------------------------------------------------------------- 5.0.33: a round on a chart split by date
def cells_of(path):
    """{(sheet, cell): (value, fill, hover note)} of a chart, but for its Cover and Notes."""
    out = {}
    for ws in openpyxl.load_workbook(path):
        if ws.title in ("Cover", "Notes"):
            continue
        for row in ws.iter_rows():
            for c in row:
                fill = c.fill.fgColor.rgb if c.fill.fill_type else ""
                if c.value is not None or fill or c.comment:
                    out[(ws.title, c.coordinate)] = (c.value, fill, c.comment.text if c.comment else "")
    return out


def moved_cells(a, b):
    x, y = cells_of(a), cells_of(b)
    return {k[0] for k in set(x) | set(y) if x.get(k) != y.get(k)}


@pytest.mark.parametrize("kw", [{}, {"split_names": {"16/09/27 to 11/12/27": "Autumn"}}, {"show_notes": False},
                                {"rows": "shown"}, {"rows": "capacity"}, {"split_colours": {}, "calendar": True}])
def test_phase4_a_round_with_no_change_moves_nothing_on_a_chart_split_by_date(plan, kw):
    old = plan / "split.xml"
    old.write_text(split_plan())
    chart = engine.generate([str(old)], out_dir=str(plan), split_dates=True, **kw).chart
    assert any(n.startswith("Hove Yard ") for n in openpyxl.load_workbook(chart).sheetnames)
    path = chart
    for n in range(2):                                          # (and a round on a round)
        path = engine.add_round(path, [str(old)], [str(old)], "FF92D050", str(plan), f"round{n}",
                                show_notes=kw.get("show_notes", True)).chart
        assert moved_cells(chart, path) == set()
        assert openpyxl.load_workbook(path).sheetnames == openpyxl.load_workbook(chart).sheetnames


def test_phase4_a_change_in_one_date_split_marks_only_its_tab(plan):
    (plan / "split.xml").write_text(split_plan())
    (plan / "new.xml").write_text(split_plan().replace("23:00:00", "23:10:00"))         # (the autumn's arrival)
    chart = engine.generate([str(plan / "split.xml")], out_dir=str(plan), split_dates=True).chart
    r = engine.add_round(chart, [str(plan / "split.xml")], [str(plan / "new.xml")], "FF92D050", str(plan), "round")
    assert moved_cells(chart, r.chart) == {"Hove Yard 16.09-11.12"}
    ws = openpyxl.load_workbook(r.chart)["Hove Yard 16.09-11.12"]
    marked = {c.value for row in ws.iter_rows() for c in row
              if c.value and c.fill.fill_type and c.fill.fgColor.rgb == "FF92D050"}
    assert marked == {"4 377 23+10"}


def test_phase4_a_split_chart_that_does_not_say_its_dates_is_refused(plan):
    """A chart made without location notes before 5.0.33 has no 'Runs ...' line on its split tabs."""
    from rstools.berthing.xmlread import BerthingError
    old = str(plan / "split.xml")
    (plan / "split.xml").write_text(split_plan())
    chart = engine.generate([old], out_dir=str(plan), split_dates=True).chart
    wb = openpyxl.load_workbook(chart)
    for ws in wb:
        for row in ws.iter_rows(max_row=4, max_col=1):
            if str(row[0].value).startswith("Runs "):
                row[0].value = None
    wb.save(chart)
    with pytest.raises(BerthingError, match="Hove Yard 16.09-11.12.* not say which dates"):
        engine.add_round(chart, [old], [old], "FF92D050", str(plan), "round")


def test_phase4_a_split_chart_is_not_filled_from_an_xml_of_other_dates(plan):
    from rstools.berthing.xmlread import BerthingError
    old, other = str(plan / "split.xml"), plan / "other.xml"
    (plan / "split.xml").write_text(split_plan())
    other.write_text(split_plan().replace("2027-", "2029-"))
    chart = engine.generate([old], out_dir=str(plan), split_dates=True).chart
    with pytest.raises(BerthingError, match="updated XML has no diagrams for"):
        engine.add_round(chart, [old], [str(other)], "FF92D050", str(plan), "round")


def test_phase4_the_runs_line_of_each_version_is_read():
    from rstools.berthing.layout import parse_runs
    got = parse_runs("Runs 16/05/27 to 15/09/27, week of Fri 21/05/27 to Sat 29/05/27")
    assert got.own.dates() == "16/05/27 to 15/09/27" and got.week.start.isoformat() == "2027-05-21"
    named = parse_runs("Runs Autumn (16/09/27 to 11/12/27)")            # (4.35.53: no week)
    assert named.own.name == "Autumn" and named.own.dates() == "16/09/27 to 11/12/27" and named.week is None
    assert parse_runs("Runs late on Fridays") is None


def test_phase4_a_split_chart_used_as_a_layout_gives_one_tab_for_each_location(plan):
    old = str(plan / "split.xml")
    (plan / "split.xml").write_text(split_plan())
    chart = engine.generate([old], out_dir=str(plan), split_dates=True).chart
    again = engine.generate([old], chart, str(plan), "again").chart
    wb = openpyxl.load_workbook(again)
    assert not any(n.startswith("Hove Yard ") for n in wb.sheetnames) and "Hove Yard" in wb.sheetnames
    assert not any(str(c.value).startswith("Runs ") for ws in wb for row in ws.iter_rows(max_col=1) for c in row)


def test_phase4_a_part_the_changes_make_differ_is_given_a_tab_of_its_own(plan):
    """Only the autumn's arrival at Eastbourne changes, where the chart had one tab for both parts: marked on a new
    tab for the autumn, not on the summer's."""
    def text(autumn):
        trains = [train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S3")]),
                  train("5A04", "4", [("BRGHTN", "22:30:00", "HOVEY36", "23:00:00", "", "S3")]),
                  train("2B06", "6", [("BRGHTN", "21:00:00", "EBOURNE", "22:00:00", "", "2")]),
                  train("2B07", "7", [("BRGHTN", "21:00:00", "EBOURNE", autumn, "", "2")])]
        diagrams = [dated(diagram(1, "377/4", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [1])],
                                  "Stabld"), "2027-05-16", "2027-09-15"),
                    dated(diagram(1, "377/4", [("BRGHTN", "22:30:00", "HOVEY36", "23:00:00", "5A04", "4", [1])],
                                  "Stabld"), "2027-09-16", "2027-12-11"),
                    dated(diagram(6, "377/4", [("BRGHTN", "21:00:00", "EBOURNE", "22:00:00", "2B06", "6", [6])],
                                  "Stabld"), "2027-05-16", "2027-09-15"),
                    dated(diagram(6, "377/4", [("BRGHTN", "21:00:00", "EBOURNE", autumn, "2B07", "7", [6])],
                                  "Stabld"), "2027-09-16", "2027-12-11")]
        return xml(trains, diagrams, start="2027-05-16", end="2027-12-11")
    (plan / "old.xml").write_text(text("22:00:00"))
    (plan / "new.xml").write_text(text("22:20:00"))
    chart = engine.generate([str(plan / "old.xml")], out_dir=str(plan), split_dates=True).chart
    names = openpyxl.load_workbook(chart).sheetnames
    assert "Hove Yard 16.09-11.12" in names and not any(n.startswith("Eastbourne ") for n in names)
    r = engine.add_round(chart, [str(plan / "old.xml")], [str(plan / "new.xml")], "FF92D050", str(plan), "round")
    wb = openpyxl.load_workbook(r.chart)
    assert wb.sheetnames[wb.sheetnames.index("Eastbourne") + 1] == "Eastbourne 16.09-11.12"

    def marked(name):
        return {c.value for row in wb[name].iter_rows() for c in row
                if c.value and c.fill.fill_type and c.fill.fgColor.rgb == "FF92D050"}
    assert not marked("Eastbourne") and marked("Eastbourne 16.09-11.12") == {"4 377 2220"}
    assert wb["Eastbourne"]["A1"].value.startswith("Runs 16/05/27 to 15/09/27, week of")
    assert any(w.startswith("Eastbourne 16.09-11.12 is a new tab") for w in r.warnings)
    new = [str(plan / "new.xml")]
    path = engine.add_round(r.chart, new, new, "FFFFFF00", str(plan), "r2").chart
    assert moved_cells(r.chart, path) == set()


def test_phase4_a_chart_that_does_not_name_a_part_like_its_main_one_finds_it(plan):
    """Before 4.37.25 every split tab was named with its part, and a part shown as the main one is was not named."""
    from rstools.berthing import layout, rounds
    seen = [read_xml(str((plan / "split.xml").write_text(split_plan()) and plan / "split.xml"), 0)]
    main, autumn = sorted(engine.shown_parts(seen)[0], key=lambda s: s.start)
    line = engine.runs_words([main])
    tab = layout.GridSheet("Hove Yard 16.05-15.09", preface=[(line, "")], base="Hove Yard",
                           runs=layout.parse_runs(line))
    p = rounds._parts(layout.Layout("", "Cover", [], [tab]), seen)
    assert p.same and p.main.dates() == main.dates()
    assert [[s.dates() for s in shown] for shown in p.shown] == [[main.dates(), autumn.dates()]]


# ------------------------------------------------------------- 5.0.36: a split the chart does not have
def cut_plan(arrive="23:20:00", cut="2027-10-15"):
    """split_plan with its autumn cut once more after `cut`: from then BI1 comes in at `arrive` (23:00: only its
    headcode changes, which the chart does not show)."""
    minutes = int(arrive[:2]) * 60 + int(arrive[3:5]) - 30
    leave, after = f"{minutes // 60:02d}:{minutes % 60:02d}:00", datetime.date.fromisoformat(cut) + DS.DAY
    late = dated(diagram(1, "377/4", [("BRGHTN", leave, "HOVEY36", arrive, "5A06", "6", [1])], "BI5 05+00"),
                 after.isoformat(), "2027-12-11")
    trains = [train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S3")]),
              train("5A04", "4", [("BRGHTN", "22:30:00", "HOVEY36", "23:00:00", "", "S3")]),
              train("5A06", "6", [("BRGHTN", leave, "HOVEY36", arrive, "", "S3")]),
              train("5A02", "2", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "S3", "")])]
    diagrams = [dated(diagram(1, "377/4", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [1])],
                              "BI3 05+00"), "2027-05-16", "2027-09-15"),
                dated(diagram(1, "377/4", [("BRGHTN", "22:30:00", "HOVEY36", "23:00:00", "5A04", "4", [1])],
                              "BI5 05+00"), "2027-09-16", cut), late,
                dated(diagram(3, "377/4", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "5A02", "2", [3])],
                              "Stabld"), "2027-05-16", "2027-09-15"),
                dated(diagram(5, "377/4", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "5A02", "2", [5])],
                              "Stabld"), "2027-09-16", "2027-12-11")]
    return xml(trains, diagrams, start="2027-05-16", end="2027-12-11")


def runs_of(path):
    return {ws.title: ws["A1"].value for ws in openpyxl.load_workbook(path)
            if str(ws["A1"].value).startswith("Runs ")}


def lime(path):
    """{tab: the texts marked in Light green} of a chart."""
    out = {}
    for (tab, _cell), (value, fill, _note) in cells_of(path).items():
        if fill == "FF92D050":
            out.setdefault(tab, set()).add(value)
    return out


@pytest.mark.parametrize("kw", [{}, {"calendar": True}, {"split_colours": {}, "calendar": True},
                                {"rows": "shown"}, {"split_names": {"16/09/27 to 11/12/27": "Autumn"}}])
def test_a_new_split_that_changes_the_berthing_is_given_its_own_tab(plan, kw):
    old, new = plan / "split.xml", plan / "cut.xml"
    old.write_text(split_plan())
    new.write_text(cut_plan())
    chart = engine.generate([str(old)], out_dir=str(plan), split_dates=True, **kw).chart
    r = engine.add_round(chart, [str(old)], [str(new)], "FF92D050", str(plan), "round")
    first = "Hove Yard Autumn" if "split_names" in kw else "Hove Yard 16.09-15.10"
    runs = runs_of(r.chart)
    assert [n for n in runs if n.startswith("Hove")] == ["Hove Yard", first, "Hove Yard 16.10-11.12"]
    assert "16/09/27 to 15/10/27" in runs[first] and "week of Fri 17/09/27 to Sat 25/09/27" in runs[first]
    assert runs["Hove Yard 16.10-11.12"] == "Runs 16/10/27 to 11/12/27, week of Fri 22/10/27 to Sat 30/10/27"
    assert not any("16/09/27 to 11/12/27" in line for line in runs.values())
    assert lime(r.chart) == {"Hove Yard 16.10-11.12": {"4 377 23+20"}, "Brighton 16.10-11.12": {"4 377 22+50"}}
    assert any(w.startswith("Hove Yard 16.10-11.12 is a new tab: with these changes 16/10/27 to 11/12/27 is no longer "
                            f"the same as on the {first} tab") for w in r.warnings)
    assert not any("date splits are not the chart's" in w for w in r.warnings)
    wb = openpyxl.load_workbook(r.chart)
    tabs = [wb[n].sheet_properties.tabColor.rgb for n in ("Hove Yard", first, "Hove Yard 16.10-11.12")]
    assert len(set(tabs)) == 3
    if kw.get("calendar"):
        cal = wb["Calendar"]
        key = {str(row[1].value): row[0].fill.fgColor.rgb for row in cal.iter_rows(max_col=2) if row[1].value}
        assert key["16/10/27 to 11/12/27"][-6:] == tabs[2][-6:] and key["16/09/27 to 15/10/27"][-6:] == tabs[1][-6:]
    path = r.chart
    for n in range(2):                                          # (a round with nothing to change, and one on it)
        again = engine.add_round(path, [str(new)], [str(new)], "FFFFFF00", str(plan), f"again{n}")
        path = again.chart
        assert moved_cells(r.chart, path) == set() and runs_of(path) == runs
        assert openpyxl.load_workbook(path).sheetnames == wb.sheetnames
        assert not any("date splits are not the chart's" in w for w in again.warnings)


def test_a_new_split_of_the_main_part_keeps_the_base_tab(plan):
    """The summer (the main part) is cut: its first piece stays on the location's own tab, and in the Runs line of
    each tab that named it."""
    def text(arrive):
        leave = f"22:{int(arrive[3:5]) - 30:02d}:00"
        trains = [train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S3")]),
                  train("5A03", "3", [("BRGHTN", leave, "HOVEY36", arrive, "", "S3")]),
                  train("5A04", "4", [("BRGHTN", "22:30:00", "HOVEY36", "23:00:00", "", "S3")])]
        diagrams = [dated(diagram(1, "377/4", [("BRGHTN", leave_, "HOVEY36", at, head, head[-1], [1])], "Stabld"),
                          start, end)
                    for head, leave_, at, start, end in (("5A01", "22:00:00", "22:30:00", "2027-05-16", "2027-07-31"),
                                                         ("5A03", leave, arrive, "2027-08-01", "2027-09-30"),
                                                         ("5A04", "22:30:00", "23:00:00", "2027-10-01", "2027-12-11"))]
        return xml(trains, diagrams, start="2027-05-16", end="2027-12-11")
    old, new = plan / "one.xml", plan / "two.xml"
    old.write_text(text("22:30:00").replace("5A03", "5A01").replace("2027-07-31", "2027-09-30"))
    new.write_text(text("22:45:00"))
    chart = engine.generate([str(old)], out_dir=str(plan), split_dates=True).chart
    assert runs_of(chart)["Hove Yard"].startswith("Runs 16/05/27 to 30/09/27, ")
    r = engine.add_round(chart, [str(old)], [str(new)], "FF92D050", str(plan), "round")
    runs = {n: line for n, line in runs_of(r.chart).items() if n.startswith("Hove")}
    assert runs["Hove Yard"].startswith("Runs 16/05/27 to 31/07/27, week of Fri 21/05/27")
    assert sorted(runs) == ["Hove Yard", "Hove Yard 01.08-30.09", "Hove Yard 01.10-11.12"]
    assert lime(r.chart)["Hove Yard 01.08-30.09"] == {"4 377 22+45"} and "Hove Yard" not in lime(r.chart)
    again = engine.add_round(r.chart, [str(new)], [str(new)], "FFFFFF00", str(plan), "again").chart
    assert moved_cells(r.chart, again) == set()


def test_a_new_split_that_changes_nothing_shown_adds_nothing(plan):
    old, new = plan / "split.xml", plan / "cut.xml"
    old.write_text(split_plan())
    new.write_text(cut_plan("23:00:00"))
    chart = engine.generate([str(old)], out_dir=str(plan), split_dates=True, calendar=True).chart
    path, given = chart, [str(old)]
    for n in range(3):                                          # (then rounds of the new XML on itself)
        r = engine.add_round(path, given, [str(new)], "FF92D050", str(plan), f"round{n}")
        path, given = r.chart, [str(new)]
        assert moved_cells(chart, path) == set() and runs_of(path) == runs_of(chart)
        assert not any("date splits are not the chart's" in w or "new tab" in w for w in r.warnings)
    late = plan / "late.xml"                                    # (and a change in it later is still given its tab)
    late.write_text(cut_plan())
    r = engine.add_round(path, [str(new)], [str(late)], "FF92D050", str(plan), "late")
    assert lime(r.chart) == {"Hove Yard 16.10-11.12": {"4 377 23+20"}, "Brighton 16.10-11.12": {"4 377 22+50"}}


def split_on(ends, starts):
    """split_plan with its split on another date."""
    return split_plan().replace("2027-09-15", ends).replace("2027-09-16", starts)


@pytest.mark.parametrize("kw", [{}, {"calendar": True}, {"split_names": {"16/09/27 to 11/12/27": "Autumn"}}])
def test_a_split_moved_later_gives_its_new_dates_their_own_tab(plan, kw):
    """The autumn now starts a week later: its new dates have a tab, and the old one keeps the week it still covers,
    marked as it now runs as the summer does."""
    old, new = plan / "split.xml", plan / "moved.xml"
    old.write_text(split_plan())
    new.write_text(split_on("2027-09-29", "2027-09-30"))
    chart = engine.generate([str(old)], out_dir=str(plan), split_dates=True, **kw).chart
    r = engine.add_round(chart, [str(old)], [str(new)], "FF92D050", str(plan), "round")
    first = "Hove Yard Autumn" if "split_names" in kw else "Hove Yard 16.09-29.09"
    runs = runs_of(r.chart)
    assert [n for n in runs if n.startswith("Hove")] == ["Hove Yard", first, "Hove Yard 30.09-11.12"]
    assert runs["Hove Yard"].startswith("Runs 16/05/27 to 15/09/27, week of Fri 21/05/27")
    assert "16/09/27 to 29/09/27" in runs[first] and "week of Fri 17/09/27 to Sat 25/09/27" in runs[first]
    assert runs["Hove Yard 30.09-11.12"].startswith("Runs 30/09/27 to 11/12/27, week of Fri 01/10/27")
    marks = lime(r.chart)
    assert "4 377 22+30" in marks[first] and not {"Hove Yard", "Hove Yard 30.09-11.12"} & set(marks)
    shown = {n: {v for (tab, _c), (v, _f, _t) in cells_of(r.chart).items() if tab == n} for n in runs}
    assert "4 377 23+00" in shown["Hove Yard 30.09-11.12"] and "4 377 23+00" not in shown[first]
    assert any(w.startswith("Hove Yard 30.09-11.12 is a new tab: with these changes 30/09/27 to 11/12/27 is no longer")
               for w in r.warnings)
    assert not any("date splits are not the chart's" in w for w in r.warnings)
    if kw.get("calendar"):
        key = [row[1].value for row in openpyxl.load_workbook(r.chart)["Calendar"].iter_rows(max_col=2) if row[1].value]
        assert {"16/05/27 to 15/09/27 (main part)", "16/09/27 to 29/09/27", "30/09/27 to 11/12/27"} <= set(key)
    again = engine.add_round(r.chart, [str(new)], [str(new)], "FFFFFF00", str(plan), "again")
    assert moved_cells(r.chart, again.chart) == set() and runs_of(again.chart) == runs
    assert not any("date splits are not the chart's" in w for w in again.warnings)


@pytest.mark.parametrize("ends, starts, tab", [("2027-08-31", "2027-09-01", "01.09-15.09"),
                                               ("2027-09-12", "2027-09-13", "13.09-15.09")])
def test_a_split_moved_earlier_gives_its_new_dates_their_own_tab(plan, ends, starts, tab):
    """The autumn now starts earlier: the new dates have a tab, and the summer's keeps those before them. (Three days
    are shown as any part too short for a week is.)"""
    old, new = plan / "split.xml", plan / "moved.xml"
    old.write_text(split_plan())
    new.write_text(split_on(ends, starts))
    chart = engine.generate([str(old)], out_dir=str(plan), split_dates=True).chart
    r = engine.add_round(chart, [str(old)], [str(new)], "FF92D050", str(plan), "round")
    runs = {n: line for n, line in runs_of(r.chart).items() if n.startswith("Hove")}
    assert set(runs) == {"Hove Yard", f"Hove Yard {tab}", "Hove Yard 16.09-11.12"}
    assert datetime.date.fromisoformat(ends).strftime("Runs 16/05/27 to %d/%m/%y, ") in runs["Hove Yard"]
    assert ("shorter than a week" in runs[f"Hove Yard {tab}"]) == (tab == "13.09-15.09")
    marks = lime(r.chart)
    assert "4 377 23+00" in marks[f"Hove Yard {tab}"] or tab == "13.09-15.09"
    assert "Hove Yard" not in marks and "Hove Yard 16.09-11.12" not in marks
    assert not any("date splits are not the chart's" in w for w in r.warnings)
    again = engine.add_round(r.chart, [str(new)], [str(new)], "FFFFFF00", str(plan), "again").chart
    assert moved_cells(r.chart, again) == set()


def test_a_split_moved_with_nothing_shown_changed_keeps_the_tabs(plan):
    """Only the headcode changes at the split, which the chart does not show, and another split makes the tabs."""
    old, new = plan / "old.xml", plan / "new.xml"
    old.write_text(cut_plan("23:00:00"))
    new.write_text(cut_plan("23:00:00", "2027-11-10"))
    chart = engine.generate([str(old)], out_dir=str(plan), split_dates=True).chart
    path, given = chart, old
    for n in range(2):
        r = engine.add_round(path, [str(given)], [str(new)], "FF92D050", str(plan), f"round{n}")
        path, given = r.chart, new
        assert moved_cells(chart, path) == set()
        assert not any("new tab" in w for w in r.warnings)


def test_a_split_that_has_gone_keeps_both_tabs_marked_with_the_warning(plan):
    old, new = plan / "split.xml", plan / "gone.xml"
    old.write_text(split_plan())
    new.write_text(xml([train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S3")]),
                        train("5A02", "2", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "S3", "")])],
                       [diagram(1, "377/4", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [1])],
                                "BI3 05+00"),
                        diagram(3, "377/4", [("HOVEY36", "05:00:00", "BRGHTN", "05:30:00", "5A02", "2", [3])],
                                "Stabld")], start="2027-05-16", end="2027-12-11"))
    chart = engine.generate([str(old)], out_dir=str(plan), split_dates=True).chart
    r = engine.add_round(chart, [str(old)], [str(new)], "FF92D050", str(plan), "round")
    assert runs_of(r.chart) == runs_of(chart)
    assert "4 377 22+30" in lime(r.chart)["Hove Yard 16.09-11.12"]
    assert any(w.startswith("The updated timetable's date splits are not the chart's") for w in r.warnings)


def test_a_split_moved_beside_one_that_has_gone_still_warns(plan):
    from rstools.berthing import rounds
    d = [datetime.date(2027, m, 1) for m in range(1, 9)]
    assert rounds._gone({d[2]}, {d[2]}, {d[3]}) == []                       # (moved)
    assert rounds._gone({d[2], d[5]}, {d[2], d[5]}, {d[3]}) == [d[5]]       # (one moved, one gone)
    assert rounds._gone({d[2], d[4]}, {d[2], d[4]}, {d[4], d[6]}) == [d[2]]     # (the new one is past another split)
    assert rounds._gone({d[2], d[3]}, {d[3]}, {d[3]}) == []                 # (gone before this round)


# ------------------------------------------------------------- 5.0.36: what a round, a comparison or a week kept
def notes_of(path):
    return [str(v) for (v,) in openpyxl.load_workbook(path)["Notes"].iter_rows(max_col=1, values_only=True) if v]


def left_under(path):
    """{a heading of cells a unit has left: its lines} on a chart's Notes."""
    out, at = {}, None
    for line in notes_of(path):
        if line.startswith("Cells a unit "):
            at = out.setdefault(line, [])
        elif at is not None and ": Vacated: was " in line:
            at.append(line)
    return out


def test_a_comparison_keeps_the_size_of_the_charts_boxes(plan):
    old, new = plan / "a.xml", plan / "b.xml"
    old.write_text(split_plan())
    new.write_text(split_plan().replace("22:30:00", "22:40:00"))
    a, b = (engine.generate([str(p)], out_dir=str(plan), name=p.stem, rows="shown").chart for p in (old, new))
    r = engine.compare_charts(a, b, "FF92D050", str(plan), "compared")
    rows = [{ws.title: ws.max_row for ws in openpyxl.load_workbook(p) if ws.title not in ("Cover", "Notes")}
            for p in (b, r.chart)]
    assert rows[0] == rows[1]


@pytest.mark.parametrize("split", [False, True])
def test_a_round_keeps_a_tab_red_until_its_unit_is_put_right(plan, split):
    """BI1 is sent on to a diagram that does not leave from its berth: red on the chart, after a round, and after one
    whose colour covers the cell; not once the plan is put right."""
    odd, later, right = plan / "odd.xml", plan / "later.xml", plan / "right.xml"
    wrong = split_plan().replace("BI3 05+00", "BI9 05+00").replace("BI5 05+00", "BI9 05+00")
    odd.write_text(wrong)
    later.write_text(wrong.replace("22:30:00", "22:40:00"))
    right.write_text(split_plan())
    chart = engine.generate([str(odd)], out_dir=str(plan), split_dates=split).chart

    def red(path):
        wb = openpyxl.load_workbook(path)
        tabs = [ws.title for ws in wb if (ws.sheet_properties.tabColor is not None
                                          and ws.sheet_properties.tabColor.rgb[-6:] == "FF0000")]
        said = [n for n in notes_of(path) if "in red, with a unit to check" in n]
        legend = [v for row in wb.worksheets[0].iter_rows(values_only=True) for v in row
                  if str(v).startswith("A red tab has a unit")]
        return tabs, said, len(legend)
    tabs, said, _n = red(chart)
    assert "Hove Yard" in tabs and len(said) == 1
    for new in (odd, later):
        got = red(engine.add_round(chart, [str(odd)], [str(new)], "FF92D050", str(plan), "round").chart)
        assert got == (tabs, said, 1)
    fixed = red(engine.add_round(chart, [str(odd)], [str(right)], "FF92D050", str(plan), "fixed").chart)
    assert "Hove Yard" not in fixed[0]


def tab_colour(path, title):
    got = openpyxl.load_workbook(path)[title].sheet_properties.tabColor
    return got.rgb[-6:] if got is not None else ""


def test_a_comparison_keeps_the_newer_charts_red_tabs(plan):
    """(5.0.37) Red on the newer chart, so red on the comparison, whose Notes name the tab as a chart's do: a round
    added to the comparison still sees to it. Red on the older chart alone is not carried over."""
    good, odd = plan / "good.xml", plan / "odd.xml"
    good.write_text(split_plan())
    odd.write_text(split_plan().replace("BI3 05+00", "BI9 05+00").replace("BI5 05+00", "BI9 05+00"))
    a, b = (engine.generate([str(p)], out_dir=str(plan), name=p.stem).chart for p in (good, odd))
    assert tab_colour(b, "Hove Yard") == engine.RED_TAB
    out = engine.compare_charts(a, b, "FF92D050", str(plan), "compared").chart
    assert tab_colour(out, "Hove Yard") == engine.RED_TAB
    assert "1 tab in red, with a unit to check: Hove Yard." in notes_of(out)
    usual = tab_colour(a, "Hove Yard")
    fixed = engine.add_round(out, [str(odd)], [str(good)], "FF92D050", str(plan), "fixed").chart
    assert tab_colour(fixed, "Hove Yard") == usual == "00B0F0"         # (its colour in the built-in layout)
    again = engine.generate([str(good)], b, out_dir=str(plan), name="again").chart
    assert tab_colour(again, "Hove Yard") == usual
    back = engine.compare_charts(b, a, "FF92D050", str(plan), "back").chart
    assert tab_colour(back, "Hove Yard") == usual and "Notes" not in openpyxl.load_workbook(back).sheetnames


@pytest.mark.parametrize("calendar", [False, True])
def test_a_split_tab_that_is_put_right_has_its_parts_colour_again(plan, calendar):
    """(5.0.37) Its colour is read from the Calendar, or from another tab of the same part."""
    from rstools.berthing.layout import read_chart
    from rstools.berthing.mapping import load
    (plan / "later.xml").write_text(later_plan(arrive="22:45:00"))
    chart = engine.generate([str(plan / "later.xml")], out_dir=str(plan), split_dates=True, calendar=calendar).chart
    wb = openpyxl.load_workbook(chart)
    ws = next(w for w in wb.worksheets if w.title.startswith("Hove Yard 16.09"))
    name, was = ws.title, ws.sheet_properties.tabColor.rgb[-6:]
    ws.sheet_properties.tabColor = "FF" + engine.RED_TAB
    if not calendar:
        twin, base = wb.copy_worksheet(ws), wb.copy_worksheet(wb["Hove Yard"])
        base.title, twin.title = "Brighton2", name.replace("Hove Yard", "Brighton2")
        twin.sheet_properties.tabColor = "FF" + was
    notes = wb["Notes"] if "Notes" in wb.sheetnames else wb.create_sheet("Notes")
    notes.cell(notes.max_row + 2, 1).value = engine.red_note([name])
    wb.save(plan / "red.xlsx")
    back = {sh.name: sh for sh in read_chart(str(plan / "red.xlsx"), load()).sheets}
    assert back[name].was_red and back[name].tab == was != engine.RED_TAB


def test_a_round_keeps_a_tab_red_for_a_broken_rule(plan):
    """Five units on one siding: over its capacity. The rules are checked only when a chart is made, so the tab
    stays red while a cell still has the rule's colour."""
    from rstools.berthing import rules
    trains = [train(f"5S0{i}", str(i), [("HOVE", "20:00:00", "HOVEY36", f"21:0{i}:00", "4", "S3")])
              for i in range(1, 6)]
    diagrams = [diagram(i, "377/4", [("HOVE", "20:00:00", "HOVEY36", f"21:0{i}:00", f"5S0{i}", str(i), [])], "Stabld")
                for i in range(1, 6)]
    full = plan / "full.xml"
    full.write_text(xml(trains, diagrams))
    chart = engine.generate([str(full)], out_dir=str(plan), rule_colours=dict(rules.RULE_COLOURS)).chart
    tab = openpyxl.load_workbook(chart)["Hove Yard"].sheet_properties.tabColor
    assert tab.rgb[-6:] == "FF0000"
    r = engine.add_round(chart, [str(full)], [str(full)], "FF92D050", str(plan), "round").chart
    assert openpyxl.load_workbook(r)["Hove Yard"].sheet_properties.tabColor.rgb[-6:] == "FF0000"
    assert any(n == "1 tab in red, with a unit to check: Hove Yard." for n in notes_of(r))


def test_a_round_lists_a_date_splits_vacated_cells_under_their_own_heading(plan):
    old, new = plan / "old.xml", plan / "new.xml"
    old.write_text(later_plan(road="S4"))
    new.write_text(later_plan(road="S4").replace("06:00:00", "06:10:00").replace("BI8 06+00", "BI8 06+10"))
    chart = engine.generate([str(old)], out_dir=str(plan), split_dates=True, split_colours={}).chart
    parts, rounds_ = (f"Cells a unit has left, filled in {whose} colour with a note:" for whose in
                      ("their part's", "the round's"))
    want = left_under(chart)
    assert list(want) == [parts] and want[parts]
    path = engine.add_round(chart, [str(old)], [str(old)], "FF92D050", str(plan), "one").chart
    assert left_under(path) == want
    path = engine.add_round(path, [str(old)], [str(new)], "FF92D050", str(plan), "two").chart
    got = left_under(path)
    assert set(got[parts]) <= set(want[parts]) and got[parts] and set(got) <= {parts, rounds_}


def test_a_berth_only_a_date_split_uses_is_marked_as_its_change(plan):
    """From 16/09/27 BI1 berths on road S9, which the chart does not have: its 'Other' berth is only on the later
    tab, and every cell of it is the split's change."""
    (plan / "s9.xml").write_text(later_plan(road="S9"))
    chart = engine.generate([str(plan / "s9.xml")], out_dir=str(plan), split_dates=True, split_colours={}).chart
    ws = openpyxl.load_workbook(chart)["Hove Yard 16.09-11.12"]
    top = next(r for r in range(1, ws.max_row + 1) if str(ws.cell(r, 1).value).startswith("Other"))
    cells = [c for row in ws.iter_rows(min_row=top, max_row=top + 2, min_col=3) for c in row
             if str(c.value).startswith("4 377")]
    assert cells and all(c.fill.fill_type and c.fill.fgColor.rgb[-6:] in DS.COLOURS for c in cells)


def test_a_dated_charts_weeks_keep_the_notes_in_its_day_columns(plan):
    from rstools.berthing import dated as D
    (plan / "split.xml").write_text(split_plan())
    first = datetime.date(2027, 6, 4)
    chart = D.generate([str(plan / "split.xml")], first, first + DS.DAY * 16, "", str(plan), "dated",
                       sheets="both").chart
    wb = openpyxl.load_workbook(chart)

    def on(text):
        return {ws.title for ws in wb for row in ws.iter_rows() for c in row if text in str(c.value)}
    assert on("NOT USED BY SOUTHERN") == {"Preston Park", "Preston Park 04.06"}
    assert on("Driver Splits Sun AM") >= {"Streatham Hill", "Streatham Hill 04.06"}
    whole = {n for n in on("NO PERMISSIVE WORKING AND NO SINGLE")}               # (typed across the first column)
    assert {n.removesuffix(" 04.06") for n in whole if n.endswith(" 04.06")} == {
        n.removesuffix(" 11.06") for n in whole if n.endswith(" 11.06")} != set()


def test_a_report_with_no_date_splits_says_which_tabs_have_nothing_to_show(plan):
    from rstools.berthing import splitcheck
    text = xml([train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S3")])],
               [diagram(1, "377/4", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "5A01", "1", [1])], "Stabld")],
               start="2027-05-16", end="2027-12-11")
    (plan / "one.xml").write_text(text)
    r = splitcheck.check([str(plan / "one.xml")], str(plan), "one", tabs=["trains", "calendar", "crew"])
    assert r.look == ["The XML has no date splits, so there is nothing to show on Train changes and Calendar."]
    assert engine.needs_eye(r)

    def left_out(made):
        rows = openpyxl.load_workbook(made.chart)["Summary"].iter_rows(values_only=True)
        return [row[1] for row in rows if row[0] == "Tabs left out"]
    assert left_out(r) == ["Train changes and Calendar: the timetable has no date splits"]
    assert not {"Train changes", "Calendar"} & set(openpyxl.load_workbook(r.chart).sheetnames)
    crew = splitcheck.check([str(plan / "one.xml")], str(plan), "two", tabs=["crew"])
    assert not crew.look and not left_out(crew)
    (plan / "split.xml").write_text(split_plan())
    three = splitcheck.check([str(plan / "split.xml")], str(plan), "three", tabs=["calendar", "trains"])
    assert not three.look and not left_out(three)
    assert {"Train changes", "Calendar"} <= set(openpyxl.load_workbook(three.chart).sheetnames)


@pytest.mark.parametrize("damage", ["{ not json", '{"sheets": 3}', '{"sheets": [{"kind": "grid"}]}'])
def test_a_saved_location_set_that_cannot_be_read_is_said(plan, damage):
    from rstools.berthing import dated as D, sets
    (plan / "split.xml").write_text(split_plan())
    old = str(plan / "split.xml")
    assert not sets.unread("SNGX") and not sets.unreadable("SNGX")
    place = sets.path("SNGX")
    os.makedirs(os.path.dirname(place), exist_ok=True)
    with open(place, "w", encoding="utf-8") as fh:
        fh.write(damage)
    try:
        day = datetime.date(2027, 6, 4)
        runs = [engine.generate([old], out_dir=str(plan)), engine.blank(out_dir=str(plan)),
                D.generate([old], day, day, "", str(plan))]
        for r in runs:
            assert any(t.startswith("Your saved SNGX locations could not be read") for t in r.look)
            assert engine.needs_eye(r)
            assert notes_of(r.chart).count("Your saved SNGX berthing locations could not be read, so the built-in ones "
                                           "were used.") == 1
        laid = engine.generate([old], runs[0].chart, str(plan))                   # (laid out from a chart)
        assert not laid.look and not any("could not be read" in n for n in notes_of(laid.chart))
        assert sets.describe("SNGX").startswith("Your saved SNGX locations could not be read")
    finally:
        os.remove(place)
    assert sets.describe("SNGX").startswith("The app's built-in SNGX locations")


# ------------------------------------------------------------- 5.0.36: the owner's answers on the outputs
def key_of(path, tab):
    """{the words of a tab's colour key: its fill}."""
    ws = openpyxl.load_workbook(path)[tab]
    col = next((c for c in (18, 20) if ws.cell(1, c).value == "Colour key"), 0)
    return {ws.cell(r, col).value: ws.cell(r, col).fill.fgColor.rgb for r in range(2, 20)
            if col and ws.cell(r, col).value}


@pytest.mark.parametrize("words", [False, True])
def test_an_older_highlight_keeps_its_own_words_in_the_colour_key(plan, words):
    from rstools.berthing import activities
    old, new, later = plan / "a.xml", plan / "b.xml", plan / "c.xml"
    old.write_text(later_plan(arrive="22:45:00"))
    new.write_text(later_plan(arrive="22:50:00"))
    later.write_text(later_plan(arrive="22:50:00").replace("06:00:00", "06:10:00").replace("BI8 06+00", "BI8 06+10"))
    kw = {"colour_key": True, "only_changed": words}
    chart = engine.generate([str(old)], out_dir=str(plan), split_dates=True, split_colours={},
                            activity_colours=dict(activities.COLOURS), **kw).chart
    tab = "Hove Yard 16.09-11.12"
    was = {w.removesuffix(" \u2013 a cell a unit has left") for w in key_of(chart, tab)}
    assert "Changed in 16/09/27 to 11/12/27" in was
    one = engine.add_round(chart, [str(old)], [str(old)], "FF92D050", str(plan), "one", **kw).chart
    kept = {w.removesuffix(" \u2013 a cell a unit has left") for w in key_of(one, tab)}
    assert "Changed in 16/09/27 to 11/12/27" in kept and not any("round" in w for w in kept)
    assert {w for w in was if w.startswith("Missing activity")} <= kept
    two = engine.add_round(one, [str(old)], [str(new)], "FF92D050", str(plan), "two", **kw).chart
    assert any(w.startswith("Changed in this round") for w in key_of(two, tab))
    three = engine.add_round(two, [str(new)], [str(later)], "FFFFFF00", str(plan), "three", issue="Proof 3", **kw).chart
    said = " / ".join(key_of(three, tab))
    assert "Changed in an earlier round" in said and "this round" not in said
    four = engine.add_round(three, [str(later)], [str(later)], "FF00B0F0", str(plan), "four", **kw).chart
    assert "Changed in Proof 3" in " / ".join(w for t in ("Hove Yard", tab) for w in key_of(four, t))


def test_a_highlight_the_chart_has_no_words_for_is_marked_before_this_round(plan):
    old, new = plan / "a.xml", plan / "b.xml"
    old.write_text(split_plan())
    new.write_text(split_plan().replace("22:30:00", "22:40:00"))
    chart = engine.generate([str(old)], out_dir=str(plan)).chart
    one = engine.add_round(chart, [str(old)], [str(new)], "FF92D050", str(plan), "one").chart       # (no key)
    two = engine.add_round(one, [str(new)], [str(new)], "FFFFFF00", str(plan), "two", colour_key=True).chart
    assert "Marked before this round" in key_of(two, "Hove Yard")
    assert key_of(two, "Hove Yard")["Marked before this round"] == "FF92D050"


def test_a_comparison_says_which_berths_the_newer_chart_does_not_have(plan):
    (plan / "split.xml").write_text(split_plan())
    old = engine.generate([str(plan / "split.xml")], out_dir=str(plan), name="old").chart
    wb = openpyxl.load_workbook(old)
    ws = wb["Hove Yard"]
    top = next(r for r in range(1, ws.max_row) if ws.cell(r, 1).value == "Siding 3")
    end = next((r for r in range(top + 1, ws.max_row) if str(ws.cell(r, 1).value).startswith("Siding ")),
               ws.max_row + 1)
    for m in list(ws.merged_cells.ranges):
        ws.unmerge_cells(str(m))
    ws.delete_rows(top, end - top)
    wb.save(plan / "new.xlsx")
    r = engine.compare_charts(old, str(plan / "new.xlsx"), "FF92D050", str(plan), "compared")
    rows = list(openpyxl.load_workbook(r.report)["Changes"].iter_rows(min_row=2, values_only=True))
    n = sum(row[:2] == ("Hove Yard", "Siding 3") for row in rows)
    line = f"Hove Yard, Siding 3 is not on the newer chart, so its {n} changes are only in the change report."
    assert n > 1 and r.look == [line] and engine.needs_eye(r)
    summary = list(openpyxl.load_workbook(r.report)["Summary"].iter_rows(values_only=True))
    assert any(row[:2] == ("Not on the newer chart", line) for row in summary)
    same = engine.compare_charts(str(plan / "new.xlsx"), old, "FF92D050", str(plan), "other way")
    assert not same.look                                                        # (a berth only the newer chart has)


def full_plan(units=5):
    """`units` four-car units a night on Hove Yard's Siding 3, which holds 12 cars."""
    trains = [train(f"5S0{i}", str(i), [("HOVE", "20:00:00", "HOVEY36", f"21:0{i}:00", "4", "S3")])
              for i in range(1, units + 1)]
    return xml(trains, [diagram(i, "377/4", [("HOVE", "20:00:00", "HOVEY36", f"21:0{i}:00", f"5S0{i}", str(i), [])],
                                "Stabld") for i in range(1, units + 1)], start="2027-05-16", end="2027-12-11")


def test_the_notes_list_a_berth_over_capacity_with_the_rules_off(plan):
    from rstools.berthing import activities, dated as D, rules
    (plan / "full.xml").write_text(full_plan())
    (plan / "fits.xml").write_text(full_plan(3))
    full, line = str(plan / "full.xml"), "Hove Yard, Siding 3: holds 12 cars, has 20 on Monday to Sunday nights."
    for kw in ({}, {"activity_colours": dict(activities.COLOURS)}, {"split_dates": True}):
        said = notes_of(engine.generate([full], out_dir=str(plan), **kw).chart)
        assert said.count(line) == 1 and "Nothing needs checking." not in said
    on = notes_of(engine.generate([full], out_dir=str(plan), rule_colours=dict(rules.RULE_COLOURS)).chart)
    assert line not in on and any("It holds 12 cars and has up to 20" in n for n in on)
    assert not any("holds 12 cars" in n for n in notes_of(engine.generate([str(plan / "fits.xml")],
                                                                          out_dir=str(plan)).chart))
    day = datetime.date(2027, 6, 4)
    dated_ = notes_of(D.generate([full], day, day + DS.DAY * 2, "", str(plan)).chart)
    assert "Hove Yard, Siding 3: holds 12 cars, has 20 on the nights of Friday 04/06 to Sunday 06/06." in dated_


def test_over_capacity_nights_in_words():
    from rstools.berthing.rules import _night_runs
    assert [_night_runs(n) for n in ([1], [0, 1], [0, 1, 2, 4], range(7))] == [
        "Tuesday night", "Monday and Tuesday nights", "Monday to Wednesday and Friday nights",
        "Monday to Sunday nights"]


def test_a_part_of_the_splits_over_capacity_is_named(plan):
    """Two of the five units berth on another road until the autumn."""
    trains, diagrams = [], []
    for i in range(1, 6):
        for head, road, start, end in ((f"5S0{i}", "S4" if i > 3 else "S3", "2027-05-16", "2027-09-15"),
                                       (f"5T0{i}", "S3", "2027-09-16", "2027-12-11")):
            key = f"{i}{road}{head[1]}"
            trains.append(train(head, key, [("HOVE", "20:00:00", "HOVEY36", f"21:0{i}:00", "4", road)]))
            diagrams.append(dated(diagram(i, "377/4", [("HOVE", "20:00:00", "HOVEY36", f"21:0{i}:00", head, key, [])],
                                          "Stabld"), start, end))
    (plan / "part.xml").write_text(xml(trains, diagrams, start="2027-05-16", end="2027-12-11"))
    said = notes_of(engine.generate([str(plan / "part.xml")], out_dir=str(plan), split_dates=True).chart)
    assert [n for n in said if "Siding 3: holds" in n] == [
        "16/09/27 to 11/12/27: Hove Yard, Siding 3: holds 12 cars, has 20 on Monday to Sunday nights."]


def test_the_calendar_key_says_which_dates_have_no_colour(plan):
    """A week in September runs another way and is left out: said in the key, and still after a round."""
    trains = [train("5A01", "1", [("BRGHTN", "22:00:00", "HOVEY36", "22:30:00", "", "S3")]),
              train("5A04", "4", [("BRGHTN", "22:30:00", "HOVEY36", "23:00:00", "", "S3")]),
              train("5A06", "6", [("BRGHTN", "22:50:00", "HOVEY36", "23:20:00", "", "S3")])]
    text = xml(trains, [dated(diagram(1, "377/4", [("BRGHTN", leave, "HOVEY36", at, head, head[-1], [1])], "Stabld"),
                              a, b) for head, leave, at, a, b in (
        ("5A01", "22:00:00", "22:30:00", "2027-05-16", "2027-09-15"),
        ("5A04", "22:30:00", "23:00:00", "2027-09-16", "2027-09-22"),
        ("5A06", "22:50:00", "23:20:00", "2027-09-23", "2027-12-11"))], start="2027-05-16", end="2027-12-11")
    path = plan / "short.xml"
    path.write_text(text)
    chart = engine.generate([str(path)], out_dir=str(plan), split_dates=True, calendar=True).chart
    again = engine.add_round(chart, [str(path)], [str(path)], "FF92D050", str(plan), "round").chart
    for made in (chart, again):
        rows = [(row[0].fill.fill_type, row[1].value) for row in openpyxl.load_workbook(made)["Calendar"].iter_rows()]
        assert rows[-1] == (None, "No colour: a short week left out (16/09/27 to 22/09/27)")
    shown = engine.generate([str(path)], out_dir=str(plan), split_dates=True, calendar=True, short_weeks=True).chart
    assert not any("No colour" in str(row[1].value) for row in openpyxl.load_workbook(shown)["Calendar"].iter_rows())


@pytest.mark.parametrize("nights, breaks", [(7, []), (10, []), (11, [16]), (21, [16, 30])])
def test_a_long_dated_chart_prints_seven_nights_to_a_page(plan, nights, breaks):
    from rstools.berthing import dated as D
    (plan / "split.xml").write_text(split_plan())
    first = datetime.date(2027, 6, 4)
    chart = D.generate([str(plan / "split.xml")], first, first + DS.DAY * (nights - 1), "", str(plan), "dated",
                       sheets="both").chart
    wb = openpyxl.load_workbook(chart)
    ws = wb["Hove Yard"]
    assert [b.id for b in ws.col_breaks.brk] == breaks and ws.page_setup.orientation == "landscape"
    if breaks:
        assert ws.page_setup.scale == 60 and not ws.sheet_properties.pageSetUpPr.fitToPage
        assert ws.print_title_cols == "$A:$B" and ws.print_title_rows and ws.page_setup.paperSize == 8
        # (seven nights and the two columns are no wider than an A3 page at 60%: 26.2 inches at 96 dots, 7 a letter)
        wide = [ws.column_dimensions[openpyxl.utils.get_column_letter(c)].width for c in range(1, 17)]
        assert sum(w * 7 + 5 for w in wide) < 26.2 * 96
    else:
        assert ws.page_setup.fitToWidth == 1 and ws.sheet_properties.pageSetUpPr.fitToPage
    for name in wb.sheetnames:
        if name.startswith("Hove Yard "):                       # (a week's sheet: one page)
            assert not wb[name].col_breaks.brk and wb[name].page_setup.fitToWidth == 1


# ------------------------------------------------------------- 5.0.36: Bognor's Plat1 is Plat 1
def bognor_plan(arrive="22:30:00"):
    return xml([train("2B01", "1", [("BRHM", "22:00:00", "BOGNORR", arrive, "", "1")])],
               [diagram(1, "377/4", [("BRHM", "22:00:00", "BOGNORR", arrive, "2B01", "1", [1])], "Stabld")],
               start="2027-05-16", end="2027-12-11")


def as_plat1(path):
    """A chart as the versions before made it: Bognor's first platform 'Plat1'."""
    wb = openpyxl.load_workbook(path)
    cell = next(c for (c,) in wb["Bognor"].iter_rows(max_col=1) if c.value == "Plat 1")
    cell.value = "Plat1"
    out = path.replace(".xlsx", " old.xlsx")
    wb.save(out)
    return out


def test_bognors_first_platform_is_named_as_its_neighbours_are():
    from rstools.berthing import mapping
    from rstools.berthing.layout import load_default
    sheet = next(s for s in load_default().sheets if s.name == "Bognor")
    assert [b.label for b in sheet.blocks if b.label.startswith("Plat")][:4] == ["Plat 1", "Plat 2", "Plat 3", "Plat 4"]
    rows = mapping.Locations(mapping._parse(mapping._read(mapping.DEFAULT_CSV)))
    assert rows.berth("Bognor", "Plat 1") == rows.berth("Bognor", "Plat1") == mapping.Berth("BOGNORR", ("1", "1F"))
    assert mapping.norm("Plat1") == mapping.norm("PLAT 1") != mapping.norm("Plat 11") and mapping.norm("Plat") == "plat"


def test_a_plat1_chart_compares_and_takes_a_round(plan):
    old, new = plan / "a.xml", plan / "b.xml"
    old.write_text(bognor_plan())
    new.write_text(bognor_plan("22:40:00"))
    chart = engine.generate([str(old)], out_dir=str(plan), name="new").chart
    before = as_plat1(chart)
    for a, b in ((before, chart), (chart, before)):
        r = engine.compare_charts(a, b, "FF92D050", str(plan), "same")
        assert r.summary.startswith("No differences") and not r.look
    r = engine.compare_charts(before, engine.generate([str(new)], out_dir=str(plan), name="b").chart, "FF92D050",
                              str(plan), "changed")
    kinds = [row[1:4] for row in openpyxl.load_workbook(r.report)["Changes"].iter_rows(min_row=2, values_only=True)
             if row[0] == "Bognor"]
    assert kinds and all(k[0] == "Plat 1" and k[2] == "Changed" for k in kinds)
    r = engine.add_round(before, [str(old)], [str(new)], "FF92D050", str(plan), "round")
    ws = openpyxl.load_workbook(r.chart)["Bognor"]
    assert any(c.value == "Plat1" for (c,) in ws.iter_rows(max_col=1)) and lime(r.chart)["Bognor"] == {"4 377 2240"}
    made = [engine.generate([str(old)], c, str(plan), f"laid out {n}").chart for n, c in enumerate((before, chart))]
    assert moved_cells(*made) == {"Bognor"}
    a, b = ([v for (tab, _c), (v, _f, _n) in cells_of(m).items() if tab == "Bognor"] for m in made)
    assert [v if v != "Plat1" else "Plat 1" for v in a] == b and "Plat1" in a


def test_saved_plat1_locations_notes_and_berth_list_still_match(plan):
    from rstools.berthing import mapping, notes, rules, sets
    from rstools.berthing.layout import load_default
    (plan / "a.xml").write_text(bognor_plan())
    table = [dict(r, Berth="Plat1") if (r["Sheet"], r["Berth"]) == ("Bognor", "Plat 1") else r
             for r in sets.rows("SNGX")]
    assert sum(r["Berth"] == "Plat1" for r in table) == 1
    note = notes.entry("", ["Mind the gap"])
    row = {"Sheet": "Bognor", "Berth": "Plat1", "TIPLOC": "BOGNORR", "Codes": "1;1F", "Note": ""}
    paths = [sets.path("SNGX"), mapping.user_path(), notes.path()]
    os.makedirs(os.path.dirname(paths[0]), exist_ok=True)
    try:
        # the built-in layout, with a berth list and notes saved under the old name
        from rstools import csvfile
        csvfile.write(paths[1], list(row), [dict(row, Codes="1;1F;9")])
        assert mapping.load().berth("Bognor", "Plat 1").codes == ("1", "1F", "9")
        assert len(mapping.load().sheet("Bognor")) == len(mapping._parse(mapping._read(mapping.DEFAULT_CSV))["bognor"])
        os.remove(paths[1])
        for key in ("Bognor|Plat1", "Bognor|Plat 1"):
            layout = load_default()
            assert notes.apply(layout, "DEC26", {"DEC26": {key: note}}) == 1
            assert notes.saved_key({key: note}, "Bognor|Plat 1") == notes.saved_key({key: note}, "Bognor|Plat1") == key
        # locations saved under the old name: the units still find it, its row in the list is not doubled
        assert sets.save_rows("SNGX", table)
        assert sum(mapping.norm(r["Berth"]) == "plat 1" and r["Sheet"] == "Bognor"
                   for r in mapping._read(paths[1])) == 1
        chart = engine.generate([str(plan / "a.xml")], out_dir=str(plan), name="mine").chart
        cells = [v for (tab, _c), (v, _f, _n) in cells_of(chart).items() if tab == "Bognor"]
        assert "Plat1" in cells and "4 377 2230" in cells and "Plat 1" not in cells
        assert notes.apply(sets.base_layout("SNGX"), "DEC26", {"DEC26": {"Bognor|Plat 1": note}}) == 1
        # saved again from the page, with the name put right: it keeps its notes
        table = [dict(r, Berth="Plat 1") if r["Berth"] == "Plat1" else r for r in sets.rows("SNGX")]
        assert next(r for r in table if r["Berth"] == "Plat 1" and r["Sheet"] == "Bognor")["TIPLOC"] == "BOGNORR"
    finally:
        for p in paths:
            if os.path.exists(p):
                os.remove(p)
    # a rule or capacity file's words for it
    assert rules.words("Plat1") == rules.words("Plat 1") == rules.words("Platform 1")
    roads = rules.roads_of([("BOGNORR", "1")], {"BOGNORR": "Bognor Regis"}, load_default())
    for name in ("Plat1", "Plat 1"):
        assert rules.match("Bognor", name, roads)[0] == {("BOGNORR", "1")}


def test_the_macros_chart_check_reads_plat1_as_plat_1():
    from rstools import stpmacro
    with open(os.path.join(os.path.dirname(stpmacro.__file__), "vba", "ChartIssues.bas"), encoding="ascii") as fh:
        text = fh.read()
    assert 'If t Like "plat#*" Then t = "plat " & Mid$(t, 5)' in text
    assert any(line.split("\t")[-2:] == ["bognor", "plat 1"] for line in stpmacro.data_lines())
