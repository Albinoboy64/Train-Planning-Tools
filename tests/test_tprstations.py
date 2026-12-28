"""The TPR check's station checks (rstools.timetable.tprstations, 5.0.52), on a made-up plan and a made-up TPR.

The plan, Mondays to Fridays: at Brighton platform 4 a 377/4 turns round in 6 minutes (07:00 to 07:06), in 8 (09:00 to
09:08) and in 12 (11:00 to 11:12); at London Victoria platform 15 an empty train arrives 3 minutes after 2V01 has left;
1L01 calls at Haywards Heath platform 1 as two 377/4s. The TPR (all of it invented) gives 11 minutes at Brighton
off one line and 7½* off the other, 5* at Victoria's platform 15, and 97 metres at Haywards Heath's platform 1."""
import os
import sys

import openpyxl
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import test_berthing as B
from rstools.timetable import engine, tprcheck, tprstations as S
from rstools.trackmap import lengths as TL

WEEKDAYS = "NNYYYYYNN"
LINES = [                                       # (font size, bold, text) of the made-up TPR
    (12, True, "Brighton"),
    (10, True, "Minimum Turnround – Passenger Services"),
    (10, False, "Trains off the Quillby line 11"),
    (10, False, "Trains off the Thornwick line 7½*"),
    (10, False, "* 5½ minutes will do for a train"),
    (10, False, "that began at Thornwick"),
    (12, True, "London Victoria (Central)"),
    (10, True, "Platform Re-occupation"),
    (10, False, "Platforms 2 to 5 and 14 to 16 5*"),
    (10, False, "* 2 minutes on a day in June"),
    (12, True, "Haywards Heath"),
    (10, True, "Platform Re-occupation"),
    (10, False, "All Platforms 8"),
    (14, True, "5.4.2 Platform Lengths"),
    (12, True, "Haywards Heath"),
    (10, True, "Platform Direction Length"),
    (10, False, "1 Up 97"),
]


def write_station_tpr(path):
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    from reportlab.pdfgen import canvas
    pdfmetrics.registerFont(TTFont("VeraBd", "VeraBd.ttf"))      # (reportlab's own; a font in the file, as the reader
    #                                                              tells bold by its weight)
    c = canvas.Canvas(path, pagesize=(595, 842))
    c.setFont("Helvetica", 10)
    c.drawString(40, 820, "NETWORK RAIL Timetable Planning Rules Version: 4.0")
    y = 780
    for size, bold, text in LINES:
        c.setFont("VeraBd" if bold else "Helvetica", size)
        c.drawString(40, y, text)
        y -= 22
    c.showPage()
    c.save()
    return path


def write_plan(path):
    def leg(a, dep, b, arr, pa, pb):
        return (a, dep + ":00", b, arr + ":00", pa, pb)
    trains, diagrams = [], []

    def work(num, moves):
        """A 377/4's day (or, with a tuple of numbers, theirs coupled): (headcode, its legs)."""
        nums = num if isinstance(num, tuple) else (num,)
        made = []
        for tid, legs in moves:
            key = str(len(trains) + 1)
            trains.append(B.train(tid, key, legs, WEEKDAYS))
            made.append((legs[0][0], legs[0][1], legs[-1][2], legs[-1][3], tid, key,
                         list(nums) if len(nums) > 1 else []))
        diagrams.extend(B.diagram(n, "377/4", made, "Stabld", days=WEEKDAYS) for n in nums)
    for n, (arr, dep) in enumerate((("07:00", "07:06"), ("09:00", "09:08"), ("11:00", "11:12")), 1):
        hour = int(arr[:2])
        work(n, [(f"1B0{n}BS", [leg("HYWRDSH", f"{hour - 1:02d}:40", "BRGHTN", arr, "3", "4")]),
                 (f"1A0{n}BS", [leg("BRGHTN", dep, "HYWRDSH", f"{hour:02d}:30", "4", "2")])])
    work(4, [("2V01BS", [leg("VICTRIC", "14:00", "HYWRDSH", "14:50", "15", "3")])])
    work(5, [("5V02BS", [leg("HYWRDSH", "13:10", "VICTRIC", "14:03", "2", "15")])])
    work((6, 7), [("1L01BS", [leg("BRGHTN", "16:00", "HYWRDSH", "16:15", "5", "1"),
                              leg("HYWRDSH", "16:16", "VICTRIC", "17:00", "1", "10")])])
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(B.xml(trains, diagrams))
    return path


def make_smoke(folder):
    """The smoke list's station checks: the made-up plan and TPR."""
    write_plan(os.path.join(folder, "stations.xml"))
    write_station_tpr(os.path.join(folder, "stations_tpr.pdf"))


@pytest.fixture
def files(tmp_path, monkeypatch):
    monkeypatch.setenv("TPT_DATA_DIR", str(tmp_path / "data"))
    make_smoke(str(tmp_path))
    return str(tmp_path / "stations.xml"), str(tmp_path / "stations_tpr.pdf")


