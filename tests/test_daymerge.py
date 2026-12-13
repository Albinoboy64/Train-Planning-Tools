"""Trains and unit diagrams that could be merged across days (rstools.timetable.daymerge): made-up plans only."""
import os

import pytest

from rstools.timetable import daymerge as dm

MON, TUE, WED, THU, FRI = "NNYNNNNNN", "NNNYNNNNN", "NNNNYNNNN", "NNNNNYNNN", "NNNNNNYNN"
MTW = "NNYYYNNNN"


def leg(o, dep, d, arr, plat=""):
    p = f' depPlat="{plat}"' if plat else ""
    return f'<leg origin="{o}" dep="{dep}" dest="{d}" arr="{arr}"{p}/>'


def train(tid, key, days, legs, plan="L", frm="2027-05-17", until="2027-12-10"):
    return (f'<train id="{tid}" trainKey="{key}" daysRun="{days}" planType="{plan}" validFrom="{frm}" '
            f'validUntil="{until}" bus="false" provisional="false">' + "".join(legs) + "</train>")


def move(tid, key, o, dep, d, arr, coupled=()):
    cp = "".join(f'<coupled position="{i + 1}"><diagram id="{n}"/><depot id="XX"/></coupled>'
                 for i, n in enumerate(coupled))
    return (f'<diagMovement><journey origin="{o}" dep="{dep}" dest="{d}" arr="{arr}">'
            f'<activity trainid="{tid}" trainKey="{key}"/>{cp}</journey></diagMovement>')


def diagram(num, days, moves, note=""):
    text = f"<text>{note}</text>" if note else ""
    return (f'<unitDiagram id="{num}" type="L" daysrun="{days}"><depot id="XX"/><res id="377/4"/>{text}<details>'
            + "".join(moves) + "</details></unitDiagram>")


A01 = [leg("BRGHTN", "07:00:00", "VICTRIC", "08:00:00", "4")]


def write_xml(path):
    """1A01XX is the same on TO, WO and ThO; 1A02XX's MO and TO versions leave from different platforms; 1C01XX runs
    MTWO as one train. Diagram XX1 works 1A01XX each day (its note naming the next day's diagram); XX3 works 1A02XX
    (so it cannot be merged while 1A02XX differs); XX4 works 1C01XX, coupled to another unit on WO only."""
    trains = [train("1A01XX", "1", TUE, A01), train("1A01XX", "2", WED, A01), train("1A01XX", "3", THU, A01),
              train("1A02XX", "4", MON, [leg("VICTRIC", "09:00:00", "BRGHTN", "10:00:00", "15")]),
              train("1A02XX", "5", TUE, [leg("VICTRIC", "09:00:00", "BRGHTN", "10:00:00", "16")]),
              train("1C01XX", "6", MTW, [leg("BRGHTN", "11:00:00", "LEWES", "11:20:00")])]
    diagrams = [diagram("1", d, [move("1A01XX", k, "BRGHTN", "07:00:00", "VICTRIC", "08:00:00")], f"XX2 06+00{n}")
                for d, k, n in ((TUE, "1", "WO"), (WED, "2", "ThO"), (THU, "3", "FO"))]
    diagrams += [diagram("3", d, [move("1A02XX", k, "VICTRIC", "09:00:00", "BRGHTN", "10:00:00")])
                 for d, k in ((MON, "4"), (TUE, "5"))]
    diagrams += [diagram("4", d, [move("1C01XX", "6", "BRGHTN", "11:00:00", "LEWES", "11:20:00", c)])
                 for d, c in ((MON, ()), (TUE, ()), (WED, ("XX4", "XX9")))]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write('<diagramExchange startdate="2027-05-16" enddate="2027-12-11"><trainList>' + "".join(trains)
                 + '</trainList><locationList><location tiploc="BRGHTN" longDesc="Brighton"/>'
                 + '<location tiploc="VICTRIC" longDesc="London Victoria"/></locationList><unitDiagramList>'
                 + "".join(diagrams) + "</unitDiagramList></diagramExchange>")
    return str(path)


