"""Berthing rules (rstools.berthing.rules): read from a rule book, a TPR's tables and the chart's own notes, matched to
the XML's platforms and roads, and the checks for attaching where it is not allowed, over capacity, blocked roads
and 12-car Class 700s (made-up rules and synthetic Attune XML only)."""
import os
import sys
import zipfile
from types import SimpleNamespace

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.berthing import engine, rules as R
from rstools.berthing.xmlread import Move, UnitDiagram

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def docx(path, lines):
    """A Word file with one paragraph for each line."""
    body = "".join(f'<w:p><w:r><w:t xml:space="preserve">{t}</w:t></w:r></w:p>' for t in lines)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/content-types"/>')
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document xmlns:w="{W}"><w:body>{body}'
                   '</w:body></w:document>')
    return str(path)


BOOK = ["Contents", "TOWNVILLE", "Southern", "Platform Lengths:", "1", "12", "Rules:", "General",
        "No attaching or detaching allowed.", "Up Siding:", "If more than 8 cars are berthed in Up Siding this will "
        "block access to Down Siding.", "Berthing Capacity:", "Platform 1:", "08", "No 2 Sdg:", "12",
        "Up Siding:", "12", "OTHERTON", "Southern", "Berthing Capacity:", "Platform 3:", "1 0"]


def test_a_rule_book_gives_capacities_attach_bans_and_blocking():
    got = R.rules_from_lines(BOOK, "Book")
    said = sorted((r.what, r.place, r.road, r.cars, r.blocks) for r in got)
    assert ("cars", "TOWNVILLE", "Platform 1", 8, ()) in said
    assert ("cars", "TOWNVILLE", "No 2 Sdg", 12, ()) in said
    assert ("cars", "OTHERTON", "Platform 3", 10, ()) in said                 # '1 0' as the book sometimes has it
    assert ("no_attach", "TOWNVILLE", "", 0, ()) in said
    assert ("block", "TOWNVILLE", "Up Siding", 8, ("Down Siding",)) in said


def test_a_rule_book_is_read_from_word(tmp_path):
    got = R.read_rulebook(docx(tmp_path / "book.docx", BOOK))
    assert {(r.what, r.road) for r in got} >= {("cars", "Platform 1"), ("no_attach", "")}


def test_a_tpr_berthing_table_gives_capacities_and_its_notes_rules():
    items = [("p", ["Townville"]),
             ("t", ["Berthing Facilities", ["Location", "Cars", "Notes"],
                    ["Up Siding", "12", "12 car Class 700 must not be planned into this siding"],
                    ["No 2 Siding", "6", "Can hold 10 cars but will block access to/from No 3 Siding"],
                    ["Down Siding", "12", "No attaching or detaching permitted"]])]
    got = R.rules_from_tpr_items(items, ["Townville"], "TPR")
    said = {(r.what, r.road, r.cars) for r in got}
    assert ("cars", "Up Siding", 12) in said and ("no_700", "Up Siding", 0) in said
    assert ("cars", "No 2 Siding", 10) in said                 # it holds 10; over 6 it blocks No 3
    assert ("block", "No 2 Siding", 6) in said
    assert ("no_attach", "Down Siding", 0) in said


def test_words_make_abbreviations_whole():
    assert R.words("No 2 Down Sdg N") == (frozenset({"down", "siding", "north"}), (2,))
    assert R.code_words("S2") == (frozenset({"siding"}), (2,), False)
    assert R.code_words("4") == (frozenset({"platform"}), (4,), True)


def roads():
    names = {"TOWN": "Townville", "TOWNSDG": "Townville Sidings", "OTHR": "Otherton"}
    return R.roads_of([("TOWN", "1"), ("TOWN", "2"), ("TOWNSDG", "S1"), ("TOWNSDG", "S2"), ("TOWNSDG", "S3"),
                       ("OTHR", "1")], names)


def test_a_rule_is_matched_by_its_place_and_road():
    rs = roads()
    assert R.match("Townville", "Platform 1", rs) == ({("TOWN", "1")}, "")
    assert R.match("TOWNVILLE", "No 2 Sdg", rs) == ({("TOWNSDG", "S2")}, "")
    assert R.match("Townville", "Sidings 1-3", rs)[0] == {("TOWNSDG", "S1"), ("TOWNSDG", "S2"), ("TOWNSDG", "S3")}
    assert R.match("Elsewhere", "Platform 1", rs) == (set(), "the place is not in the XML")
    assert R.match("Townville", "Platform 9", rs)[1] == "no platform or road of the XML matches"
    # a rule for the whole place: its platforms and the sidings named after it, not another place's
    assert R.match("Townville", "", rs)[0] == {("TOWN", "1"), ("TOWN", "2"), ("TOWNSDG", "S1"), ("TOWNSDG", "S2"),
                                               ("TOWNSDG", "S3")}