def _parsed(*lines):
    return {s.name: s for s in TL.parse_lines([(0, float(size), bold, text) for size, bold, text in lines])}


def test_the_tprs_notes_are_kept_by_their_marks_and_all_platforms_is_read():
    got = _parsed(*LINES)
    assert got["Brighton"].turns[1] == ("Trains off the Thornwick line 7½*", 7.5)
    assert got["Brighton"].turn_notes == {"*": "5½ minutes will do for a train that began at Thornwick"}
    assert got["London Victoria (Central)"].reoccupy_notes == {"*": "2 minutes on a day in June"}
    assert got["Haywards Heath"].reoccupy == [("All Platforms 8", 8.0)]
    assert TL.reoccupy_minutes("Platforms 3 and 4") is None and TL.reoccupy_minutes("Platform 9") is None
    assert TL.note_for("Up to 9 cars 14**", {"*": "one", "**": "two"}) == "two"
    assert TL.note_for("Up to 9 cars 14", {"*": "one"}) == ""


def test_what_is_under_the_tprs_figures_is_listed(files):
    xml, pdf = files
    got = S.check(xml, [pdf])
    (turn,) = got.turns                                             # (8 minutes is between 7½ and 11: counted only)
    assert (turn.place, turn.other, turn.train, turn.needs, turn.given) == ("Brighton", "1B01", "1A01", 7.5, 6.0)
    assert turn.note.startswith("5½ minutes will do") and turn.days == {0, 1, 2, 3, 4}
    assert (got.turns_checked, got.turns_unsure) == (3, 1)
    (back,) = got.reoccupied
    assert (back.plat, back.other, back.train, back.needs, back.given) == ("15", "2V01BS", "5V02BS", 5.0, 3.0)
    (long,) = got.long
    assert (long.place, long.plat, long.needs, long.units, long.trains) == ("Haywards Heath", "1", 97.0,
                                                                            "377/4 + 377/4", {"1L01"})
    assert S.dates_text(long, got.parts) == "All" and not S.unchecked(got)


def test_the_report_has_the_three_tabs_only_when_asked_for(files, tmp_path):
    xml, pdf = files
    off = engine.run("tprcheck", [xml], [pdf], str(tmp_path), "off")
    on = engine.run("tprcheck", [xml], [pdf], str(tmp_path), "on", station_checks=True)
    plain, more = openpyxl.load_workbook(off.path), openpyxl.load_workbook(on.path)
    assert plain.sheetnames == ["Summary", "Headways", "Running times to check", "Not checked"]
    assert more.sheetnames == plain.sheetnames[:3] + list(S.TABS) + ["Not checked"]
    text = [str(c.value) for r in plain["Summary"].iter_rows() for c in r if c.value is not None]
    assert any("Junction margins, dwells and turnarounds are not checked." in t for t in text)
    text = [str(c.value) for r in more["Summary"].iter_rows() for c in r if c.value is not None]
    assert any("Junction margins and dwells are not checked." in t for t in text)
    assert on.differences == off.differences + 3 and on.check
    assert on.summary.endswith("1 turnaround below the TPR's minimum, 1 platform re-occupied sooner than the TPR's "
                               "margin, 1 train length over a platform's.")
    for fmt in ("pdf", "docx"):
        assert os.path.getsize(engine.run("tprcheck", [xml], [pdf], str(tmp_path), "on", fmt,
                                          station_checks=True).path)


def test_a_station_whose_rows_ran_together_or_are_others_is_not_checked(files, monkeypatch):
    xml, _pdf = files

    def check(*rows):
        st = TL.StationLengths("Brighton", turns=[(w, m) for w, m in rows])
        monkeypatch.setattr("rstools.crowding.tpr_stations", lambda tprs, log=None: {"brighton": st})
        return S.check(xml, ["x.pdf"])
    got = check(("13 minutes to Quillby 14 minutes to Thornwick", 13.0))
    assert not got.turns_checked and "could not be told apart" in got.no_turns["Brighton"]
    got = check(("Off the Quillby line (Hull Trains) 33", 33.0))
    assert not got.turns_checked and "other operators' trains" in got.no_turns["Brighton"]
    assert [what for what, _why in S.unchecked(got)] == ["turnarounds", "platform re-occupations", "train lengths"]
    assert any(r[0] == "Turnarounds" and r[1].startswith("None were checked") for r in S.not_checked(got))


@pytest.mark.parametrize("words, turned, fits", [
    ("Same direction 8", False, True), ("Same direction 8", True, False), ("Opposite direction 9", True, True),
    ("Opposite direction 9", False, False), ("All platforms, a train following on 8", True, False),
    ("Platforms 2 to 5 7½", True, True)])
def test_a_margin_for_one_direction_is_for_such_trains_only(words, turned, fits):
    assert S._direction_fits(words, turned) is fits


