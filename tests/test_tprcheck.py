"""The Timetable Planning Rules check (rstools.timetable.tprcheck): the TPRs' headway tables read (stopping and
non-stopping, several sections run together, figures given as words left out), following trains closer than a
section's headway (only trains on the same line), legs faster than BPLAN's running time, and the report. Synthetic
data only."""
from dataclasses import replace
from types import SimpleNamespace as NS

from rstools.timetable import tprcheck as T


def test_headway_cells_and_sections_are_read():
    assert T._value("3") == (3.0, 3.0)
    assert T._value("7\u00bd - Non-Stopping 9 - Stopping") == (7.5, 9.0)
    assert T._value("9 - Stopping 7 - Non-Stopping") == (7.0, 9.0)
    assert T._value("SINGLE LINE") is None and T._value("N/A") is None and T._value("TCB timed as AB+9") is None
    assert T._sections("Brighton \u2013 Falmer") == [("Brighton", "Falmer")]
    assert T._sections("Battersea Park \u2013 Clapham Junction Clapham Junction \u2013 Balham") == [
        ("Battersea Park", "Clapham Junction"), ("Clapham Junction", "Balham")]
    assert T._sections("Quillby (inclusive of Quillby) - Thornwick") == [("Quillby", "Thornwick")]
    table = NS(section="5 Running Times > 5.2 Headways > 5.2.1 Headway Values", title="SO620 BRIGHTON TO SEAFORD",
               headers=[], source="C:/x/TPR.pdf", pages=[64],
               rows=[["TIMING POINT", "DOWN", "UP", "NOTES"],
                     ["Brighton \u2013 Falmer", "7\u00bd - Non-Stopping 9 - Stopping", "8", ""],
                     ["Falmer \u2013 Lewes Lewes \u2013 Southerham Junction", "12 7", "11 8", ""],
                     ["Quillby Harbour \u2013 Thornwick", "SINGLE LINE", "One Train at a time", ""],
                     ["Odd \u2013 Row", "2 3", "4", ""]])
    other = NS(section="2 Route Description", title="SO620", headers=[], source="", pages=[1],
               rows=[["Brighton \u2013 Falmer", "3", "3", ""]])
    rules, unread = T.headways(NS(tables=[table, other]))
    assert [(h.lor, h.a, h.b, h.down, h.up) for h in rules] == [
        ("SO620", "Brighton", "Falmer", (7.5, 9.0), (8.0, 8.0)),
        ("SO620", "Falmer", "Lewes", (12.0, 12.0), (11.0, 11.0)),
        ("SO620", "Lewes", "Southerham Junction", (7.0, 7.0), (8.0, 8.0)),
        ("SO620", "Odd", "Row", None, (4.0, 4.0))]                     # the Up half read, the Down half listed
    assert rules[0].source == "TPR.pdf page 65" and unread == ["SO620 Odd \u2013 Row Down: 2 3"]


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
    assert [r[0] for r in secs[3].rows] == ["Headways", "Places not found", "Not read"]      # (no headway was checked)
    for ext in (".xlsx", ".pdf", ".docx"):
        path = str(tmp_path / f"check{ext}")
        T.write_report(path, res, str)
        assert (tmp_path / f"check{ext}").stat().st_size > 0
    assert T._unique([b1, b1]) == [replace(b1, days=(2,))]


def test_the_timing_tools_task_and_command_line(tmp_path):
    """The task runs through the engine as the window and the command line run it (the build's own smoke files)."""
    import test_timetable as tt
    from rstools.timetable import choices
    from rstools.timetable.engine import default_name, run
    tt.write_rule_docs(str(tmp_path))
    xml = str(tmp_path / "s4plan.xml")
    tt.write_s4_xml(xml)
    look = choices.layout("tprcheck", "timetables")
    assert look.labels == ("Attune XML:", "Route TPR PDFs:") and look.multi == (False, True) and not look.swap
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


def test_a_direction_given_in_words_keeps_the_other():
    """A row whose Up headway is words (N/A) keeps its Down headway, checked; only the worded half is not read."""
    table = NS(section="5.2.1 Headway Values", title="SO100", headers=[], source="T.pdf", pages=[0],
               rows=[["Alpha \u2013 Beta", "3", "N/A", ""]])
    rules, unread = T.headways(NS(tables=[table]))
    assert [(h.down, h.up) for h in rules] == [((3.0, 3.0), None)] and unread == ["SO100 Alpha \u2013 Beta Up: N/A"]
    rules[0].tips_a, rules[0].tips_b = {"AAA"}, {"BBB"}
    down = [_route("1A00XX", [_pt("AAA", 0), _pt("BBB", 300)]), _route("1A02XX", [_pt("AAA", 60), _pt("BBB", 360)])]
    up = [_route("1U00XX", [_pt("BBB", 0), _pt("AAA", 300)]), _route("1U02XX", [_pt("BBB", 60), _pt("AAA", 360)])]
    assert [b.train for b in T.check_headways({0: down + up}, rules, {})] == ["1A02XX"]