def diag(key, fleet, moves, stops=(), day=0):
    return UnitDiagram(key, fleet, {day}, "L", 0,
                       [Move(hc, hc, o, t, dep, arr, list(units)) for o, dep, t, arr, hc, units in moves], [],
                       stops=list(stops))


def link(key, fleet, road="S1", day=0, nxt="", next_day=1, arrived=72000, left=21600):
    return SimpleNamespace(day=day, key=key, fleet=fleet, loc="TOWNSDG", road=road, next_day=next_day,
                           next_key=nxt, train_in="5A01", train_out="5A02", arrived=arrived, left=left)


def placed(*rules):
    return [R.Placed(r, set(roads), set(blocks), "") for r, roads, blocks in rules]


CARS = {"377/4": 4, "700/0": 8, "700/1": 12}.get


def test_more_cars_than_a_road_holds_is_over_capacity():
    rules = placed((R.Rule("cars", "Townville", "No 1", 8), {("TOWNSDG", "S1")}, ()))
    links = [link("BI1", "377/4"), link("BI2", "377/4"), link("BI3", "377/4", next_day=3)]
    found = R.check(rules, {}, links, lambda *a: "S1", CARS)
    assert sorted(m.key for m in found if m.kind == R.OVER) == ["BI1", "BI2", "BI3"]
    assert "It holds 8 cars and has up to 12 on Monday night:" in found[0].why
    # on Tuesday night only BI3 (4 cars) is there
    assert not [m for m in found if "Tuesday" in m.why]


def test_units_on_a_road_at_different_times_are_not_over_capacity():
    """(17 Dec 2026, the owner: 'over capacity' where there is room) a unit that leaves before the next comes is
    not counted with it, and one that leaves the same day is not counted all week."""
    rules = placed((R.Rule("cars", "Townville", "No 1", 8), {("TOWNSDG", "S1")}, ()))
    links = [link("BI1", "377/4", next_day=0, arrived=36000, left=50400),      # 10:00 to 14:00 on Monday
             link("BI2", "377/4", next_day=0, arrived=54000, left=61200),      # 15:00 to 17:00
             link("BI3", "377/4", arrived=72000, left=21600),                  # Monday night
             link("BI4", "377/4", arrived=79200, left=18000)]
    assert not R.check(rules, {}, links, lambda *a: "S1", CARS)
    links.append(link("BI5", "377/4", arrived=80000, left=19000))               # 12 cars at once on Monday night
    found = R.check(rules, {}, links, lambda *a: "S1", CARS)
    assert sorted(m.key for m in found) == ["BI3", "BI4", "BI5"]
    assert "has up to 12 on Monday night" in found[0].why


def test_a_road_blocked_by_anothers_cars():
    rule = R.Rule("block", "Townville", "Up Siding", 8, ("Down Siding",))
    rules = placed((rule, {("TOWNSDG", "S1")}, {("TOWNSDG", "S2")}))
    links = [link("BI1", "377/4"), link("BI2", "377/4"), link("BI3", "377/4", road="S2")]
    assert not R.check(rules, {}, links, lambda *a: "", CARS)                 # 8 cars: not more than 8
    links.append(link("BI4", "377/4"))
    found = R.check(rules, {}, links, lambda *a: "", CARS)
    assert [(m.kind, m.key) for m in found] == [(R.BLOCKED, "BI3")]
    assert "Up Siding has more than 8 cars when this unit comes in or leaves on Monday night" in found[0].why