def _vleg(path_id, order, frm, to, start, end, plat="", line=""):
    r = [""] * 33
    r[0], r[1], r[2], r[3], r[4] = "04", path_id, str(order), frm, to
    r[9], r[11], r[19], r[21], r[26] = str(end), str(start), plat, line, "S"
    r[27], r[28] = path_id, "WG"                    # (an edit stamp and user: not compared)
    return ",".join(r)


def _vtrain(tid, path_id, bits, line="", stamp="20260720110801"):
    h = [""] * 86
    h[0], h[1], h[2], h[3], h[6], h[12], h[13] = "01", f"{tid:<8}", "20270517", "L", path_id, "20271210", str(bits)
    h[11], h[46], h[47], h[72], h[60] = "375", "EMU", "100", stamp, path_id
    return [",".join(h), _vleg(path_id, 1, "BRGHTN", "VICTRIC", 25200, 28800, "4", line)]


def write_vpt(path):
    """1A01XX on TO and WO the same in every detail (but Attune's keys and edit stamps); on ThO on another line."""
    rows = (_vtrain("1A01XX", "1", 4) + _vtrain("1A01XX", "2", 8, stamp="20261104102622")
            + _vtrain("1A01XX", "3", 16, line="SL"))
    with open(path, "w", encoding="latin-1", newline="") as fh:
        fh.write("\r\n".join(["00,VoyagerPlanTrainExport,2,20261126152819,AA,20270516,20271211,", *rows]) + "\r\n")
    return str(path)


def make_smoke(folder):
    """The exe smoke test's files (build_windows.bat, the workflow): plan.xml and plan.vpt."""
    os.makedirs(folder, exist_ok=True)
    write_xml(os.path.join(folder, "daymerge.xml"))
    write_vpt(os.path.join(folder, "daymerge.vpt"))


def _named(groups):
    return [(g.versions[0].name, [dm.days_text(v.days) for v in g.versions], dm.days_text(g.days)) for g in groups]


def test_the_same_train_and_diagram_on_separate_days_are_found(tmp_path):
    found = dm.find(write_xml(tmp_path / "p.xml"))
    assert _named(found.trains) == [("1A01XX", ["TO", "WO", "ThO"], "TWThO")]
    assert _named(found.diagrams) == [("XX1", ["TO", "WO", "ThO"], "TWThO"), ("XX4", ["MO", "TO"], "MTO")]
    xx1 = found.diagrams[0]
    assert xx1.needs == ["1A01XX"]                       # (its trains are separate versions, merged with it)
    assert dm.merged_notes(xx1.versions) == ["XX2 06+00WThFO"]
    assert found.diagrams[1].needs == []                 # (1C01XX is one train already)
    near = {(n.a.name, dm.days_text(n.a.days), dm.days_text(n.b.days)): n.differs for n in found.near}
    assert near[("1A02XX", "MO", "TO")] == ["platforms"]
    assert near[("XX4", "MO", "WO")] == ["units coupled"]
    blocked = [(n.a.name, n.differs) for n in found.blocked]
    assert blocked == [("XX3", ["its trains differ: 1A02XX (platforms)"])]


def test_the_vpt_compares_every_detail_but_stamps_and_keys(tmp_path):
    found = dm.find(write_xml(tmp_path / "p.xml"), write_vpt(tmp_path / "p.vpt"))
    assert _named(found.trains) == [("1A01XX", ["TO", "WO"], "TWO")]
    assert [(n.a.name, dm.days_text(n.b.days), n.differs) for n in found.near if n.kind == "Train"] == [
        ("1A01XX", "ThO", ["lines"]), ("1A01XX", "ThO", ["lines"])]
    assert all("formation" in v.parts for v in found.trains[0].versions)      # (from the XML's diagrams)
    alone = dm.find("", write_vpt(tmp_path / "q.vpt"))
    assert _named(alone.trains) == [("1A01XX", ["TO", "WO"], "TWO")] and not alone.diagrams


def test_versions_in_other_weeks_or_on_the_same_day_are_not_merged(tmp_path):
    trains = [train("1A01XX", "1", TUE, A01), train("1A01XX", "2", WED, A01, frm="2027-06-02"),
              train("1B01XX", "3", MTW, A01), train("1B01XX", "4", WED, A01)]
    p = tmp_path / "w.xml"
    p.write_text('<diagramExchange startdate="2027-05-16" enddate="2027-12-11"><trainList>' + "".join(trains)
                 + "</trainList></diagramExchange>", encoding="utf-8")
    found = dm.find(str(p))
    assert found.trains == []
    assert [(n.a.name, n.differs) for n in found.near] == [("1A01XX", ["dates"])]


