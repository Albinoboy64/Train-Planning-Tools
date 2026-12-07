"""The Timetable Planning Rules check (rstools.timetable.tprcheck): the TPRs' headway tables read (stopping and
non-stopping, several sections run together, figures given as words left out), following trains closer than a
section's headway (only trains on the same line), legs faster than BPLAN's running time, and the report. Synthetic
data only."""
from types import SimpleNamespace as NS

from rstools.timetable import tprcheck as T


def test_headway_cells_and_sections_are_read():
    assert T._value("3") == (3.0, 3.0)
    assert T._value("3\u00bd - Non-Stopping 5 - Stopping") == (3.5, 5.0)
    assert T._value("5 - Stopping 3 - Non-Stopping") == (3.0, 5.0)
    assert T._value("SINGLE LINE") is None and T._value("N/A") is None and T._value("TCB plan as AB+2") is None
    assert T._sections("Brighton \u2013 Falmer") == [("Brighton", "Falmer")]
    assert T._sections("Battersea Park \u2013 Clapham Junction Clapham Junction \u2013 Balham") == [
        ("Battersea Park", "Clapham Junction"), ("Clapham Junction", "Balham")]
    assert T._sections("Sutton (inclusive of Sutton) - Epsom") == [("Sutton", "Epsom")]
    table = NS(section="5 Running Times > 5.2 Headways > 5.2.1 Headway Values", title="SO620 BRIGHTON TO SEAFORD",
               headers=[], source="C:/x/TPR.pdf", pages=[64],
               rows=[["TIMING POINT", "DOWN", "UP", "NOTES"],
                     ["Brighton \u2013 Falmer", "3\u00bd - Non-Stopping 5 - Stopping", "3", ""],
                     ["Falmer \u2013 Lewes Lewes \u2013 Southerham Junction", "6 3", "5 3", ""],
                     ["Newhaven Harbour \u2013 Seaford", "SINGLE LINE", "One Train Working Only", ""],
                     ["Odd \u2013 Row", "2 3", "4", ""]])
    other = NS(section="2 Route Description", title="SO620", headers=[], source="", pages=[1],
               rows=[["Brighton \u2013 Falmer", "3", "3", ""]])
    rules, unread = T.headways(NS(tables=[table, other]))
    assert [(h.lor, h.a, h.b, h.down, h.up) for h in rules] == [
        ("SO620", "Brighton", "Falmer", (3.5, 5.0), (3.0, 3.0)),
        ("SO620", "Falmer", "Lewes", (6.0, 6.0), (5.0, 5.0)),
        ("SO620", "Lewes", "Southerham Junction", (3.0, 3.0), (3.0, 3.0))]
    assert rules[0].source == "TPR.pdf page 65" and len(unread) == 1 and "Odd" in unread[0]


def _pt(loc, t, stops=False, plat="", line=""):
    return NS(loc=loc, name=loc.title(), arr=t, dep=t, time=t, first=t, stops=stops, plat=plat, line=line,
              line_guess=False, gap=False)


def _route(train, pts, fleets=("377/4",)):
    return NS(train=train, points=pts, fleets=list(fleets), lined=True)


def test_following_trains_closer_than_the_headway():
    """The second of two trains through a section the same way is checked at both ends; the stopping headway when
    the first stops in the section; a train on another platform (another line) is not the train ahead."""
    rule = T.Headway("SO620", "Alpha", "Beta", (3.0, 5.0), (3.0, 3.0), tips_a={"AAA"}, tips_b={"BBB"})
    first = _route("1A00XX", [_pt("AAA", 0), _pt("MID", 120, stops=True), _pt("BBB", 300)])
    close = _route("1A02XX", [_pt("AAA", 240), _pt("BBB", 540)])                # 4 min behind a stopping train
    far = _route("1A04XX", [_pt("AAA", 900), _pt("BBB", 1200)])
    other_line = _route("1A06XX", [_pt("AAA", 960, plat="2"), _pt("BBB", 1260, plat="2")])
    far.points[0].plat = far.points[-1].plat = "1"
    got = T.check_headways({2: [first, close, far, other_line]}, [rule], {})
    assert [(b.train, b.other, b.required, b.given, b.day) for b in got] == [("1A02XX", "1A00XX", 5.0, 4.0, 2)]
    assert got[0].place == "Alpha to Beta" and got[0].tips == ("AAA", "BBB") and "stopping" in got[0].rule
    up = _route("1U00XX", [_pt("BBB", 0), _pt("AAA", 300)])
    up2 = _route("1U02XX", [_pt("BBB", 120), _pt("AAA", 420)])
    assert [(b.place, b.required) for b in T.check_headways({0: [up, up2]}, [rule], {})] == [("Beta to Alpha", 3.0)]