def test_a_road_is_blocked_only_while_the_other_holds_too_much():
    """(22 Dec 2026) Horsham: No. 3 Down Siding filled at 19:08 and left at 08:06, while No. 2 held 8 cars (more
    than its 6) from 01:10 to 05:25 only: the way onto No. 3 was never needed while it was blocked."""
    rule = R.Rule("block", "Townville", "No 2", 6, ("No 3",))
    rules = placed((rule, {("TOWNSDG", "S2")}, {("TOWNSDG", "S3")}))
    three = link("BI3", "377/4", road="S3", arrived=19 * 3600, left=8 * 3600)
    two = [link(k, "377/4", road="S2", arrived=25 * 3600 - 3000, left=5 * 3600) for k in ("BI1", "BI2")]
    assert not R.check(rules, {}, [three] + two, lambda *a: "", CARS)
    # in after the pair came: blocked as it comes in
    late = link("BI4", "377/4", road="S3", arrived=25 * 3600, left=8 * 3600)
    assert [m.key for m in R.check(rules, {}, [late] + two, lambda *a: "", CARS)] == ["BI4"]
    # out before the pair left: blocked as it leaves
    early = link("BI5", "377/4", road="S3", arrived=19 * 3600, left=4 * 3600)
    assert [m.key for m in R.check(rules, {}, [early] + two, lambda *a: "", CARS)] == ["BI5"]


def test_attaching_where_it_is_not_allowed():
    rules = placed((R.Rule(R.NO_ATTACH, "Townville", ""), {("TOWNSDG", "S1")}, ()))
    planned = diag("BI1", "377/4", [("TOWN", 100, "TOWNSDG", 200, "5A01", []),
                                    ("TOWNSDG", 900, "TOWN", 1000, "5A02", ["BI1", "BI9"])],
                   [(1, "TOWNSDG", ("ATTACH",))])
    arrive = diag("BI2", "377/4", [("TOWN", 100, "TOWNSDG", 200, "5A03", [])])
    leave = diag("BI3", "377/4", [("TOWNSDG", 900, "TOWN", 1000, "5A04", ["BI3", "BI8"])], day=1)
    best = {(0, "BI1"): planned, (0, "BI2"): arrive, (1, "BI3"): leave}
    found = R.check(rules, best, [link("BI2", "377/4", nxt="BI3")], lambda *a: "S1", CARS)
    assert sorted(m.key for m in found) == ["BI1", "BI2"]
    assert all(m.kind == R.NO_ATTACH for m in found)
    assert "berths as 1 and leaves as 2 units" in next(m.why for m in found if m.key == "BI2")


def test_a_12_car_700_where_it_must_not_be_planned():
    rules = placed((R.Rule(R.NO_700, "Townville", "Up Siding"), {("TOWNSDG", "S1")}, ()))
    links = [link("TB1", "700/1"), link("TB2", "700/0")]
    found = R.check(rules, {}, links, lambda *a: "", CARS)
    assert [(m.kind, m.key) for m in found] == [(R.NO_700, "TB1")]
    assert R.summary([("", found)]) == "1 unit breaks a berthing rule (1 12-car 700 not allowed): see the Berthing " \
                                       "rules sheet."


def test_the_next_day_list_lists_broken_rules_and_every_rule_read(plan, tmp_path):
    """BI1 and BI2 (377/4, 4 cars each) berth together in Hove Yard road S3; the rule book says it holds 6."""
    book = docx(tmp_path / "rules.docx", ["HOVE YARD", "Southern", "Berthing Capacity:", "No 3 Sdg:", "06"])
    r = engine.next_day_list([str(plan / "plan.xml")], str(plan), next_day="berths", rule_files=[book])
    wb = openpyxl.load_workbook(r.chart)
    broken = [[c.value for c in row] for row in wb["Berthing rules"].iter_rows(min_row=4)]
    read = [[c.value for c in row] for row in wb["Rules read"].iter_rows(min_row=4)]
    wb.close()
    over = [row for row in broken if row[1] == "Over capacity"]
    assert sorted(row[5] for row in over) == ["BI1", "BI2"] and over[0][4] == "S3"
    assert any(row[0] == "rules.docx: Hove Yard" and row[6] == "HOVEY36 S3" for row in read)
    assert any("break a berthing rule" in w for w in r.warnings)


def test_the_chart_fills_units_that_break_a_rule(plan, tmp_path):
    book = docx(tmp_path / "rules.docx", ["HOVE YARD", "Southern", "Berthing Capacity:", "No 3 Sdg:", "06"])
    r = engine.generate([str(plan / "plan.xml")], out_dir=str(plan), next_day="berths", rule_files=[book],
                        rule_colours=dict(R.RULE_COLOURS))
    wb = openpyxl.load_workbook(r.chart)
    fills = {c.fill.fgColor.rgb[-6:] for ws in wb for row in ws.iter_rows() for c in row
             if c.value and c.fill.fill_type}
    notes = [str(c.value) for ws in wb for row in ws.iter_rows() for c in row if c.value]
    wb.close()
    assert R.RULE_COLOURS[R.OVER] in fills and "Berthing rules broken:" in notes
    assert any("Over capacity – It holds 6 cars and has up to 8 on" in n for n in notes)