def test_trains_running_coupled_or_past_midnight(files, tmp_path, monkeypatch):
    """Two trains timed the same into a platform run coupled, and are not one after the other; a train of the night
    before is on the next day's clock."""
    from types import SimpleNamespace as NS
    call = lambda loc, arr, dep, plat="": NS(loc=loc, arr=arr, dep=dep, plat=plat)
    day = 86400
    trains = {"a": NS(id="1X01", calls=[call("P", None, 3000), call("Q", 3600, 3660, "1"), call("R", 4000, None)]),
              "b": NS(id="1X02", calls=[call("P", None, 3000), call("Q", 3600, 3660, "1"), call("S", 4000, None)]),
              "late": NS(id="1X03", calls=[call("P", None, day - 600), call("Q", day + 3480, day + 3540, "1"),
                                           call("R", day + 4000, None)])}
    units = {k: NS(source=0, moves=[NS(key=k)]) for k in trains}
    part = NS(label="p", units={0: {k: units[k] for k in ("a", "b", "late")}, 1: {k: units[k] for k in "ab"}})
    out = S.StationChecks(parts=["p"])
    rows = S._Rows({"q": TL.StationLengths("Q", reoccupy=[("All platforms 2", 2.0)])}, lambda t: t)
    S._reoccupied([part], lambda t: t, [NS(trains=trains)], rows, out)
    assert sorted((f.other, f.train, f.given, f.days) for f in out.reoccupied) == [
        ("1X03", "1X01", 1.0, {1}), ("1X03", "1X02", 1.0, {1})]
    # past midnight on the last day checked (5.0.74): no next day takes those trains, so they are looked at on
    # their own day; with the next day checked too, they are looked at once, as its night before
    trains["later"] = NS(id="1X04", calls=[call("P", None, day), call("Q", day + 3600, day + 3700, "1"),
                                           call("R", day + 4000, None)])
    units["later"] = NS(source=0, moves=[NS(key="later")])
    for days, want in (((4,), [("1X03", "1X04", 1.0, {4})]), ((4, 5), [("1X03", "1X04", 1.0, {4, 5})]),
                       ((0, 1, 2, 3, 4, 5, 6), [("1X03", "1X04", 1.0, set(range(7)))])):
        part = NS(label="p", units={d: {k: units[k] for k in ("late", "later")} for d in days})
        out = S.StationChecks(parts=["p"])
        S._reoccupied([part], lambda t: t, [NS(trains=trains)], rows, out)
        assert [(f.other, f.train, f.given, f.days) for f in out.reoccupied] == want, days
        # (on the last of two days, the first night's second train is also the one before the last night's first)
        assert out.reoccupied_checked == (2 if days == (4, 5) else 1)


def test_an_xml_with_no_unit_diagrams_still_has_its_headways(tmp_path):
    import test_timetable as tt
    tt.write_rule_docs(str(tmp_path))
    xml = str(tmp_path / "bare.xml")
    tt.write_s4_xml(xml)
    res = tprcheck.check(xml, [str(tmp_path / "tpr_new.pdf")], station_checks=True)
    assert res.stations is not None and "no unit diagrams" in res.stations.problem and res.trains
    assert any("turnarounds" in line for line in tprcheck.look(res))


def test_the_window_and_the_command_line_ask_for_them(files, tmp_path, capsys):
    from rstools.commands.timetable import timetable_cli
    from rstools.timetable import choices
    assert choices.layout("tprcheck", "").stations and not choices.layout("tprs", "").stations
    state = choices.defaults()
    assert state["tpr_stations"] is False
    state["tpr_stations"] = True
    assert choices.from_saved(choices.saved_state(state), choices.defaults())["tpr_stations"] is True
    xml, pdf = files
    timetable_cli(["--tpr-check", xml, "--tpr-pdf", pdf, "--station-checks", "--out", str(tmp_path), "--name", "cli"])
    assert "1 turnaround below" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        timetable_cli(["--tpr", pdf, "--vs-tpr", pdf, "--station-checks"])


def test_a_train_is_checked_against_a_length_given_under_a_part_of_the_station():
    """The TPR check and the crowding check find a platform's length under a side of the station (26 Dec 2026, the
    owner), and none under a place with a similar name. All invented."""
    from types import SimpleNamespace as NS
    from rstools import crowding as CR
    table = {TL.norm_place(n): TL.StationLengths(n, p) for n, p in (
        ("Quillby", {}), ("Quillby (Western)", {"1": 991.0}), ("Quillby Parkway", {"2": 992.0}))}
    name = {"QLLBY": "Quillby (W)"}.__getitem__
    call = [NS(stops=True, loc="QLLBY", crs="ZZZ", plat=p) for p in ("1", "2")]
    parts = [NS(label="All", trains=[NS(stops=call, headcode="9Z99", dep=0, weekdays={0},
                                        classes_at=lambda _i: ["999"])])]
    out = S.StationChecks(parts=["All"])
    S._too_long(parts, name, S._Rows(table, name), {"999": NS(length=1999.0)}, out)
    (long,) = out.long
    assert (long.plat, long.needs, long.given) == ("1", 991.0, 1999.0)
    assert out.no_length == {"Quillby (W) platform 2"}
    assert CR._tpr_platforms(parts, name, table) == {("ZZZ", "1"): 991.0}
