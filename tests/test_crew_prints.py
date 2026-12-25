"""TRENT crew diagram prints saved as Word: made-up prints in the two layouts (SNGX drivers and on-board staff,
TLGN drivers), with the line-by-line shifts of the real ones (no real print is used)."""
import datetime
import os
import sys
import zipfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.crew import prints

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


def docx(path, lines):
    """A Word file with one paragraph per line, its tabs as Word's own tab elements."""
    def para(text):
        runs = "".join("<w:r><w:tab/></w:r>" if part == "\t" else
                       f'<w:r><w:t xml:space="preserve">{part}</w:t></w:r>'
                       for part in _pieces(text))
        return f"<w:p>{runs}</w:p>"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/content-types"/>')
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document xmlns:w="{W}"><w:body>'
                   + "".join(para(t) for t in lines) + "</w:body></w:document>")
    return str(path)


def _pieces(text):
    out, word = [], ""
    for ch in text:
        if ch == "\t":
            if word:
                out.append(word)
            out.append("\t")
            word = ""
        else:
            word += ch
    return out + ([word] if word else [])


def row(at, *cells):
    """A line whose first cell is in column `at` (the number of tabs before it), then one cell a column."""
    return "\t" * at + "\t".join(cells)


SNGX_HEAD = [row(9, "Turn No", "Loco/", "Acti", "Train Working", "Train", "Cross", "Stop", "Days"),
             row(10, "Unit", "vity", "Arr", "Dep", "Id", "Refs", "Code"), "-" * 60]
# a driver's turn in two versions; the On line sits four columns further left than the others, as in real prints
SNGX = SNGX_HEAD + [
    row(9, "LTP  TVD2    7"), row(10, "DVR"),
    row(9, "On", "03.17", "", "", "ALLOCATED DUTY"),
    row(13, "Off", "11.17", "", "TAXI", "Townville", "", "03.29", "", "", "", "", "FO"),
    row(13, "Hrs", "8:00", "", "", "Otherton", "03.44"),
    row(15, "377", "PP", "Otherton Sdg", "", "(05+32)", "5P03"),
    row(13, "Days", "FO", "377", "", "Otherton", "05+34", "05.39", "1P03", "QL", "OBS"),
    row(13, "From", "18/12/2026", "", "RA", "Townville", "06.54½"),
    row(13, "To", "14/05/2027", "", "PNB", "(07.04 - 07.34)"),
    row(15, "387", "PASS", "Townville", "", "23.50", "2K12", "", "", "", "SX"),
    row(17, "Bigcity", "00.08"),
    row(20, "FO"),
    row(13, "SHUNTING AS REQUIRED"),
    row(7, "Routes", "BBR010 BLI020 VTB100"),
    row(9, "LTP  TVD2    7"), row(10, "DVR"),
    row(13, "On", "03.20", "", "TAXI", "Townville", "", "03.29"),
    row(9, "Off", "11.17"),
    row(13, "Days", "SX"),
    row(13, "From", "14/12/2026"),
    row(13, "To", "13/05/2027"),
    row(7, "Routes", "BBR010"),
    row(9, "LTP  TVD    90"), row(10, "DVR"),                   # a spare turn: no work, its days repeated
    row(9, "On", "08.30", "", "", "Route Refresh"), row(9, "Off", "17.15"), row(13, "Hrs", "8:45", "", "", "", "",
                                                                                "", "SX"),
    row(13, "Days", "SX"), row(7, "Routes", "BBR010"),
    row(9, "LTP  TVD    12"), row(10, "DVR"),
    row(13, "On", "06.00"), row(13, "Off", "14.00", "377", "", "Townville", "", "06.30", "1A01"),
    row(17, "Bigcity", "07.10"),
    row(13, "Days", "SO"), row(7, "Routes", "BBR010"),
]
# a turn that brings 1A01 of tests/test_robust.py's plan into Victoria and takes 1B01 out: two relief points
RELIEF = SNGX_HEAD + [
    row(9, "LTP  BTN    12"), row(10, "DVR"), row(13, "On", "06.40"),
    row(13, "Off", "09.20", "377", "", "Brighton", "", "07.00", "1A01"), row(17, "Victoria", "08.00"),
    row(15, "377", "", "Victoria", "", "08.05", "1B01"), row(17, "Brighton", "09.05"),
    row(13, "Days", "SX"), row(13, "From", "14/12/2026"), row(13, "To", "13/05/2027"), row(7, "Routes", "BBR010"),
]
TLGN_HEAD = ["-" * 60, row(12, "Turn No", "Activity", "Working", "Arr", "Dep", "Train", "Route", "Units", "Refs",
                           "PIDS", "Traction"), "-" * 60]
TLGN = TLGN_HEAD + [
    row(8, "LTP  ABD    1"), row(9, "DVR"),
    row(13, "On", "03.09", "TAXI", "Hillford", "", "03.24"),
    row(13, "Off", "11.31", "", "Dale", "04.54"),
    row(8, "Hrs", "8:22"),
    row(15, "PP", "Dale DS", "", "05+45", "5Y76", "", "434", "", "", "700"),
    row(13, "Days", "SX", "IMM", "Dale", "05+47", "(05.52)"),
    row(8, "From", "14/12/2026"),
    row(13, "To", "14/05/2027", "MOB", "Dale DS", "", "06+15", "5Y78", "", "435", "", "", "700"),
    row(13, "Miles", "64.7", "", "Dale", "06+17", "06.22", "9Y78", "Catf", "435", "", "968260"),
    row(20, "Swan"),
    row(16, "Bigcity", "07.28½", "07.29½", "9Y78", "", "435", "", "968260"),
    row(12, "RELD", "by PED 704 at 07.45"),
    row(15, "PNB", "(08.00 - 08.30)"),
    row(12, "REL", "PED 704 at 08.57½"),
    row(16, "Bigcity", "(08.57½)", "08.59", "9Y17", "", "435", "", "930970", "700"),
    row(15, "PASS", "Dale", "", "10.38", "2R24", "", "", "SE"),
    row(16, "Hillford", "11.22"),
    row(11, "(SAME)"),
    row(7, "Routes", "TL001 TL002"),
]


def test_an_sngx_print_reads_every_version_and_line(tmp_path):
    p = prints.read_print(docx(tmp_path / "sngx.docx", SNGX))
    assert p.kind == "SNGX" and not p.odd
    assert len(p.versions) == 4 and p.turns() == [("TVD", "12"), ("TVD", "7"), ("TVD", "90")]
    assert p.depots() == ["TVD"] and p.versions[2].notes == ["Route Refresh"] and not p.versions[2].steps
    v = p.versions[0]
    assert (v.plan, v.depot, v.link, v.turn, v.grade, v.days) == ("LTP", "TVD", "2", "7", "DVR", "FO")
    assert (v.on, v.off, v.hours) == (3 * 3600 + 17 * 60, 11 * 3600 + 17 * 60, 480)
    assert (v.start.isoformat(), v.end.isoformat()) == ("2026-12-18", "2027-05-14")
    assert v.notes == ["ALLOCATED DUTY", "SHUNTING AS REQUIRED"] and v.routes == ["BBR010", "BLI020", "VTB100"]
    taxi, walk, prep, work, ra, pas, end = v.steps
    assert (taxi.act, taxi.place, taxi.dep.secs, taxi.days) == ("TAXI", "Townville", 3 * 3600 + 29 * 60, "FO")
    assert (prep.unit, prep.act, prep.place, prep.train, prep.dep.ecs) == ("377", "PP", "Otherton Sdg", "5P03", True)
    assert (work.arr.secs, work.dep.secs, work.train, work.extra) == (5 * 3600 + 34 * 60, 5 * 3600 + 39 * 60,
                                                                      "1P03", ((4, "QL"), (5, "OBS")))
    assert ra.arr.secs == 6 * 3600 + 54 * 60 + 30                                      # a half minute
    assert [(b.kind, b.start, b.end) for b in v.breaks] == [("PNB", 7 * 3600 + 4 * 60, 7 * 3600 + 34 * 60)]
    assert (pas.act, pas.days, end.place, end.arr.secs, end.days) == ("PASS", "SX", "Bigcity", 24 * 3600 + 8 * 60,
                                                                     "FO")   # past midnight; a day code alone
    second = p.versions[1]
    assert (second.days, second.on, second.off, second.link) == ("SX", 3 * 3600 + 20 * 60, 11 * 3600 + 17 * 60, "2")
    third = p.versions[3]
    assert [(s.place, s.train) for s in third.steps] == [("Townville", "1A01"), ("Bigcity", "")]


def test_a_tlgn_print_reads_units_routes_miles_and_reliefs(tmp_path):
    p = prints.read_print(docx(tmp_path / "tlgn.docx", TLGN))
    assert p.kind == "TLGN" and not p.odd
    v, = p.versions
    assert (v.depot, v.link, v.turn, v.miles, v.hours, v.days) == ("ABD", "", "1", 64.7, 502, "SX")
    by_train = {s.train: s for s in v.steps if s.train}
    assert (by_train["5Y76"].act, by_train["5Y76"].diagram, by_train["5Y76"].unit) == ("PP", "434", "700")
    first_9y78 = next(s for s in v.steps if s.train == "9Y78")
    assert first_9y78.route == "Catf Swan"                                # the route's second line joined
    assert [(r.kind, r.depot, r.turn, r.at) for r in v.reliefs] == [
        ("relieved", "PED", "704", 7 * 3600 + 45 * 60), ("relieves", "PED", "704", 8 * 3600 + 57 * 60 + 30)]
    assert [b.kind for b in v.breaks] == ["PNB"] and v.notes == ["(SAME)"]
    assert next(s for s in v.steps if s.act == "PASS").refs == "SE"
    assert next(s for s in v.steps if s.train == "9Y17").extra == ((7, "930970"),)    # PIDS kept as it is