def test_headways_by_line_take_the_smaller():
    """A cell giving the headway by line, or rows of their own for one section and direction (either way round),
    give the smaller."""
    assert T._value("Fast 3 Slow 4") == (3.0, 3.0)
    assert T._value("Slow Lines: 4 Fast Lines: 2\u00bd") == (2.5, 2.5)
    assert T._value("Fast 3 Slow N/A") is None
    table = NS(section="5.2.1 Headway Values", title="SO100", headers=[], source="T.pdf", pages=[0],
               rows=[["Alpha \u2013 Beta", "4", "3", ""], ["Alpha \u2013 Beta", "3", "5", ""],
                     ["Beta \u2013 Alpha", "2", "6", ""]])
    other = NS(section="5.2.1 Headway Values", title="SO110", headers=[], source="U.pdf", pages=[1],
               rows=[["Alpha \u2013 Beta", "Fast 3\u00bd Slow 4", "2\u00bd", ""]])
    rules, unread = T.headways(NS(tables=[table, other]))
    assert unread == [] and [(h.lor, h.a, h.b, h.down, h.up) for h in rules] == [
        ("SO100/SO110", "Alpha", "Beta", (3.0, 3.0), (2.0, 2.0))]
    assert rules[0].source == "T.pdf page 1; U.pdf page 2"


def test_pairs_either_side_of_midnight_are_checked():
    """A Monday train at 24:01 and a Tuesday one at 00:02 are a following pair (on Tuesday, at the second's own
    time); Sunday night runs into Monday; the pair is not listed twice."""
    rule = T.Headway("SO620", "Alpha", "Beta", (3.0, 3.0), (3.0, 3.0), tips_a={"AAA"}, tips_b={"BBB"})
    mon = _route("1A00XX", [_pt("AAA", 86460), _pt("BBB", 86760)])
    tue = _route("1A02XX", [_pt("AAA", 120), _pt("BBB", 420)])
    got = T.check_headways({0: [mon], 1: [tue]}, [rule], {})
    assert [(b.day, b.train, b.other, b.at, b.given) for b in got] == [(1, "1A02XX", "1A00XX", 120, 1.0)]
    late = _route("1A04XX", [_pt("AAA", 120), _pt("BBB", 420)])        # behind Monday's 24:01 train, as its own day
    got = T.check_headways({0: [mon], 1: [late]}, [rule], {})
    assert len(got) == 1
    ahead = _route("1A06XX", [_pt("AAA", 30), _pt("BBB", 330)])         # Tuesday 00:00½, Monday's 24:01 behind it
    got = T.check_headways({0: [mon], 1: [ahead]}, [rule], {})
    assert [(b.day, b.train, b.other, b.at) for b in got] == [(0, "1A00XX", "1A06XX", 86460)]
    sun = _route("1A08XX", [_pt("AAA", 86460), _pt("BBB", 86760)])
    got = T.check_headways({6: [sun], 0: [tue]}, [rule], {})
    assert [(b.day, b.other) for b in got] == [(0, "1A08XX")]


def test_only_the_stp_version_is_checked_on_a_day(monkeypatch):
    """Where the LTP and STP versions of a train both run on a day only the STP one is checked, so a train is never
    'following itself'."""
    import rstools.network.bplan as bplan
    import rstools.statspack.seats as seats
    import rstools.timetable.tpr as tpr
    import rstools.trackmap.route as route

    def version(plan):
        return NS(train="1A23XX", key=f"K{plan}", plan=plan, days={0}, fleets=["377/4"], lined=True,
                  points=[_pt("AAA", 600), _pt("BBB", 900)])
    monkeypatch.setattr(route, "plan_of", lambda xml: NS(locations={"AAA": "Alpha", "BBB": "Beta"}))
    monkeypatch.setattr(route, "trains_on", lambda xml, day: [version("LTP"), version("STP")])
    monkeypatch.setattr(tpr, "read_tpr", lambda pdfs, log: tpr.TPRDoc())
    monkeypatch.setattr(T, "headways", lambda doc: ([T.Headway("SO1", "Alpha", "Beta", (3.0, 3.0), (3.0, 3.0))], []))
    monkeypatch.setattr(seats, "Stations", lambda locations: NS(find=lambda name: {name[0] * 3}))
    monkeypatch.setattr(bplan, "load", lambda: NS(between=lambda a, b: []))
    res = T.check("plan.xml", ["tpr.pdf"], days=[0])
    assert res.breaches == [] and res.trains == 1 and len(res.rules) == 1