def test_legs_faster_than_bplans_running_time():
    lines = NS(between=lambda a, b: ["FL", "SL"] if (a, b) == ("AAA", "BBB") else [],
               line_for=lambda a, b, planned, traction, starts, stops: "FL",
               running_time=lambda a, b, c, traction, starts, stops: {"FL": 180, "SL": 240}[c], issued="")
    quick = _route("1A00XX", [_pt("AAA", 0), _pt("BBB", 150)])
    fine = _route("1A02XX", [_pt("AAA", 0), _pt("BBB", 180)])
    got, timed = T.check_running_times({0: [quick, fine]}, lines)
    assert timed == 2 and [(b.train, b.required, b.given) for b in got] == [("1A00XX", 3.0, 2.5)]
    assert got[0].kind == "Running time" and "377" in got[0].rule


def test_the_report(tmp_path):
    b1 = T.Breach("Headway", 2, "Alpha to Beta", ("AAA", "BBB"), "1A02XX", "1A00XX", 240, 5.0, 4.0, "rule", "TPR p1")
    b2 = T.Breach("Running time", 2, "Alpha to Beta", ("AAA", "BBB"), "1A00XX", "", 0, 3.0, 2.5, "BPLAN", "BPLAN")
    res = T.TPRResult([b1, b2], [], ["SO1 X - Y"], ["SO1 bad row"], 4, 10)
    secs = T.report_sections(res, lambda t: f"{t // 3600:02d}{t // 60 % 60:02d}")
    assert [s.title for s in secs] == ["Timetable Planning Rules check", "Headways", "Running times to check",
                                       "Not checked"]
    assert secs[1].rows[0][:5] == ["Wed", "Alpha to Beta", "1A02XX", "1A00XX", "0004"]
    assert len(secs[3].rows) == 2
    for ext in (".xlsx", ".pdf", ".docx"):
        path = str(tmp_path / f"check{ext}")
        T.write_report(path, res, str)
        assert (tmp_path / f"check{ext}").stat().st_size > 0
    assert T._unique([b1, b1]) == [b1]


def test_the_timing_tools_task_and_command_line(tmp_path):
    """The task runs through the engine as the window and the command line run it (the build's own smoke files)."""
    import test_timetable as tt
    from rstools.timetable import choices
    from rstools.timetable.engine import default_name, run
    tt.write_rule_docs(str(tmp_path))
    xml = str(tmp_path / "s4plan.xml")
    tt.write_s4_xml(xml)
    look = choices.layout("tprcheck", "timetables")
    assert look.labels == ("Attune XML:", "Route TPR PDF(s):") and look.multi == (False, True) and not look.swap
    assert default_name("tprcheck", [xml], []) == "s4plan TPR Check"
    res = run("tprcheck", [xml], [str(tmp_path / "tpr_new.pdf")], str(tmp_path))
    assert res.path.endswith("s4plan TPR Check.xlsx") and res.lines[0].endswith("checked against 0 headways") or \
        "checked against" in res.lines[0]


def test_where_the_breaches_go_on_the_network():
    b1 = T.Breach("Headway", 2, "Alpha to Beta", ("AAA", "BBB"), "1A02XX", "1A00XX", 0, 5.0, 4.0, "r")
    b2 = T.Breach("Running time", 2, "Alpha to Beta", ("AAA", "BBB"), "1A00XX", "", 0, 3.0, 2.5, "r")
    b3 = T.Breach("Headway", 2, "Off to Map", ("ZZZ", "BBB"), "1A02XX", "1A00XX", 0, 5.0, 4.0, "r")
    res = T.TPRResult([b1, b2, b3], [], [], [], 3, 2)
    assert T.on_map(res, {"AAA": (0, 0), "BBB": (1, 1)}) == [("AAA", 2, "Alpha to Beta: 1 headway, 1 running time")]