def test_times_past_midnight_and_the_day_codes():
    assert prints.time_of("23.59").secs == 86340 and prints.time_of("(05+45)").ecs
    assert prints.time_of("(05.45") is None and prints.time_of("30.00") is None and prints.time_of("05.60") is None
    assert all(prints.is_day_code(c) for c in ("FO", "FSX", "TWThO", "SX", "Su", "MO"))
    assert not any(prints.is_day_code(c) for c in ("MOB", "TC", "PP", "S", "SHUNTING"))


def test_a_file_that_is_not_a_print_is_refused_in_plain_words(tmp_path):
    with pytest.raises(prints.PrintError, match="not a TRENT crew print"):
        prints.read_print(docx(tmp_path / "letter.docx", ["Dear planner", "Nothing here"]))
    (tmp_path / "bad.docx").write_bytes(b"not a zip")
    with pytest.raises(prints.PrintError, match="not a Word file"):
        prints.read_print(str(tmp_path / "bad.docx"))


def test_relief_points_are_where_a_worked_train_changes_hands(tmp_path):
    from rstools.crew import reliefs
    p = prints.read_print(docx(tmp_path / "tlgn.docx", TLGN))
    pts = {r.place: (r.joins, r.leaves) for r in reliefs.relief_points(p.versions)}
    # 9Y78 is taken over at Dale and handed over at Bigcity (passing Bigcity on the way is not a relief), 9Y17
    # taken over at Bigcity; the passenger trip on 2R24 and the taxi are no train worked
    assert pts == {"Dale DS": (2, 0), "Dale": (1, 2), "Bigcity": (1, 1)}


def test_print_places_are_linked_to_tiplocs_by_headcode_and_time(tmp_path):
    from rstools.crew import reliefs
    p = prints.read_print(docx(tmp_path / "tlgn.docx", TLGN))
    h = 3600
    calls = {("9Y78", 6 * h + 22 * 60): {"DALE"}, ("9Y78", 7 * h + 28 * 60 + 30): {"BIGCTY"},
             ("9Y17", 8 * h + 59 * 60): {"BIGCTY"}, ("5Y78", 6 * h + 15 * 60): {"DALEDS"}}
    linked = reliefs.link_places(p.versions, calls)
    assert linked["Dale"].tiploc == "DALE" and linked["Bigcity"].tiploc == "BIGCTY"
    assert linked["Bigcity"].votes == 2                                  # an arrival is the train it came on
    found, total = reliefs.found_share(p.versions, calls)
    assert 0 < found < total


# ----------------------------------------------------------------------------------------- compendiums
def compendium_docx(path, parts):
    """A made-up compendium: ('h', heading) | ('p', paragraph) | ('t', [[cell, ...], ...])."""
    body = []
    for kind, what in parts:
        if kind == "h":
            body.append(f'<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>{what}</w:t></w:r></w:p>')
        elif kind == "p":
            body.append(f"<w:p><w:r><w:t>{what}</w:t></w:r></w:p>")
        else:
            rows = "".join("<w:tr>" + "".join(
                "<w:tc>" + "".join(f"<w:p><w:r><w:t>{x}</w:t></w:r></w:p>" for x in c.split("\n")) + "</w:tc>"
                for c in r) + "</w:tr>" for r in what)
            body.append(f"<w:tbl>{rows}</w:tbl>")
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/content-types"/>')
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document xmlns:w="{W}"><w:body>{"".join(body)}'
                   "</w:body></w:document>")
    return str(path)


BOOK = [("h", "Full Berth Locations"), ("p", "Trains berthed overnight here must be fully berthed:"),
        ("p", "Townville Down Siding South"), ("p", "Otherton Yard"),
        ("h", "Trains Prepped by Depot Staff"), ("p", "The following are prepped by depot staff:"),
        ("p", "Class 377 &amp; 387 at Townville Depot"),
        ("h", "Sidings Signed by Association"), ("t", [["As part of route knowledge these sidings count:\nOtherton "
                                                        "Up Sidings\nBigcity Carriage Sidings"]]),
        ("h", "Restricted Waiting Locations"), ("p", "Bigcity – 15 mins***"), ("p", "Otherton – 10 mins (after 20:00)"),
        ("p", "***- If passing Taxi to be provided."),
        ("h", "Relief on Buffer Stops"), ("p", "Relief on the buffer stops is not allowed to make a PNB."),
        ("h", "Berthing of Trains – Made-up Routes"), ("p", "Trains must not be berthed on running lines except:"),
        ("t", [["Place", "Line(s)"], ["Townville", "Platform 2 classes 171 &amp; 377 only"],
               ["Otherton", "Up Loop (Platform 1)"]]),
        ("t", [["Place", "Line(s)"], ["Bigcity", "Platform 3 (class 377 only)"]]),
        ("h", "Prep, Disposal and Change Ends Allowances"),
        ("t", [["Traction", "Formation", "Preps", "", "B", "PC", "TC", "Change Ends"],
               ["", "", "PB", "PP", "", "", "", ""],
               ["Class 377", "4 Car", "15", "15", "1", "2", "1", "4"], ["", "8 Car", "18", "18*", "1", "2", "1", "5"]]),
        ("h", "Attach and Detach Allowances"), ("t", [["Traction", "Passenger", "Empty"], ["377", "4", "3"]]),
        ("h", "Walking Times"), ("t", [["Locations", "Walking Allowance"], ["Townville"], ["Platforms", "Room", "5"],
                                       ["Room", "Townville Depot", "12"]])]


def test_a_compendium_gives_each_rule_list(tmp_path):
    from rstools.crew import compendium as C
    got = C.read(compendium_docx(tmp_path / "book.docx", BOOK))
    rows = {k: [tuple(v for c, v in r.items() if c not in ("Operator", "Source")) for r in rs]
            for k, rs in got.items()}
    assert rows["full_berth"] == [("Townville Down Siding South",), ("Otherton Yard",)]
    assert rows["depot_prep"] == [("Townville Depot", "377 387")]
    assert rows["by_association"] == [("Otherton Up Sidings",), ("Bigcity Carriage Sidings",)]
    assert rows["restricted_waiting"] == [("Bigcity", "15", "If passing Taxi to be provided."),
                                          ("Otherton", "10", "after 20:00")]
    assert rows["buffer_relief"] == [("Relief on the buffer stops is not allowed to make a PNB.",)]
    assert rows["running_lines"] == [("Townville", "Platform 2", "171 377"), ("Otherton", "Up Loop (Platform 1)", "")]
    assert rows["immobilised"] == [("Bigcity", "Platform 3", "377")]
    assert rows["prep"] == [("377", "4", "15", "15", "1", "2", "1", "4"), ("377", "8", "18", "18", "1", "2", "1", "5")]
    assert rows["attach_detach"] == [("377", "4", "3")]
    assert rows["walking"] == [("Townville Platforms", "Townville Room", "5"),
                               ("Townville Room", "Townville Depot", "12")]
    assert all(r["Source"] == "book.docx" for rs in got.values() for r in rs)


def test_a_route_codes_compendium_gives_the_codes_and_what_keeps_them_up(tmp_path):
    from rstools.crew import compendium as C
    got = C.read(compendium_docx(tmp_path / "routes.docx", [
        ("h", "Code Order"), ("t", [["Code", "Description"], ["ABC101", "Townville to Otherton"],
                                    ["ABC102", "Otherton  to Bigcity"], ["Note", "not a code"]]),
        ("h", "Alphabetical Order"), ("t", [["Code", "Description"], ["ABC102", "Otherton to Bigcity"]]),
        ("h", "Routes Signed Collectively"), ("p", "These are signed as one:"),
        ("t", [["Code with no or limited instances:", "Can be maintained using:"],
               ["ABC1011", "Townville sidings", "ABC101", "Townville to Otherton"],
               ["ABC1012", "Townville depot", ""],                       # (the right cell merged down)
               ["ABC2011", "Bigcity shunt signal", "Any one of these codes keeps up the others"],
               ["ABC2012", "Bigcity bay", ""]])]))
    assert [(r["Code"], r["Route"]) for r in got["route_codes"]] == [("ABC101", "Townville to Otherton"),
                                                                     ("ABC102", "Otherton to Bigcity")]
    assert [(r["Code"], r["Kept up with"], r["Kept up with route"]) for r in got["route_upkeep"]] == [
        ("ABC1011", "ABC101", "Townville to Otherton"), ("ABC1012", "ABC101", "Townville to Otherton"),
        ("ABC2011", "", "Any one of these codes keeps up the others"),
        ("ABC2012", "", "Any one of these codes keeps up the others")]


def test_compendium_lists_are_kept_in_the_data_folder_and_read_again(tmp_path):
    from rstools.crew import compendium as C
    where = str(tmp_path / "crew_rules")
    kept, errors = C.add([compendium_docx(tmp_path / "book.docx", BOOK),
                          compendium_docx(tmp_path / "walks.docx", BOOK[-2:])], where)
    assert not errors and kept["walking"] == 2                                     # the same walks given twice
    lists = C.load(where)
    assert lists["full_berth"][0]["Place"] == "Townville Down Siding South" and lists["taxi"] == []
    _kept, errors = C.add([docx(tmp_path / "letter.docx", ["Dear planner"])], where)
    assert "none of a crew diagram compendium's headings" in errors[0]
    assert C.load(where)["full_berth"]                                             # nothing read: the lists kept