# where CET and washing can be done (17 Dec 2026, the owner: only certain roads can do CET, only certain places can
# wash, and some wash on the way into the sidings in a set time)

FACILITY_BOOK = ["SEAVILLE", "Southern", "Rules:", "No 3 CET Road", "Shunt Moves:", "WASH ONLY:", "Up to 9 cars",
                 "20 mins", "10-12 cars", "25 mins", "CET ONLY:", "Up to 4 cars", "18 mins", "Berthing Capacity:",
                 "No 1 Sdg:", "12", "No 3 Sdg:", "12", "Platform 3:", "12", "RIVERTON", "Southern",
                 "Berthing Capacity:", "No 4 Sdg (CET)", "8"]


def test_a_rule_book_gives_cet_roads_and_shunt_times():
    got = R.rules_from_lines(FACILITY_BOOK, "Book")
    said = {(r.what, r.place, r.road, r.times) for r in got if r.what in R.FACILITY_KINDS}
    assert (R.CET_ROAD, "SEAVILLE", "No 3 Sdg", ()) in said             # its capacities' own name for the road
    assert (R.CET_ROAD, "RIVERTON", "No 4 Sdg", ()) in said
    assert (R.WASH_AT, "SEAVILLE", "", ((1, 9, 1200, ""), (10, 12, 1500, ""))) in said
    assert (R.CET_AT, "SEAVILLE", "", ((1, 4, 1080, ""),)) in said
    assert ("cars", "RIVERTON", "No 4 Sdg") in {(r.what, r.place, r.road) for r in got}


def test_a_tpr_table_gives_cet_roads_and_washers():
    items = [("p", ["Townville"]),
             ("t", ["Berthing Facilities", ["Location", "Cars", "Notes"],
                    ["No 2 Siding", "8", "CET facility"],
                    ["No 1 Siding", "8", "Units must have been CET'd before berthing"],
                    ["Reception Road", "12", "Carriage Washing Facilities"]])]
    said = {(r.what, r.road) for r in R.rules_from_tpr_items(items, ["Townville"], "TPR")}
    assert (R.CET_ROAD, "No 2 Siding") in said and (R.WASH_AT, "Reception Road") in said
    assert (R.CET_ROAD, "No 1 Siding") not in said


def test_facilities_say_where_cet_and_washing_can_be_done():
    rs = R.roads_of([("SEA", "1"), ("SEASDG", "S1"), ("SEASDG", "S3"), ("TOWNSDG", "S1")],
                    {"SEA": "Seaville", "SEASDG": "Seaville Sidings", "TOWNSDG": "Townville Sidings"})
    got = R.facilities(R.place_all(R.rules_from_lines(FACILITY_BOOK, "Book"), rs), rs)
    assert got.can_cet("SEASDG", "S3") is True
    assert got.can_cet("SEASDG", "S1") is False                       # another road at a place with a CET road
    assert got.can_cet("TOWNSDG", "S1") is None                       # nothing said: left to the plan, as before
    assert got.can_wash("SEASDG") is True and got.can_wash("TOWNSDG") is False
    assert got.places["SEASDG"] == {"SEA", "SEASDG"}
    assert R.needed(got.wash_times["SEASDG"], 8) == 1200 and R.needed(got.wash_times["SEASDG"], 12) == 1500
    assert R.needed(got.wash_times["SEASDG"], 16) is None
    assert R.needed(((1, 12, 720, "shed to shed"), (1, 12, 1200, "station to shed")), 8, "station to shed") == 1200


def test_stage14_a_note_that_trains_must_be_cet_d_names_no_cet_road():
    """Q-029: Haywards Heath's note says berthed trains must be cleaned, watered and CET'd: what is due there, not a
    CET road."""
    from rstools.berthing import layout as L
    from rstools.berthing import rules as R
    found = [r for r in R.from_layout(L.load_default()) if r.what == R.CET_ROAD]
    assert not any(r.place == "Haywards Heath" for r in found)
    assert any(r.place == "Bognor" and r.road == "Sdg 3" for r in found)                  # (CET notes still count)