def test_days_are_written_as_planners_write_them():
    assert [dm.days_text(d) for d in ({0, 1, 2, 3, 4}, {1, 2, 3, 4}, {0, 1, 2, 3}, set(range(6)), {1, 2, 3},
                                       {0, 4}, {6})] == ["SX", "MSX", "FSX", "SuX", "TWThO", "MFO", "SuO"]


def test_the_workbook_and_its_summary(tmp_path):
    import openpyxl
    res = dm.run(write_xml(tmp_path / "Plan.xml"), "", str(tmp_path))
    assert res.path == str(tmp_path / "Plan \u2013 days that could merge.xlsx")
    assert res.summary.startswith("Could be merged across days: 1 train (3 versions) and 2 diagrams (5 versions), "
                                  "which would leave 5 fewer in Attune.")
    wb = openpyxl.load_workbook(res.path)
    assert wb.sheetnames == ["Trains", "Diagrams", "Nearly the same"]
    assert [c.value for c in wb["Trains"][2]] == ["1A01XX", "L", "Brighton", "London Victoria", "07:00",
                                                 "TO, WO, ThO", "TWThO", 3, "377/4"]
    assert [c.value for c in wb["Diagrams"][2]][:5] == ["XX1", "377/4", "L", "TO, WO, ThO", "TWThO"]
    assert wb["Diagrams"]["I2"].value == "1A01XX" and wb["Diagrams"]["J2"].value == "XX2 06+00WThFO"
    again = dm.run(write_xml(tmp_path / "Plan.xml"), "", str(tmp_path))
    assert again.path.endswith("Plan \u2013 days that could merge (2).xlsx")       # (never over an earlier one)


def test_bad_inputs_are_refused(tmp_path):
    with pytest.raises(dm.DayMergeError, match="Choose the plan's Attune XML"):
        dm.run("", "", str(tmp_path))
    bad = tmp_path / "bad.xml"
    bad.write_text("<diagramExchange><train", encoding="utf-8")
    with pytest.raises(dm.DayMergeError, match="could not be read as an Attune XML"):
        dm.run(str(bad), "", str(tmp_path))
    with pytest.raises(dm.DayMergeError, match="not an Attune Voyager"):
        dm.run("", str(bad), str(tmp_path))


def test_the_command_line(tmp_path, capsys):
    import TrainPlanningTools as cli
    make_smoke(str(tmp_path))
    cli.main(["day-merge", "--xml", str(tmp_path / "daymerge.xml"), "--vpt", str(tmp_path / "daymerge.vpt"),
              "--out", str(tmp_path), "--name", "merge"])
    assert (tmp_path / "merge.xlsx").is_file() and "Could be merged across days" in capsys.readouterr().out
    with pytest.raises(SystemExit) as caught:
        cli.main(["day-merge", "--xml", str(tmp_path / "daymerge.vpt")])
    assert caught.value.code == 2 and "--xml takes .xml files" in capsys.readouterr().err


def test_the_task_in_the_rules(tmp_path):
    from rstools.timetable import choices
    x, v = write_xml(tmp_path / "Plan.xml"), write_vpt(tmp_path / "Plan.vpt")
    assert choices.drop_route([x, v], choices.DAYMERGE) == "daymerge"
    assert choices.place_daymerge([v, x]).files == {"xml": x, "vpt": v}
    assert choices.check_daymerge({"xml": "", "vpt": ""}).startswith("Choose")
    assert choices.check_daymerge({"xml": x, "vpt": ""}) == ""
    assert "could not be found" in choices.check_daymerge({"xml": x, "vpt": str(tmp_path / "gone.vpt")})
    state = {**choices.defaults(), "mode": choices.DAYMERGE, "dm_xml": x}
    assert choices.name_hint(choices.DAYMERGE, "", "", "", "", state) == "Plan \u2013 days that could merge"
    assert choices.layout(choices.DAYMERGE, "timetables").section == "daymerge"
    assert x in choices.files_in_state(state)