def test_compendium_rules_mark_units_on_the_berthing_chart():
    from rstools.berthing import rules as R
    lists = {"running_lines": [{"Place": "Townville", "Lines": "Platform 2", "Classes": "171 377", "Source": "B"}],
             "full_berth": [{"Place": "Townville Down Siding South", "Source": "B"}],
             "depot_prep": [{"Depot": "Townville Depot", "Classes": "377", "Source": "B"}],
             "by_association": [{"Siding": "Otherton Up Sidings", "Source": "B"}]}
    made = R.from_crew_rules(lists)
    assert [(r.what, r.place, r.road, r.classes) for r in made] == [
        (R.CLASS_ONLY, "Townville", "Platform 2", ("171", "377")), (R.FULL_BERTH, "Townville", "Down Siding South", ()),
        (R.BY_ASSOCIATION, "Otherton", "Up Sidings", ()), (R.DEPOT_PREP, "Townville", "Depot", ("377",))]
    placed = [R.Placed(made[0], {("TOWN", "2")}), R.Placed(made[1], {("TOWN", "DSS")}),
              R.Placed(made[3], {("TOWN", "D")})]
    from types import SimpleNamespace as N

    def link(key, fleet, road):
        return N(day=0, key=key, fleet=fleet, loc="TOWN", road=road, next_day=1, next_key="", train_in="5A01",
                 train_out="5A02", arrived=72000, left=21600)
    links = [link("BI1", "377/4", "2"), link("BI2", "387/1", "2"), link("BI3", "377/4", "DSS"),
             link("BI4", "387/1", "D"), link("BI5", "377/4", "D")]
    found = R.check(placed, {}, links, lambda *a: "", lambda f: 4)
    assert sorted((m.kind, m.key) for m in found) == [(R.CLASS_ONLY, "BI2"), (R.DEPOT_PREP, "BI5"),
                                                      (R.FULL_BERTH, "BI3")]
    assert R.summary([("", found)]) == ("1 unit breaks a berthing rule (1 class not allowed to berth here): see the "
                                        "Berthing rules sheet. Notes from the crew compendium: 1 full berth location, "
                                        "1 prepped by depot staff (on the Berthing rules sheet).")
    checker = R.Checker(placed, [], lambda f: 4)
    assert checker.shown(R.OVER) and checker.shown(R.FULL_BERTH) and not checker.shown(R.BY_ASSOCIATION)


# ----------------------------------------------------------------------------------------- the Stats Pack check
def allowance_xml(path, attach_at="11:03:00", turn_at="12:04:00"):
    """BI7 (377/4) comes into Brighton on 1A01, is attached to and leaves on 1A02 with BI8, and turns round at
    Victoria onto 2B01 (Clapham Junction is 1A02's last call and 2B01's first: a reversal)."""
    def train(hc, key, calls):
        legs = "".join(f'<leg origin="{a}" dep="{d}" dest="{b}" arr="{r}"/>'
                       for (a, d), (b, r) in zip(calls, calls[1:]))
        return f'<train id="{hc}" trainKey="{key}" daysRun="YYYYYYY" planType="L">{legs}</train>'

    def move(i, o, d, t, a, hc, key, coupled=()):
        cp = "".join(f'<coupled position="{p}"><diagram id="{n}"/><depot id="BI"/></coupled>'
                     for p, n in enumerate(coupled, 1))
        return (f'<diagMovement legno="{i}"><journey origin="{o}" dep="{d}" dest="{t}" arr="{a}">'
                f'<activity trainid="{hc}" trainKey="{key}"></activity>{cp}</journey></diagMovement>')
    trains = [train("1A01", "1", [("VIC", "10:00:00"), ("CLPHMJC", "10:10:00"), ("BRGHTN", "11:00:00")]),
              train("1A02", "2", [("BRGHTN", attach_at), ("CLPHMJC", "11:50:00"), ("VIC", "12:00:00")]),
              train("2B01", "3", [("VIC", turn_at), ("CLPHMJC", "12:14:00"), ("BRGHTN", "13:00:00")])]
    body = (move(1, "VIC", "10:00:00", "BRGHTN", "11:00:00", "1A01", "1") +
            '<diagStatic legno="2" loc="BRGHTN" time="11:01:00"><activity id="ATTACH"/></diagStatic>' +
            move(3, "BRGHTN", attach_at, "VIC", "12:00:00", "1A02", "2", (7, 8)) +
            move(4, "VIC", turn_at, "BRGHTN", "13:00:00", "2B01", "3", (7, 8)))
    with open(path, "w", encoding="utf-8") as f:
        f.write('<diagramExchange plantype="L" startdate="2026-12-13" enddate="2027-05-15" '
                f'xmlns="http://www.tracsis.com/TTVP_Interface"><trainList>{"".join(trains)}</trainList>'
                '<diagramList><unitDiagramList><unitDiagram id="7" type="L" daysrun="YYYYYNN"><depot id="BI"/>'
                f'<res id="377/4"/><details>{body}</details></unitDiagram></unitDiagramList></diagramList>'
                '</diagramExchange>')
    return str(path)


LISTS = {"attach_detach": [{"Traction": "377", "Passenger": "4", "Empty": "3"}],
         "prep": [{"Traction": "377", "Cars": "4", "Change ends": "4"}, {"Traction": "377", "Cars": "8",
                                                                          "Change ends": "5"}]}


