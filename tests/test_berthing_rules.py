"""Berthing rules (rstools.berthing.rules): read from a rule book, a TPR's tables and the chart's own notes, matched to
the XML's platforms and roads, and the checks for attaching where it is not allowed, over capacity, blocked roads
and 12-car Class 700s (made-up rules and synthetic Attune XML only)."""
import os
import sys
import zipfile
from types import SimpleNamespace

import openpyxl

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.berthing import engine, rules as R  # noqa: E402
from rstools.berthing.xmlread import Move, UnitDiagram  # noqa: E402
from test_nextday import plan  # noqa: E402,F401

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


def link(key, fleet, road="S1", day=0, nxt="", next_day=1):
    return SimpleNamespace(day=day, key=key, fleet=fleet, loc="TOWNSDG", road=road, next_day=next_day,
                           next_key=nxt, train_in="5A01", train_out="5A02")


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


def test_a_road_blocked_by_anothers_cars():
    rule = R.Rule("block", "Townville", "Up Siding", 8, ("Down Siding",))
    rules = placed((rule, {("TOWNSDG", "S1")}, {("TOWNSDG", "S2")}))
    links = [link("BI1", "377/4"), link("BI2", "377/4"), link("BI3", "377/4", road="S2")]
    assert not R.check(rules, {}, links, lambda *a: "", CARS)                 # 8 cars: not more than 8
    links.append(link("BI4", "377/4"))
    found = R.check(rules, {}, links, lambda *a: "", CARS)
    assert [(m.kind, m.key) for m in found] == [(R.BLOCKED, "BI3")]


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


def test_the_next_day_list_lists_broken_rules_and_every_rule_read(plan, tmp_path):  # noqa: F811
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


def test_the_chart_fills_units_that_break_a_rule(plan, tmp_path):  # noqa: F811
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
