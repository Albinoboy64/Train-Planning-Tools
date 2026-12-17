"""TRENT crew diagram prints saved as Word: made-up prints in the two layouts (SNGX drivers and on-board staff,
TLGN drivers), with the line-by-line shifts of the real ones (no real print is used)."""
import os
import sys
import zipfile

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from rstools.crew import prints  # noqa: E402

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
    with pytest.raises(prints.PrintError, match="not a TRENT crew diagram print"):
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
    rows = {k: [tuple(v for c, v in r.items() if c != "Source") for r in rs] for k, rs in got.items()}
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
    assert "Full berth locations: 2" in said and "Taxi times in minutes (day 06" in said and "not read" in said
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
    assert rows[0]["Source"] == "Crew prints (TLGN): tlgn.docx"
    C.save({"relief_points": [{"Place": "Mine", "TIPLOC": "MINE", "Source": "added by me"},
                              {"Place": "Gone", "Source": "Crew prints (TLGN): old.docx"},
                              {"Place": "Kept", "Source": "Crew prints (SNGX): sngx.docx"}]}, where)
    kept = reliefs.keep("relief_points", rows, where)
    assert [r["Place"] for r in kept] == ["Dale", "Bigcity", "Dale DS", "Mine", "Kept"]
    assert next(r for r in C.load(where)["relief_points"] if r["Place"] == "Mine")["TIPLOC"] == "MINE"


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