def test_attach_and_change_ends_times_shorter_than_the_allowances(tmp_path):
    from rstools.statspack import allowances as A
    short = A.check(allowance_xml(tmp_path / "a.xml"), range(7), LISTS, lambda fleet: 4)
    assert [(s.what, s.place, s.train_in, s.train_out, s.secs // 60, s.allowed, s.cars, s.days) for s in short] == [
        ("Attach", "BRGHTN", "1A01", "1A02", 3, 4, 0, (0, 1, 2, 3, 4)),
        ("Change ends", "VIC", "1A02", "2B01", 4, 5, 8, (0, 1, 2, 3, 4))]          # two 4-car units: 8 cars
    assert not A.check(allowance_xml(tmp_path / "b.xml", "11:04:00", "12:05:00"), range(7), LISTS, lambda f: 4)
    assert not A.check(str(tmp_path / "a.xml"), [5, 6], LISTS, lambda f: 4)          # not on Saturday or Sunday
    assert not A.check(str(tmp_path / "a.xml"), range(7), {}, lambda f: 4)           # no compendium read


def test_the_crew_rules_command_reads_a_compendium_into_the_data_folder(tmp_path, monkeypatch, capsys):
    import TrainPlanningTools as T
    from rstools.crew import compendium as C
    where = str(tmp_path / "crew_rules")
    monkeypatch.setattr(C, "folder", lambda w=None: w or where)
    T.crew_rules_cli([compendium_docx(tmp_path / "book.docx", BOOK)])
    assert "Full berth locations: 2" in capsys.readouterr().out
    assert os.path.exists(os.path.join(where, "full_berth.csv"))
    T.crew_rules_cli([])
    said = capsys.readouterr().out
    assert "Full berth locations: 2" in said and "Taxi times in minutes: not read" in said and "not read" in said
    with pytest.raises(SystemExit):
        T.crew_rules_cli([str(tmp_path / "missing.docx")])


def test_relief_points_are_kept_as_a_list_with_the_planners_own_rows(tmp_path):
    from rstools.crew import compendium as C
    from rstools.crew import reliefs
    where = str(tmp_path / "crew_rules")
    xml = allowance_xml(tmp_path / "plan.xml")
    rows, work, turns, said = reliefs.read_prints([docx(tmp_path / "tlgn.docx", TLGN)], [xml])
    assert [(t["Print"], t["Depot"], t["Turn"], len(t["Fingerprint"])) for t in turns] == [("TLGN DVR", "ABD", "1",
                                                                                            16)]
    assert turns[0]["Routes"] == "TL001 TL002"                  # (the route codes the turn signs)
    assert said.startswith("3 relief points from 1 turn;") and "linked to the XML's places" in said
    assert [(r["Place"], r["Joins"], r["Leaves"], r["Depots"]) for r in rows] == [
        ("Dale", "1", "2", "ABD"), ("Bigcity", "1", "1", "ABD"), ("Dale DS", "2", "0", "ABD")]
    assert rows[0]["Source"] == "Crew prints (TLGN DVR): tlgn.docx"       # (the print: its layout and grade)
    C.save({"relief_points": [{"Place": "Mine", "TIPLOC": "MINE", "Source": "added by me"},
                              {"Place": "Gone", "Source": "Crew prints (TLGN): old.docx"},
                              {"Place": "Kept", "Source": "Crew prints (SNGX): sngx.docx"}]}, where)
    kept = reliefs.keep("relief_points", rows, where)
    assert [r["Place"] for r in kept] == ["Dale", "Bigcity", "Dale DS", "Mine", "Kept"]
    assert next(r for r in C.load(where)["relief_points"] if r["Place"] == "Mine")["TIPLOC"] == "MINE"


def _hm(secs):
    return None if secs is None else f"{secs // 3600:02d}:{secs % 3600 // 60:02d}"


def test_crw1_a_bracketed_time_does_not_move_the_turns_later_times_on_a_day(tmp_path):
    """CRW-1: a bracketed time is for information (when the unit next leaves, tomorrow's train a crew prepares);
    the crew's own times carried on from it, so a 10:40 train showed as joined at 34:40."""
    from rstools.crew import reliefs
    tlgn = TLGN_HEAD + [
        row(8, "LTP  ABD    2"), row(9, "DVR"),
        row(13, "On", "04.14", "TAXI", "Hillford", "", "04.26"),
        row(13, "Off", "12.14", "", "Dale", "04.41"),
        row(13, "Days", "SX", "", "Dale", "08.56", "09+25", "5J79"),
        row(15, "BRTS", "Dale DS", "09+55", "(17+28)"),                 # the unit next leaves at 17:28
        row(15, "PNB", "(09.58 - 10.28)"),
        row(16, "Dale", "(10.30)", "10.40", "9O33"),
        row(16, "Hillford", "11.50"),
    ]
    path = docx(tmp_path / "tlgn.docx", tlgn)
    v, = prints.read_print(path).versions
    assert [(s.place, _hm(s.arr and s.arr.secs), _hm(s.dep and s.dep.secs)) for s in v.steps[2:]] == [
        ("Dale", "08:56", "09:25"), ("Dale DS", "09:55", "17:28"), ("Dale", "10:30", "10:40"),
        ("Hillford", "11:50", None)]
    assert [(b.kind, _hm(b.start), _hm(b.end)) for b in v.breaks] == [("PNB", "09:58", "10:28")]
    work = reliefs.read_prints([path])[1]
    assert [(w["Train"], w["Joins at"], w["Leaves at"], w["Break before"]) for w in work] == [
        ("5J79", "09:25", "09:55", ""), ("9O33", "10:40", "11:50", "PNB 30")]
    sngx = SNGX_HEAD + [
        row(9, "LTP  TVD2   69"), row(10, "DVR"),
        row(13, "On", "19.02", "377", "PC", "Otherton", "", "20+15", "5B52"),
        row(13, "Off", "02.36", "", "APTC", "Otherton Sdg", "20+25"),
        row(13, "Days", "FO", "377", "PPTC", "Otherton Sdg", "", "(07+29)", "5B14"),    # tomorrow's train
        row(15, "377", "PC", "Otherton", "", "21+59", "5B61"),
        row(16, "TC", "Otherton Sdg", "22+10"),
        row(16, "TAXI", "Otherton", "", "02.21"),
        row(17, "Townville", "(02.34)", "02.36"),
    ]
    v, = prints.read_print(docx(tmp_path / "sngx.docx", sngx)).versions
    assert [_hm(t.secs) for s in v.steps for t in (s.arr, s.dep) if t] == [
        "20:15", "20:25", "31:29", "21:59", "22:10", "26:21", "26:34", "26:36"]     # a bracketed time still follows
    assert _hm(v.off) == "26:36"                                                    # the time before it past midnight


def test_crw2_a_grade_sharing_its_line_with_the_turns_first_work(tmp_path):
    """CRW-2: the grade (DVR, OBS) can share its line with the first line of work, a note or a relief. The work
    was lost (SNGX) and the version had no grade, so it was never compared with the turn's other versions."""
    from rstools.crew import reliefs, turnsplits
    sngx = SNGX_HEAD + [
        row(9, "LTP  TVD1    7"),
        row(14, "DVR", "377", "PC", "Townville", "", "09.50", "1L20"),             # the grade, then work
        row(13, "On", "09.16", "377", "", "Otherton", "10.50", "11.06", "1L25"),
        row(13, "Off", "15.16", "", "TC", "Townville", "12.02"),
        row(13, "Days", "SX"), row(13, "From", "14/12/2026"), row(13, "To", "14/05/2027"),
        row(9, "LTP  TVD1    7"), row(10, "DVR"),                                  # the grade on a line of its own
        row(13, "On", "09.16", "377", "PC", "Townville", "", "09.50", "1L20"),
        row(13, "Off", "15.16", "377", "", "Otherton", "10.50", "11.06", "1L25"),
        row(13, "Days", "SO", "", "TC", "Townville", "12.02"), row(13, "From", "19/12/2026"),
        row(13, "To", "15/05/2027"),
        row(9, "LTP  TVD1    8"),
        row(16, "ASST", "Townville", "", "09.50", "1L20"),            # ASST in the activity column is work, no grade
        row(13, "On", "09.16", "", "", "Otherton", "10.50"), row(13, "Off", "15.16"), row(13, "Days", "SX"),
        row(9, "LTP  TVD1    9"), row(10, "OBS", "", "ALLOCATED DUTY"),            # the grade, then a note
        row(13, "On", "09.16"), row(13, "Off", "15.16"), row(13, "Days", "SX"),
    ]
    path = docx(tmp_path / "sngx.docx", sngx)
    p = prints.read_print(path)
    sx, so, asst, note = p.versions
    assert not p.odd and (sx.grade, so.grade, asst.grade, note.grade) == ("DVR", "DVR", "", "OBS")
    assert [w[0] for w in reliefs.worked(sx)] == [w[0] for w in reliefs.worked(so)] == ["1L20", "1L25"]
    assert not sx.notes and sx.steps[0] == so.steps[0] and sx.steps[0].unit == "377"
    assert (asst.steps[0].act, asst.steps[0].train) == ("ASST", "1L20") and note.notes == ["ALLOCATED DUTY"]
    turns = reliefs.read_prints([path])[2]
    assert [t["Print"] for t in turns] == ["SNGX DVR", "SNGX DVR", "SNGX", "SNGX OBS"]
    assert len(turnsplits.find(turns).turns) == 1                   # TVD 7's two versions are compared
    tlgn = TLGN_HEAD + [
        row(8, "LTP  ABD    1"),
        row(14, "DVR", "PASS", "Hillford", "", "05.30", "2W08"),
        row(13, "On", "05.11", "", "Dale", "06.16"),
        row(8, "Off", "13.32"), row(8, "Days", "SX"),
        row(8, "LTP  ABD    2"),
        row(11, "DVR", "REL", "PED 704 at 08.57"),                                  # the grade, then a relief
        row(13, "On", "08.40", "", "Bigcity", "", "08.59", "9Y17"),
        row(13, "Off", "13.32", "", "Dale", "09.40"), row(8, "Days", "SX"),
    ]
    p = prints.read_print(docx(tmp_path / "tlgn.docx", tlgn))
    one, two = p.versions
    assert not p.odd and (one.grade, two.grade) == ("DVR", "DVR")
    assert (one.steps[0].act, one.steps[0].place, one.steps[0].train, one.steps[0].extra) == (
        "PASS", "Hillford", "2W08", ())
    assert [(r.kind, r.depot, r.turn) for r in two.reliefs] == [("relieves", "PED", "704")]


def test_crw4_reading_one_print_keeps_the_other_prints_rows(tmp_path):
    """CRW-4: the drivers' and the on-board staff's prints are both SNGX; reading one on its own took the other's
    rows out of the crew lists."""
    from rstools.crew import compendium as C
    from rstools.crew import reliefs
    where = str(tmp_path / "crew_rules")

    def turn(depot_turn, grade, train):
        return SNGX_HEAD + [row(9, f"LTP  {depot_turn}"), row(10, grade),
                            row(13, "On", "09.16", "377", "", "Townville", "", "09.50", train),
                            row(13, "Off", "15.16", "", "", "Otherton", "10.50"), row(13, "Days", "SX")]

    def read(name, body):
        rows, work, turns, _said = reliefs.read_prints([docx(tmp_path / name, body)])
        for which, got in (("relief_points", rows), ("crew_work", work), ("crew_turns", turns)):
            reliefs.keep(which, got, where)
        lists = C.load(where)
        return ([(r["Print"], r["Train"]) for r in lists["crew_work"]], [r["Print"] for r in lists["crew_turns"]],
                [(r["Place"], r["Source"]) for r in lists["relief_points"]])
    C.save({"crew_work": [{"Print": "SNGX", "Train": "9Z99", "Source": "Crew prints (SNGX): old.docx"},
                          {"Print": "SNGX OBS", "Train": "1M01", "Source": "my own row"}],
            "relief_points": [{"Place": "Old", "Source": "Crew prints (SNGX and TLGN): old.docx"},
                              {"Place": "Mine", "Source": "added by me"}]}, where)
    work, turns, points = read("drivers.docx", turn("TVD1    7", "DVR", "1L20"))
    # rows read before the grade was kept go when their layout is read again; the planner's own stay
    assert work == [("SNGX DVR", "1L20"), ("SNGX OBS", "1M01")] and turns == ["SNGX DVR"]
    assert points == [("Otherton", "Crew prints (SNGX DVR): drivers.docx"),
                      ("Townville", "Crew prints (SNGX DVR): drivers.docx"), ("Mine", "added by me")]
    work, turns, points = read("obs.docx", turn("TVD    90", "OBS", "1L20"))
    assert work == [("SNGX OBS", "1L20"), ("SNGX DVR", "1L20"), ("SNGX OBS", "1M01")]
    assert turns == ["SNGX OBS", "SNGX DVR"]
    assert [s for _p, s in points] == ["Crew prints (SNGX OBS): obs.docx"] * 2 + [
        "Crew prints (SNGX DVR): drivers.docx"] * 2 + ["added by me"]
    work, turns, points = read("drivers2.docx", turn("TVD1    7", "DVR", "1L22"))       # the drivers' print again
    assert work == [("SNGX DVR", "1L22"), ("SNGX OBS", "1L20"), ("SNGX OBS", "1M01")]
    assert turns == ["SNGX DVR", "SNGX OBS"] and len(points) == 5
    # both prints read together: each place has a row for each print, and the message counts places
    both = [docx(tmp_path / "d.docx", turn("TVD1    7", "DVR", "1L20")),
            docx(tmp_path / "o.docx", turn("TVD    90", "OBS", "1L20"))]
    rows, _work, _turns, said = reliefs.read_prints(both)
    assert said == "2 relief points from 2 turns"
    assert sorted((r["Place"], r["Source"]) for r in rows) == [
        ("Otherton", "Crew prints (SNGX DVR): d.docx"), ("Otherton", "Crew prints (SNGX OBS): o.docx"),
        ("Townville", "Crew prints (SNGX DVR): d.docx"), ("Townville", "Crew prints (SNGX OBS): o.docx")]


def test_crw7_a_relief_after_a_label_is_a_relief(tmp_path):
    """CRW-7: a TLGN relief can share its line with one of the turn's labels (On, Days, To...), as work can. It was
    read as a line of work whose place was 'by PED 704 at 07.45'."""
    from rstools.crew import turnsplits
    path = docx(tmp_path / "tlgn.docx", TLGN_HEAD + [
        row(8, "LTP  ABD    1"), row(9, "DVR"),
        row(10, "On", "03.09", "REL", "BFD1 103 at 03.24"),
        row(13, "Off", "11.31", "", "Dale", "", "03.30", "9Y78"),
        row(10, "Days", "SX", "RELD", "by PED 704 at 07.45"),
        row(13, "From", "14/12/2026", "", "Bigcity", "07.45"),
        row(10, "Miles", "64.7", "RELD", "by someone"),                 # (not as a relief is written)
        row(12, "RELD", "by ORD 369 at 08.02")])
    p = prints.read_print(path)
    v, = p.versions
    assert [(r.kind, r.depot, r.turn, _hm(r.at)) for r in v.reliefs] == [
        ("relieves", "BFD1", "103", "03:24"), ("relieved", "PED", "704", "07:45"), ("relieved", "ORD", "369", "08:02")]
    assert [(s.place, s.act, s.train) for s in v.steps] == [("Dale", "", "9Y78"), ("Bigcity", "", "")]
    assert (_hm(v.on), v.days, v.miles, len(p.odd)) == ("03:09", "SX", 64.7, 1)
    assert turnsplits.version_of({"Plan": "LTP", "Depot": "ABD", "Turn": "1", "Days": "SX", "From": "14/12/26",
                                  "Work": turnsplits.work_of(v)}) == v


CHOICE = SNGX_HEAD + [
    row(9, "LTP  TVD1  730"), row(10, "DVR"),
    row(13, "On", "08.15", "377", "PASS", "Townville", "", "08.32", "2B21"),
    row(13, "Off", "17.28", "", "", "Bigcity", "08.50"),
    row(13, "Days", "SX"),
    row(16, "Either"),
    row(15, "377", "PC", "Bigcity", "", "12+38", "5Y94"), row(17, "Otherton", "13+17"),
    row(16, "PNB", "(15.45 - 16.15)"),
    row(16, "Or"),
    row(15, "377", "PP", "Bigcity", "", "09+26", "5Y81"), row(17, "Otherton", "10+06"),
    row(16, "PNB", "(13.16 - 13.46)"),
    row(16, "Or"),
    row(16, "TAXI", "Bigcity", "", "09.15"), row(17, "Otherton", "09.35"),
    row(16, "Then"),
    row(15, "377", "PASS", "Otherton", "", "17.08", "2B02"), row(17, "Townville", "17.27")]


def test_each_choice_of_work_is_timed_from_where_the_choice_starts(tmp_path):
    """Left by CRW-1: 'Either ... Or ... Then' gives a turn a choice of work. Each choice carried on from the end of
    the one above it, so a second choice's times, and its break, came out a day after the turn signs off."""
    v, = prints.read_print(docx(tmp_path / "sngx.docx", CHOICE)).versions
    assert [_hm(t.secs) for s in v.steps for t in (s.arr, s.dep) if t] == [
        "08:32", "08:50", "12:38", "13:17", "09:26", "10:06", "09:15", "09:35", "17:08", "17:27"]
    assert [(_hm(b.start), _hm(b.end)) for b in v.breaks] == [("15:45", "16:15"), ("13:16", "13:46")]
    late = [line.replace("17.28", "02.10").replace("08.15", "18.15").replace("08.32", "18.32").replace("08.50", "18.50")
            .replace("12+38", "23+38").replace("13+17", "00+17").replace("15.45 - 16.15", "00.45 - 01.15")
            .replace("09+26", "19+26").replace("10+06", "20+06").replace("13.16 - 13.46", "23.45 - 00.15")
            .replace("09.15", "19.15").replace("09.35", "19.35").replace("17.08", "01.40").replace("17.27", "02.00")
            for line in CHOICE]
    v, = prints.read_print(docx(tmp_path / "late.docx", late)).versions         # a choice that runs past midnight
    assert [_hm(t.secs) for s in v.steps for t in (s.arr, s.dep) if t] == [
        "18:32", "18:50", "23:38", "24:17", "19:26", "20:06", "19:15", "19:35", "25:40", "26:00"]
    assert [(_hm(b.start), _hm(b.end)) for b in v.breaks] == [("24:45", "25:15"), ("23:45", "24:15")]


def test_a_train_with_a_bracketed_departure_is_not_joined(tmp_path):
    """Left by CRW-1: a crew prepares a train that someone else takes out later; its departure is in brackets, for
    information, but the crew lists gave it as a train the crew joins then."""
    from rstools.crew import reliefs, turnsplits
    path = docx(tmp_path / "sngx.docx", SNGX_HEAD + [
        row(9, "LTP  TVD1    1"), row(10, "DVR"),
        row(13, "On", "03.15", "", "TAXI", "Townville", "", "03.29"),
        row(13, "Off", "11.17", "", "", "Otherton", "03.44"),
        row(13, "Days", "SX", "377", "PPTC", "Otherton Sdg", "", "(06+49)", "5H10"),     # prepared for another crew
        row(15, "377", "PB", "Otherton Sdg", "", "(05+32)", "5P03"),                     # prepared, then worked
        row(15, "377", "PC", "Otherton Sdg", "", "05+32", "5P03"),
        row(15, "377", "", "Otherton", "05+39", "05.45", "5P03"),
        row(17, "Bigcity", "06.40"),
        row(15, "377", "PPTC", "Bigcity", "", "(12+10)", "5B14")])
    v, = prints.read_print(path).versions
    rows, work, turns, _said = reliefs.read_prints([path])
    # those it only prepares are listed too, marked with their activity (the owner, 23 Dec 2026)
    assert [(w["Train"], w["Prep"], w["Joins"], w["Joins at"], w["Leaves"], w["Leaves at"]) for w in work] == [
        ("5H10", "PPTC", "Otherton Sdg", "06:49", "", ""), ("5P03", "", "Otherton Sdg", "05:32", "Bigcity", "06:40"),
        ("5B14", "PPTC", "Bigcity", "12:10", "", "")]
    assert [w["Train"] for w in reliefs.only_worked(work)] == ["5P03"]
    assert (turns[0]["Trains"], turns[0]["Prepares"]) == ("5P03", "5H10 5B14")
    assert [(r["Place"], r["Joins"], r["Leaves"]) for r in rows] == [("Bigcity", "0", "1"), ("Otherton Sdg", "1", "0")]
    # the work kept knows it is in brackets; one kept before 5.0.32 does not, and still reads
    kept = {"Plan": "LTP", "Depot": "TVD", "Turn": "1", "Days": "SX", "Work": turnsplits.work_of(v)}
    assert turnsplits.version_of(kept) == v and [s.train for s in v.steps if s.dep and s.dep.info] == [
        "5H10", "5P03", "5B14"]
    old = turnsplits.version_of(dict(kept, Work=kept["Work"].replace(",0,1]", ",0]").replace(",1,1]", ",1]")))
    assert old is not None and not any(s.dep and s.dep.info for s in old.steps) and len(old.steps) == len(v.steps)


def test_a_train_brought_in_that_the_turn_prepares_is_listed(tmp_path):
    """(5.0.39) A line with only an arrival in brackets: a train someone else brings in, which the crew mobilises or
    prepares from its berth. It was not read as work."""
    from rstools.crew import reliefs
    path = docx(tmp_path / "sngx.docx", SNGX_HEAD + [
        row(9, "LTP  TVD1    1"), row(10, "DVR"),
        row(13, "On", "03.15", "", "TAXI", "Townville", "", "03.29"),
        row(13, "Off", "11.17", "", "", "Otherton", "03.44"),
        row(13, "Days", "SX", "377", "PBAPTC", "Otherton Sdg", "(05+20)", "", "5H10"),
        row(15, "377", "PC", "Otherton Sdg", "", "05+32", "5P03"),
        row(15, "377", "", "Otherton", "05+39", "05.45", "5P03"),
        row(17, "Bigcity", "06.40")])
    v, = prints.read_print(path).versions
    _rows, work, turns, _said = reliefs.read_prints([path])
    assert [(s.train, s.arr.info, s.dep) for s in v.steps if s.code == "PBAPTC"] == [("5H10", True, None)]
    assert ("5H10", "PBAPTC", "Otherton Sdg", "05:20", "") in [
        (w["Train"], w["Prep"], w["Joins"], w["Joins at"], w["Leaves"]) for w in work]
    assert turns[0]["Prepares"] == "5H10" and turns[0]["Trains"] == "5P03"


SECOND = [("h", "Bigcity Express"), ("h", "Walking Times"),
          ("t", [["Locations", "Time (Minutes)"], ["Bigcity Shed", "PNB Point", "8"], ["", "", ""],
                 ["Bigcity Platforms 3 to 7", "Bigcity Sidings", "13"]]),
          ("h", "Sign On/Off Allowances."),
          ("t", [["Depots", "Start/End Location", "Drivers", "Conductors"],
                 ["", "", "Sign on and walk", "Sign off walk", "Sign on and walk", "Sign off walk"],
                 ["Farville", "FV", "All Platforms", "20", "0", "28", "23"],
                 ["Townville", "TV", "All Platforms", "12", "0", "", ""]])]          # (as the main table gives it)


def test_crw5_every_table_under_every_heading_of_a_list_is_read(tmp_path):
    """CRW-5: a compendium repeats a heading for an operator or a depot of its own; only the first table under the
    first such heading was read, and a row with a note merged across its last columns was left out."""
    from rstools.crew import compendium as C
    book = compendium_docx(tmp_path / "book.docx", [
        ("h", "Full Berth Locations"), ("p", "Townville Down Siding"),
        ("h", "Traincrew Sign On/Off Allowances"),
        ("t", [["Depots", "Start/End Location", "Drivers", "Conductors", "OBS"],
               ["", "", "Sign on and walk", "Sign off walk", "Sign on and walk", "Sign off walk", "Sign on and walk",
                "Sign off walk"],
               ["Townville", "TV", "All Platforms", "12", "0", "", "", "", ""],
               ["", "", "Up Siding", "21*", "5*", "*Up siding by day|4"],          # (a note merged over four columns)
               ["Bigcity", "BC", "All Platforms", "9", "0", "", "", "9", "9"]]),
        ("h", "Walking Times"),
        ("t", [["Locations", "Walking Allowance"], ["Townville"], ["Platforms", "Room", "5"],
               ["* A 2 min allowance can be used for PASS to PASS"], ["Platforms", "Taxi Point", "6*"], ["Bigcity"],
               ["Bigcity Platforms", "Townville Platforms", "30"]]),
        ("t", [["Locations", "Walking Allowance"], ["Otherton"], ["Platforms", "Room", "4"]])] + SECOND + [
        ("h", "Full Berth Locations (Express)"), ("p", "Bigcity Shed")])
    with zipfile.ZipFile(book) as z:
        kinds, body = z.read("[Content_Types].xml"), z.read("word/document.xml").decode()
    with zipfile.ZipFile(book, "w") as z:
        z.writestr("[Content_Types].xml", kinds)
        z.writestr("word/document.xml", body.replace(
            "<w:tc><w:p><w:r><w:t>*Up siding by day|4",
            '<w:tc><w:tcPr><w:gridSpan w:val="4"/></w:tcPr><w:p><w:r><w:t>*Up siding by day'))
    got = C.read(book)
    assert [(r["Depot"], r["Location"], r["Drivers on"], r["Conductors on"], r["OBS on"]) for r in got["sign_on"]] == [
        ("Townville", "All Platforms", "12", "", ""), ("Townville", "Up Siding", "21", "", ""),
        ("Bigcity", "All Platforms", "9", "", "9"), ("Farville", "All Platforms", "20", "28", "")]
    assert [(r["From"], r["To"], r["Minutes"]) for r in got["walking"]] == [
        ("Townville Platforms", "Townville Room", "5"),
        ("Townville Platforms", "Townville Taxi Point", "6"),               # (the note is no place)
        ("Bigcity Platforms", "Townville Platforms", "30"),                 # (nor is Townville in Bigcity)
        ("Otherton Platforms", "Otherton Room", "4"), ("Bigcity Shed", "PNB Point", "8"),
        ("Bigcity Platforms 3 to 7", "Bigcity Sidings", "13")]
    assert [r["Place"] for r in got["full_berth"]] == ["Townville Down Siding", "Bigcity Shed"]


def test_a_walking_times_file_and_the_compendiums_walks_are_kept_side_by_side(tmp_path, monkeypatch):
    """Left by CRW-4: reading a walking times file took the compendium's walks away, and the other way round."""
    from rstools.crew import compendium as C
    from rstools.crew import pdfbook
    where = str(tmp_path / "crew_rules")

    def table(*walks):
        return [("h", "Walking Times"), ("t", [["Locations", "Walking Allowance"]] + [list(w) for w in walks])]

    def walks():
        return [(r["From"], r["Minutes"], r["Source"]) for r in C.load(where)["walking"]]
    book = compendium_docx(tmp_path / "book.docx", BOOK[:3] + table(("A", "B", "5"), ("C", "D", "6")))
    alone = compendium_docx(tmp_path / "walks May.docx", table(("A", "B", "7"), ("E", "F", "8")))
    kept, errors = C.add([book], where)
    assert not errors and kept["walking"] == 2 and walks() == [("A", "5", "Compendium: book.docx"),
                                                               ("C", "6", "Compendium: book.docx")]
    C.add([alone], where)                                       # what is read last comes first: it is the one used
    of_file = [("A", "7", "Walking times file: walks May.docx"), ("E", "8", "Walking times file: walks May.docx")]
    of_book = [("A", "5", "Compendium: book.docx"), ("C", "6", "Compendium: book.docx")]
    assert walks() == of_file + of_book
    C.add([book], where)
    assert walks() == of_book + of_file
    monkeypatch.setattr(pdfbook, "walks", lambda path: [{"From": "G", "To": "H", "Minutes": "9"}])
    (tmp_path / "book.pdf").write_bytes(b"")
    C.add([str(tmp_path / "book.pdf")], where)
    assert walks() == [("G", "9", "Compendium (PDF): book.pdf")] + of_book + of_file
    C.add([str(tmp_path / "book.pdf"), book, alone], where)     # together: the file, the compendium, the PDF
    assert walks() == of_file + of_book + [("G", "9", "Compendium (PDF): book.pdf")]
    # the next issue, under another name, replaces its own only, and the planner's own rows stay first
    C.save({"walking": C.load(where)["walking"] + [{"From": "Mine", "To": "A", "Minutes": "1"}]}, where)
    C.add([compendium_docx(tmp_path / "walks Dec.docx", table(("E", "F", "10")))], where)
    assert walks() == [("Mine", "1", ""), ("E", "10", "Walking times file: walks Dec.docx")] + of_book + [
        ("G", "9", "Compendium (PDF): book.pdf")]


def test_walks_kept_before_the_sources_were_are_replaced_by_their_own_kind(tmp_path):
    """A walking list kept by an earlier version names the file only."""
    from rstools.crew import compendium as C
    where = str(tmp_path / "crew_rules")
    old = [{"From": "A", "To": "B", "Minutes": "5", "Source": "issue 1.docx"},
           {"From": "C", "To": "D", "Minutes": "6", "Source": "walks May.docx"},
           {"From": "G", "To": "H", "Minutes": "9", "Source": "drivers.pdf"}]
    C.save({"walking": old, "full_berth": [{"Place": "X", "Source": "issue 1.docx"}]}, where)
    assert [r["From"] for r in C.load(where)["walking"]] == ["A", "C", "G"]
    C.add([compendium_docx(tmp_path / "issue 2.docx", BOOK)], where)            # a compendium (other lists as well)
    assert [r["From"] for r in C.load(where)["walking"]] == ["Townville Platforms", "Townville Room", "C", "G"]
    C.add([compendium_docx(tmp_path / "walks Dec.docx", BOOK[-2:])], where)     # a file of walking times only
    assert [r["Source"] for r in C.load(where)["walking"]] == [
        "Walking times file: walks Dec.docx"] * 2 + ["Compendium: issue 2.docx"] * 2 + ["drivers.pdf"]


def _damaged_word_files(tmp_path):
    """A Word file whose document.xml is cut short, and one whose zip asks for a newer zip version than Python reads."""
    cut = tmp_path / "cut.docx"
    with zipfile.ZipFile(cut, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/'
                   'package/2006/content-types"/>')
        z.writestr("word/document.xml", f'<?xml version="1.0"?><w:document xmlns:w="{W}"><w:body><w:p><w:r>')
    newer = tmp_path / "newer.docx"
    docx(tmp_path / "ok.docx", ["Turn No"])
    data = bytearray((tmp_path / "ok.docx").read_bytes())
    at = data.find(b"PK\x01\x02")
    while at >= 0:                                      # every central directory entry: version needed 9.9
        data[at + 6:at + 8] = (99).to_bytes(2, "little")
        at = data.find(b"PK\x01\x02", at + 4)
    newer.write_bytes(bytes(data))
    with pytest.raises(NotImplementedError):            # (what Python's zipfile itself does with it)
        zipfile.ZipFile(newer)
    return str(cut), str(newer)


def test_audit5_fuzz_a_damaged_crew_print_is_refused_in_plain_words(tmp_path):
    """Audit 5 fuzz, crew: a cut document.xml (ParseError) or a newer zip (NotImplementedError) gives PrintError."""
    cut, newer = _damaged_word_files(tmp_path)
    with pytest.raises(prints.PrintError, match="cut.docx is damaged or was not saved in full") as got:
        prints.read_print(cut)
    assert "line" not in str(got.value) and "token" not in str(got.value)        # not the parser's own words
    with pytest.raises(prints.PrintError, match="newer.docx is packed in a way the app cannot open"):
        prints.read_print(newer)


def test_audit5_fuzz_a_damaged_compendium_is_refused_in_plain_words(tmp_path):
    """Audit 5 fuzz, crew: Read compendium lists a damaged Word file in plain words, never an unexpected error."""
    from rstools.crew import compendium as C
    cut, newer = _damaged_word_files(tmp_path)
    where = str(tmp_path / "crew_rules")
    _kept, errors = C.add([cut, newer], where)
    assert errors == ["cut.docx: its text is damaged or was not saved in full. Save it again in Word.",
                      "newer.docx: it is packed in a way the app cannot open. Save it again in Word."]


def test_a_relief_after_midnight_continues_the_turns_times(tmp_path):
    """The turn's own times run on past midnight (24:45); its relief was kept as 00:45, before it signed on."""
    late = TLGN_HEAD + [
        row(8, "LTP  ABD    1"), row(9, "DVR"),
        row(13, "On", "17.09", "", "Dale", "", "23.24", "9Y78"), row(13, "Off", "01.31", "", "Bigcity", "00.44"),
        row(12, "RELD", "by PED 704 at 00.45"), row(13, "Days", "SX")]
    v, = prints.read_print(docx(tmp_path / "tlgn.docx", late)).versions
    assert _hm(v.on) == "17:09" and [_hm(r.at) for r in v.reliefs] == ["24:45"]


def test_each_operators_compendium_keeps_its_own_lists(tmp_path):
    """A second operator's Word compendium replaced the first's lists, the walking times apart."""
    from rstools.crew import compendium as C
    assert C.operator_of("D006-A Northshire & Coast Express Traincrew diagram Compendium Taxi Times.docx"
                         ) == "Northshire & Coast Express"
    assert C.operator_of("Drivers Compendium - May 2026.pdf") == "" == C.operator_of("Walking times.docx")
    where = str(tmp_path / "crew_rules")

    def book(name, title, siding, minutes):
        return compendium_docx(tmp_path / name, [
            ("p", title), ("h", "Sidings Signed By Association"), ("p", siding), ("h", "Walking Times"),
            ("t", [["From", "To", "Time (Minutes)"], [f"{siding} Room", f"{siding} Depot", minutes]])])

    def kept(name, column):
        return [(r["Operator"], r[column]) for r in C.load(where)[name]]
    C.add([book("a1.docx", "Northshire Traincrew Diagram Compendium", "Otherton Sidings", "5")], where)
    C.add([book("b1.docx", "Southmoor Drivers Diagram Compendium", "Townville Sidings", "6")], where)
    assert sorted(kept("by_association", "Siding")) == [("Northshire", "Otherton Sidings"),
                                                        ("Southmoor", "Townville Sidings")]
    assert sorted(kept("walking", "Minutes")) == [("Northshire", "5"), ("Southmoor", "6")]
    C.add([book("a2.docx", "Northshire Traincrew Diagram Compendium", "Bigcity Sidings", "7")], where)     # reissued
    assert sorted(kept("by_association", "Siding")) == [("Northshire", "Bigcity Sidings"),
                                                        ("Southmoor", "Townville Sidings")]
    assert sorted(kept("walking", "Minutes")) == [("Northshire", "7"), ("Southmoor", "6")]


# ----------------------------------------------------------------------------------------- phase 7 (5.0.36)
def _runs(train, *calls):
    """A made-up turn working one train: (place, seconds) for each call."""
    steps = [prints.Step(p, arr=prints.Time(t) if i else None, dep=prints.Time(t) if i < len(calls) - 1 else None,
                         train=train if i < len(calls) - 1 else "") for i, (p, t) in enumerate(calls)]
    return prints.Version("LTP", "TVD", train, days="SX", steps=steps)


def test_a_print_of_another_operators_trains_is_not_linked_by_chance():
    """GN and TL prints linked to an SNGX XML gave Finsbury Park a Sussex TIPLOC: 1 train time in 100 matched."""
    from rstools.crew import reliefs
    own = [_runs(f"1A{n:02}", ("Townville", n * 600), ("Dale", n * 600 + 300)) for n in range(30)]
    other = [_runs(f"9Z{n:02}", ("Farville", n * 600), ("Dale", n * 600 + 300)) for n in range(30)]
    calls = {(f"1A{n:02}", n * 600 + s): {t} for n in range(30) for s, t in ((0, "TOWNVL"), (300, "DALE"))}
    calls["9Z07", 7 * 600] = {"TOWNVL"}                                 # one of the other's, by chance
    got = reliefs.link_prints([("own.docx", own), ("other.docx", other)], calls)
    assert {p: x.tiploc for p, x in got.places.items()} == {"Townville": "TOWNVL", "Dale": "DALE"}   # the shared name
    assert got.refused == [("other.docx", 1, 60)] and not got.weak                                   # keeps its own
    assert got.said() == ("other.docx was not linked: the XML has only 1 of its 60 train times, so choose the XML of "
                          "its own trains")


def test_a_place_the_xml_hardly_has_is_named_not_linked():
    from rstools.crew import reliefs
    own = [_runs(f"1A{n:02}", ("Townville", n * 600), ("Dale", n * 600 + 300)) for n in range(50)]
    calls = {(f"1A{n:02}", n * 600): {"TOWNVL"} for n in range(50)}
    calls["1A03", 3 * 600 + 300] = {"MOOR"}
    got = reliefs.link_prints([("own.docx", own)], calls)
    assert set(got.places) == {"Townville"} and got.weak == ["Dale"]
    assert got.said() == "1 place was not linked, as the XML has hardly any of its trains: Dale"
    calls["1A04", 4 * 600 + 300] = {"MOOR"}                             # 4 in 100, as another timetable's XML gives
    assert reliefs.link_prints([("own.docx", own)], calls).places["Dale"].tiploc == "MOOR"


def test_a_taxis_arrival_is_not_the_train_befores():
    from rstools.crew import reliefs
    v = _runs("1A01", ("Townville", 0), ("Dale", 600))
    v.steps += [prints.Step("Dale", "S/CAR", dep=prints.Time(900)), prints.Step("Moor", arr=prints.Time(1080))]
    assert list(reliefs.train_times(v)) == [("Townville", "1A01", 0), ("Dale", "1A01", 600)]


def test_crw12_a_tie_between_tiplocs_is_settled_the_same_way_each_run():
    from rstools.crew import reliefs
    a, b = _runs("1A01", ("Townville", 0), ("Dale", 600)), _runs("1A02", ("Townville", 1200), ("Dale", 1800))
    tie = {("1A01", 0): {"TOWNVL", "TOWNSDG", "TVLJN", "TWNVLDS"}}
    assert reliefs.link_places([a], tie)["Townville"].tiploc == "TOWNSDG"
    assert reliefs.link_places([a, b, b], {("1A01", 0): {"AAA"}, ("1A02", 1200): {"BBB"}})["Townville"].tiploc == "BBB"


def test_crw9_trains_of_different_choices_are_no_connection(tmp_path):
    """'Either ... Or ... Then': the last train of one choice and the first of the next were read as a connection."""
    from rstools.crew import reliefs
    path = docx(tmp_path / "sngx.docx", SNGX_HEAD + [
        row(9, "LTP  TVD2   71"), row(10, "DVR"), row(13, "On", "08.00"), row(13, "Off", "17.28"),
        row(13, "Days", "SX", "377", "", "Townville", "", "08.32", "1A01"), row(17, "Bigcity", "08.50"),
        row(16, "Either"),
        row(15, "377", "", "Bigcity", "", "10.00", "1A02"), row(17, "Townville", "10.30"),
        row(15, "377", "", "Townville", "", "11.00", "1A03"), row(17, "Bigcity", "11.30"),
        row(16, "Or"),
        row(16, "PNB", "(08.55 - 09.25)"),
        row(15, "377", "", "Bigcity", "", "09.45", "1A04"), row(17, "Townville", "10.15"),
        row(16, "Then"),
        row(15, "377", "", "Townville", "", "15.00", "1A05"), row(17, "Bigcity", "15.30")])
    log = []
    _rows, work, _turns, _said = reliefs.read_prints([path], log=log.append)
    assert [(w["Train"], w["Choice"]) for w in work] == [
        ("1A01", ""), ("1A02", "1 A"), ("1A03", "1 A"), ("1A04", "1 B"), ("1A05", "")]
    met = [(work[i]["Train"], work[j]["Train"]) for i, j in reliefs.connections(work)]
    assert sorted(met) == [("1A01", "1A02"), ("1A01", "1A04"), ("1A02", "1A03"), ("1A03", "1A05"), ("1A04", "1A05")]
    assert work[3]["Break before"] == "PNB 30"                          # counted from 1A01, not from 1A03
    assert "Note: 1 turn version has a choice of work (Either / Or)." in log
    old = [{k: x for k, x in w.items() if k != "Choice"} for w in work]                  # kept before 5.0.36
    assert reliefs.connections(old) == [(0, 1), (1, 2), (2, 3), (3, 4)]


def test_the_log_counts_versions_with_no_grade_and_times_outside_the_turn():
    from rstools.crew import reliefs
    v = _runs("1A01", ("Townville", 0), ("Dale", 40000))
    v.on, v.off = 0, 30000
    assert reliefs.odd_signs([v]) == ["1 turn version has no grade (DVR, OBS...).",
                                      "1 turn version has times more than an hour outside the turn."]
    v.grade, v.off = "DVR", 40000
    assert reliefs.odd_signs([v]) == []


def test_crw10_crw13_a_breaks_day_code_is_kept_and_one_with_no_real_time_is_not_understood(tmp_path):
    from rstools.crew import turnsplits
    p = prints.read_print(docx(tmp_path / "sngx.docx", SNGX_HEAD + [
        row(9, "LTP  TVD2   70"), row(10, "DVR"),
        row(13, "On", "09.00", "", "PNB", "(16.45 - 17.05)", "", "", "Su"),
        row(13, "Off", "17.30", "", "PNB", "(35.00 - 35.30)"),
        row(13, "Days", "SuTO")]))
    v, = p.versions
    assert [(b.kind, b.start, b.days) for b in v.breaks] == [("PNB", 60300, "Su"), ("PNB", None, "")]
    assert len(p.odd) == 1 and "35.00" in p.odd[0]
    kept = {"Plan": "LTP", "Depot": "TVD", "Turn": "70", "Days": v.days, "Work": turnsplits.work_of(v)}
    assert turnsplits.version_of(kept).breaks == v.breaks
    v.breaks[0].days = ""                                               # (a line's day code is not crew work)
    assert turnsplits.crew_work(v) == turnsplits.crew_work(turnsplits.version_of(kept))


def test_crw15_a_notes_last_time_on_the_next_line_is_part_of_the_note(tmp_path):
    p = prints.read_print(docx(tmp_path / "tlgn.docx", TLGN_HEAD + [
        row(8, "LTP  ABD    5"), row(9, "DVR"), row(8, "On", "06.00"),
        row(8, "Off", "14.00", "", "to be relieved between 10.30 and"),
        row(8, "Days", "SX", "", "10.45"),
        row(8, "From", "14/12/2026"), row(11, "12.15")]))
    v, = p.versions
    assert v.notes == ["to be relieved between 10.30 and 10.45"] and not v.steps
    assert len(p.odd) == 1                                              # a time with no note above it: not guessed at


def test_an_activity_with_a_stray_mark_is_read_as_its_code_and_shown_as_typed():
    from rstools.crew import reliefs
    v = _runs("1A01", ("Townville", 0), ("Dale", 600))
    v.steps += [prints.Step("Dale", "PASS*", dep=prints.Time(900), train="2B02"),
                prints.Step("Moor", "`PP", dep=prints.Time(1800, info=True), train="5C03")]
    assert [w[0] for w in reliefs.worked(v)] == ["1A01"]
    assert [(s.train, s.act, s.code) for _i, s in reliefs.prepared(v)] == [("5C03", "`PP", "PP")]


def test_what_a_compendium_allows_for_a_walk_not_listed_is_read(tmp_path):
    from rstools.crew import compendium as C
    got = C.read(compendium_docx(tmp_path / "book.docx", BOOK[:-1] + [
        ("p", "Walking allowances between Platforms, Rooms and Taxi Points not mentioned above are 5 minutes"),
        BOOK[-1]]))
    assert [(r["From"], r["To"], r["Minutes"]) for r in got["walking"]][-1] == (C.NOT_LISTED, "", "5")


def test_the_trains_a_turn_helps_or_puts_away_are_listed_when_they_are_there(tmp_path):
    """The owner, 24 Dec 2026: attaching and assisting are matched by the arrival where that is the only time; a train
    put away is listed only when its arrival, or another turn, shows it is there (often it is the unit's next one)."""
    from rstools.crew import reliefs
    path = docx(tmp_path / "sngx.docx", SNGX_HEAD + [
        row(9, "LTP  TVD1    1"), row(10, "DVR"),
        row(13, "On", "03.15", "377", "", "Otherton", "", "05.45", "5P03"),
        row(13, "Off", "11.17", "", "", "Bigcity", "06.40"),
        row(13, "Days", "SX", "377", "ASST", "Bigcity", "(06.50)", "", "1A11"),
        row(15, "377", "AP", "Bigcity", "", "(07.00)", "1A12"),
        row(15, "377", "DP*", "Bigcity", "(07.10)", "", "1A13"),
        row(15, "377", "IMM", "Bigcity", "", "(07.20)", "5P03"),          # one it works
        row(15, "377", "IMM", "Bigcity", "", "(16.20)", "1A15"),          # the unit's next train
        row(15, "377", "DISP", "Bigcity", "", "(08.30)", "1A16"),         # brought in by turn 2 at 08:20
        row(9, "LTP  TVD1    2"), row(10, "DVR"),
        row(13, "On", "07.15", "377", "", "Otherton", "", "07.45", "1A16"),
        row(13, "Off", "11.17", "", "", "Bigcity", "08.20"),
        row(13, "Days", "SX")])
    _rows, work, turns, _said = reliefs.read_prints([path])
    assert [(w["Train"], w["Joins at"], reliefs.doing(w)) for w in work if reliefs.doing(w)] == [
        ("1A11", "06:50", "assists"), ("1A12", "07:00", "attaches"), ("1A13", "07:10", "detaches"),
        ("1A16", "08:30", "disposes")]
    assert [w["Train"] for w in reliefs.only_worked(work)] == ["5P03", "1A16"]
    assert turns[0]["Prepares"] == ""


def test_a_turns_own_journey_between_its_trains(tmp_path):
    from rstools.crew import travel
    from rstools.crew.prints import Step, Time, Version

    def at(t):
        return None if t is None else Time(int(t[:2]) * 3600 + int(t[3:]) * 60, False, False)

    def turn(*steps):
        return Version("LTP", "TVD", "", "1", "DVR", "SX",
                       steps=[Step(act=a, place=p, arr=at(x), dep=at(d), train=t) for a, p, x, d, t in steps])
    first = [("", "Moor", None, "08:00", "1A01"), ("", "Dale", "09:00", None, "")]
    last = [("", "Moor", None, "10:40", "1C03"), ("", "Dale", "11:40", None, "")]
    ride = [("PASS", "Dale", None, "09:20", "2Y20"), ("", "Moor", "09:50", None, "")]
    cab = [("TAXI", "Dale", None, "09:30", ""), ("", "Moor", "09:45", None, "")]
    car = [("S/CAR", "Dale", None, "09:30", ""), ("", "Moor", "09:33", None, "")]
    assert travel.journey(turn(*first, *ride, *last), 0, 1) == travel.Journey(80 * 60, "PASS on 2Y20")
    assert travel.journey(turn(*first, *cab, *last), 0, 1) == travel.Journey(15 * 60, "Taxi, 15 min")
    assert travel.journey(turn(*first, *car, *last), 0, 1) == travel.Journey(3 * 60, "Staff car, 3 min")
    assert travel.journey(turn(*first, *last), 0, 1) is None
    early = [("PASS", "Dale", None, "08:50", "2Y20"), ("", "Moor", "09:50", None, "")]
    assert travel.journey(turn(*first, *early, *last), 0, 1) is None              # it leaves before the crew is there


# ------------------------------------------------------------------------------- prep and dispose times (5.0.53)
PREP_LISTS = {"prep": [{"Traction": "377", "Cars": "4", "PP": "15", "PB": "", "B": "6"},
                       {"Traction": "377", "Cars": "8", "PP": "18", "PB": "20", "B": "9"}]}


def _turn(number, steps, on="09.00", breaks=(), days="SX", start=None, end=None):
    """A crew turns list row: steps as (place, activity, arrival, departure, train); a time in brackets is for
    information."""
    from rstools.crew.reliefs import list_date
    from rstools.crew.turnsplits import work_of
    secs = lambda t: prints.time_of(t).secs
    v = prints.Version("LTP", "BTD", number, "1", "DVR", days, start, end, secs(on), secs("18.00"), 480, 100.0,
                       [prints.Step(p, a, "377", prints.time_of(x) if x else None, prints.time_of(d) if d else None, t)
                        for p, a, x, d, t in steps],
                       [prints.Break("PNB", secs(a), secs(b)) for a, b in breaks])
    return {"Plan": v.plan, "Depot": v.depot, "Turn": v.turn, "Days": v.days, "From": list_date(start),
            "To": list_date(end), "Work": work_of(v)}


def _preps(tmp_path, turns, lists=PREP_LISTS, days=range(7), cars=lambda f: 4):
    from rstools import stationbook
    from rstools.statspack import preps
    plan = stationbook.read_plan(allowance_xml(tmp_path / "p.xml"))
    got = preps.check(plan, {**lists, "crew_turns": turns}, days, cars)
    return got, [(s.turn, s.what, s.train, s.cars, s.after, s.secs // 60, s.allowed, s.days) for s in got.short]


def test_prep_and_dispose_times_shorter_than_the_compendium_allows(tmp_path):
    """The time from the crew's last work to the prepared train's departure, by the train's cars in the XML (1A01 is
    one 4-car unit, 1A02 two); a disposal is the train the crew brought in, to its next departure."""
    week = (0, 1, 2, 3, 4)
    got, short = _preps(tmp_path, [
        _turn("1", [("Vic (C)", "PP", "", "10.00", "1A01")], on="09.46"),                       # 14 of 15 minutes
        _turn("2", [("Vic (C)", "PPTC", "", "10.00", "1A01")], on="09.45"),                     # just enough
        _turn("3", [("Vic (C)", "", "", "10.00", "1A01"), ("Brighton", "TC", "11.00", "", ""),
                    ("Brighton", "PB", "", "11.03", "1A02")]),                                  # 3 of 20, for 8 cars
        _turn("4", [("Vic (C)", "", "", "10.00", "1A01"), ("Brighton", "B", "11.00", "", ""),
                    ("Brighton", "PASS", "", "11.05", "2X99")]),                                # 5 of 6
        _turn("5", [("Vic (C)", "PP", "", "10.00", "1A01")], breaks=[("09.10", "09.50")])])
    assert short == [("1", "Prep", "1A01", 4, "Signs on", 14, 15, week),
                     ("3", "Prep", "1A02", 8, "1A01", 3, 20, week), ("4", "Dispose", "1A01", 4, "2X99", 5, 6, week),
                     ("5", "Prep", "1A01", 4, "Break ends", 10, 15, week)]
    assert (got.turns, got.preps, got.disposals, got.others, got.unknown) == (5, 4, 1, 0, 0)


def test_preps_that_cannot_be_checked_are_counted_and_never_listed(tmp_path):
    late = datetime.date(2028, 1, 1)
    got, short = _preps(tmp_path, [
        _turn("1", [("Vic (C)", "PPTC", "", "(09.05)", "1A01")]),                               # another crew's train
        _turn("2", [("Vic (C)", "PP", "", "09.05", "9Z99")]),                                   # not in the XML
        _turn("3", [("Vic (C)", "PB", "", "10.00", "1A01")], on="09.59"),                       # PB: 20 for 8 cars...
        _turn("4", [("Vic (C)", "PP", "", "10.00", "1A01")], on="09.59", start=late, end=late),  # other dates
        _turn("5", [("Vic (C)", "PC", "", "10.00", "1A01")], on="09.59"),                       # not a prep
        {"Depot": "BTD", "Turn": "6", "Days": "SX"}])                                           # read before 4.57.0
    assert [s[0] for s in short] == ["3"] and short[0][6] == 20                    # ... the next formation it gives
    assert (got.turns, got.preps, got.others, got.unknown) == (4, 1, 1, 1)
    one = [_turn("1", [("Vic (C)", "PP", "", "10.00", "1A01")], on="09.59")]
    assert not _preps(tmp_path, one, days=[5, 6])[1] and _preps(tmp_path, one, days=[0])[1][0][7] == (0,)
    assert _preps(tmp_path, one, cars=lambda f: None)[0].unknown == 1
    assert not _preps(tmp_path, one, lists={"prep": []})[1]


def test_the_prep_report_is_a_tab_of_its_own_and_says_what_was_checked(tmp_path, monkeypatch):
    from types import SimpleNamespace as N

    from rstools.crew import compendium as C
    from rstools.statspack import engine
    xml = allowance_xml(tmp_path / "p.xml")
    turns = [_turn("1", [("Vic (C)", "PP", "", "10.00", "1A01")], on="09.46"),
             _turn("2", [("Vic (C)", "PPTC", "", "(10.00)", "1A01")])]
    lists = {**{k: [] for k in C.LISTS}, **PREP_LISTS, "crew_turns": turns}
    monkeypatch.setattr(C, "load", lambda *a, **k: lists)
    table = {"377/4": N(cars=4)}
    said: list = []
    report, = engine._preps(N(attune=N(path=xml)), range(5), table, lambda d: True, said)
    assert report.name == "Prep and Dispose" and len(report.rows) == 1 and len(report.rows[0]) == len(report.headers)
    assert report.rows[0][:9] == ["MO, TO, WO, ThO, FO", "BTD", "1", "DVR", "Prep", "1A01", "Vic (C)", "4 cars, 377",
                                  "Signs on"] and report.rows[0][11:] == [14.0, 15]
    assert said[0].startswith("1 prep or disposal has less time than the compendium allows") and (
        "1 prep and 0 disposals checked in 2 crew turn versions" in said[1]
        and "another crew was not checked" in said[1])
    lists["crew_turns"] = []
    assert engine._preps(N(attune=N(path=xml)), range(5), table, lambda d: True, said) == []
    assert "crew prints" in said[-1]