def test_a_breach_shows_every_day_it_happens():
    b0 = T.Breach("Headway", 0, "Alpha to Beta", ("AAA", "BBB"), "1A02XX", "1A00XX", 240, 5.0, 4.0, "rule", "TPR")
    b2 = T.Breach("Headway", 2, "Alpha to Beta", ("AAA", "BBB"), "1A02XX", "1A00XX", 240, 5.0, 4.0, "rule", "TPR")
    got = T._unique([b2, b0])
    assert len(got) == 1 and got[0].day == 0 and got[0].days == (0, 2) and got[0].days_text() == "Mon, Wed"
    secs = T.report_sections(T.TPRResult(got, [], [], [], 2, 0), str)
    assert secs[1].headers[0] == "Days" and secs[1].rows[0][0] == "Mon, Wed"


def test_live_view_rows_show_the_days(monkeypatch):
    from rstools.sidebyside import adapters
    import rstools.timetable.engine as engine
    b = T.Breach("Headway", 0, "Alpha to Beta", ("AAA", "BBB"), "1A02XX", "1A00XX", 240, 5.0, 4.0, "rule", "TPR",
                 (0, 1, 2, 3, 4))
    monkeypatch.setattr(engine, "compare_files", lambda *a, **k: T.TPRResult([b], [], [], [], 2, 0))
    res = adapters.tpr_check("plan.xml", ["tpr.pdf"], lambda m: None)
    assert res.columns[1] == "Days" and res.items[0].rows[0].cells[1] == "Mon-Fri"


def test_running_times_ignore_a_guessed_line_and_count_each_train_once():
    """A line BPLAN only guessed is not taken as the plan's own (whether or not the headways ran first); a train
    running on several days is timed once, its breaches kept on each day."""
    lines = NS(between=lambda a, b: ["FL", "SL"] if (a, b) == ("AAA", "BBB") else [],
               line_for=lambda a, b, planned, traction, starts, stops: "FL",
               running_time=lambda a, b, c, traction, starts, stops: {"FL": 180, "SL": 240}[c], issued="")

    def train():
        r = _route("1A00XX", [_pt("AAA", 0, line="SL"), _pt("BBB", 200)])
        r.key = "K1"
        return r
    guessed = train()
    guessed.points[0].line_guess = True
    got, timed = T.check_running_times({0: [guessed]}, lines)
    assert got == [] and timed == 1
    given = train()
    got, timed = T.check_running_times({0: [given]}, lines)
    assert [(b.required, b.day) for b in got] == [(4.0, 0)]
    got, timed = T.check_running_times({0: [train()], 1: [train()], 2: [train()]}, lines)    # new objects each day
    assert timed == 1 and [b.day for b in got] == [0, 1, 2]
    assert [b.days for b in T._unique(got)] == [(0, 1, 2)]


def test_a_pdf_with_no_headways_is_warned_about(monkeypatch):
    """A PDF that gives no headways (another kind of PDF chosen) is said in the check's warnings, with the file that
    does not look like Timetable Planning Rules (the user run's T5)."""
    import rstools.network.bplan as bplan
    import rstools.statspack.seats as seats
    import rstools.timetable.tpr as tpr
    import rstools.trackmap.route as route
    monkeypatch.setattr(route, "plan_of", lambda xml: NS(locations={"AAA": "Alpha", "BBB": "Beta"}))
    monkeypatch.setattr(route, "trains_on", lambda xml, day: [])
    monkeypatch.setattr(tpr, "read_tpr", lambda pdfs, log: tpr.TPRDoc(files=["C:/x/s4.pdf"]))
    monkeypatch.setattr(seats, "Stations", lambda locations: NS(find=lambda name: set()))
    monkeypatch.setattr(bplan, "load", lambda: NS(between=lambda a, b: []))
    steps = []
    res = T.check("plan.xml", ["C:/x/s4.pdf"], days=[0], progress=lambda f, m: steps.append(m))
    assert res.warnings[0].startswith("'s4.pdf' does not look like Timetable Planning Rules")
    assert res.warnings[1].startswith("No headways (section 5.2.1) were found")
    assert T.notes(res) == res.warnings and "Reading the Timetable Planning Rules..." in steps
    assert T.summary(res) == "" and T.look(res)[0].startswith("Nothing was checked: ")     # (not 'there were none')
    res.unread = ["a", "b"]
    assert T.notes(res)[-1] == "2 headway rows could not be read, so they were not checked (see 'Not checked')."


def test_only_timetable_planning_rules_read_as_tprs(tmp_path):
    """A Section 4 PDF read as a TPR is named in a warning; a TPR is not (its running header names the rules)."""
    import test_timetable as tt
    from rstools.timetable.tpr import not_tpr_warnings, read_tpr
    docs = tt.write_rule_docs(str(tmp_path))
    assert not_tpr_warnings(read_tpr([docs["tpr_new"]])) == []
    got = not_tpr_warnings(read_tpr([docs["s4_new"]]))
    assert len(got) == 1 and got[0].startswith("'s4_new.pdf' does not look like Timetable Planning Rules")