def _docx(path, body: bytes):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", body)
    return str(path)


@pytest.mark.parametrize("body", [b"<w:document xmlns:w='x'><w:body><w:p>",
                                  b"<!DOCTYPE d [<!ENTITY a 'b'>]><d>&a;</d>"])
def test_a_damaged_rule_book_is_left_out_with_a_warning(tmp_path, body):
    """A half-saved or unsafe rule book (.docx) ended the berthing chart run with Python's error; it
    is now left out with the usual warning."""
    from rstools.berthing import rules
    path = _docx(tmp_path / "Rule book.docx", body)
    _found, warnings = rules.gather([path], [])
    assert any("Rule book.docx" in w and "could not be read" in w for w in warnings)


def test_a_formation_other_than_those_a_capacity_names_blocks_the_road_it_is_reached_through():
    """(5.0.21, the owner) Horsham No 2 Carriage's '8/4': an 8- or 4-car formation fits; any other (two 5-car units
    coupled) is not over capacity, but blocks Down Siding South, through which it is reached, on that night."""
    rule = R.Rule(R.FORMATION, "Townville", "No 2 Carriage", blocks=("Down Siding South",), sizes=(8, 4))
    rules = placed((rule, {("TOWNSDG", "S1")}, {("TOWNSDG", "S2")}))
    pair = [SimpleNamespace(**{**vars(link(k, "377/6")), "train_in": "5A07"}) for k in ("SL1", "SL2")]
    south = link("BI9", "377/4", road="S2")
    four = [link("BI1", "377/4")]
    assert not R.check(rules, {}, four + [south], lambda *a: "", {"377/4": 4, "377/6": 5}.get)
    found = R.check(rules, {}, pair + [south], lambda *a: "", {"377/4": 4, "377/6": 5}.get)
    assert [(m.kind, m.key) for m in found] == [(R.BLOCKED, "BI9")]
    assert "No 2 Carriage has a formation other than 8 or 4 cars when this unit comes in or leaves on Monday " \
        "night" in found[0].why
    assert not R.check(rules, {}, pair, lambda *a: "", {"377/4": 4, "377/6": 5}.get)   # Down Siding South empty


def test_the_built_in_layout_reads_horsham_and_the_sidings_the_xml_cannot_tell_apart():
    """(5.0.21, the owner) Horsham No 2 Carriage's '8/4' is a formation rule, not 8 cars; Preston Park's two
    12-car sidings, one road in the XML, hold 24 together; Victoria platform 15 holds 12."""
    from rstools.berthing import layout as L
    got = {(r.place, r.road): r for r in R.from_layout(L.load_default()) if r.what in ("cars", R.FORMATION)}
    horsham = got[("Horsham", "No 2 Carriage")]
    assert horsham.what == R.FORMATION and horsham.sizes == (8, 4) and horsham.block_codes == (("HORSMS", "*"),)
    assert got[("Preston Park", "Siding 1 and Siding 2")].cars == 24
    assert ("Preston Park", "Siding 1") not in got
    assert got[("Victoria", "Plat 15")].cars == 12


def test_a_tpr_named_tpr_is_not_called_tpr_twice():
    assert R._tpr_source("C:/x/TPR 2027 V4 SX.pdf") == "TPR 2027 V4 SX"
    assert R._tpr_source("C:/x/Sussex 2027.pdf") == "TPR Sussex 2027"


def test_phase4_a_long_note_read_back_from_a_chart_is_still_a_rule(tmp_path):
    """The app writes a long note across the day columns, and once read back the rules did not see it."""
    from rstools.berthing import layout, writer
    say = "NO ATTACHING OR DETACHING ALLOWED IN THIS SIDING AT ANY TIME"
    lay = layout.Layout("", "Cover", [], [layout.GridSheet("Hove Yard", preface=[("TIPLOC HOVEY36", "")], blocks=[
        layout.Block("Siding 3", "12", notes={1: (say, "")})])])

    def said(chart):
        return sorted((r.what, r.road) for r in R.from_layout(chart))
    path = str(tmp_path / "chart.xlsx")
    writer.write(lay, path)
    back = layout.read_chart(path)
    assert not back.sheets[0].blocks[0].notes and say in back.sheets[0].blocks[0].data_notes.values()
    assert said(lay) and said(back) == said(lay)
