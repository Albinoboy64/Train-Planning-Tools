"""How day versions of trains and unit diagrams compare (rstools.timetable.daymerge), and the merge check's use of
it with a VPT and its near misses (rstools.statspack.merges): made-up plans only."""
import os

import pytest

import vpt_fixture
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
    return vpt_fixture.row(vpt_fixture.LEG, {0: "04", 1: path_id, 2: str(order), 3: frm, 4: to, 9: str(end),
                                             11: str(start), 19: plat, 21: line, 26: "S",
                                             27: path_id, 28: "WG"})     # (an edit stamp and user: not compared)


def _vtrain(tid, path_id, bits, line="", stamp="20260720110801"):
    head = vpt_fixture.row(vpt_fixture.TRAIN, {0: "01", 1: f"{tid:<8}", 2: "20270517", 3: "L", 6: path_id, 11: "375",
                                               12: "20271210", 13: str(bits), 46: "EMU", 47: "100", 60: path_id,
                                               72: stamp})
    return [head, _vleg(path_id, 1, "BRGHTN", "VICTRIC", 25200, 28800, "4", line)]


def write_vpt(path):
    """1A01XX on TO and WO the same in every detail (but Attune's keys and edit stamps); on ThO on another line."""
    rows = (_vtrain("1A01XX", "1", 4) + _vtrain("1A01XX", "2", 8, stamp="20261104102622")
            + _vtrain("1A01XX", "3", 16, line="SL"))
    return vpt_fixture.write(path, "20270516", "20271211", rows)


def make_smoke(folder):
    """The exe smoke test's files (build_windows.bat, the workflow): daymerge.xml and daymerge.vpt, for the merge
    check with a VPT."""
    os.makedirs(folder, exist_ok=True)
    write_xml(os.path.join(folder, "daymerge.xml"))
    write_vpt(os.path.join(folder, "daymerge.vpt"))


def _code(days):
    from rstools.days import only_code
    return only_code(set(days))


def _named(groups):
    return [(g.versions[0].name, [_code(v.days) for v in g.versions]) for g in groups]


def _near(near):
    return {(n.a.name, _code(n.a.days), _code(n.b.days)): n.differs for n in near}


def test_the_same_train_and_diagram_on_separate_days_are_grouped(tmp_path):
    trains, diagrams, formation, keys, names = dm.read_xml(write_xml(tmp_path / "p.xml"))
    groups, near = dm.groups_of(trains, "Train")
    assert _named(groups) == [("1A01XX", ["TO", "WO", "ThO"])]
    assert _near(near) == {("1A02XX", "MO", "TO"): ["platforms"]}
    dgroups, dnear = dm.groups_of(diagrams, "Diagram", fleet=True)
    assert _named(dgroups) == [("XX1", ["TO", "WO", "ThO"]), ("XX3", ["MO", "TO"]), ("XX4", ["MO", "TO"])]
    assert _near(dnear)[("XX4", "MO", "WO")] == ["units coupled"]
    assert names["BRGHTN"] == "Brighton" and formation["1"] == (("BRGHTN", "VICTRIC", "377/4"),)
    assert keys[("1A01XX", frozenset({1}))] == "1"


def test_a_day_code_in_a_note_is_not_a_difference():
    assert dm.code_free("XX2 06+00WO")[0] == dm.code_free("XX2 06+00ThO")[0]
    assert dm.code_free("XX2 06+00WO")[1] == ("WO",)
    assert dm.code_free("Stops at HOVE")[1] == ()                        # (no day code in it)


def test_the_vpt_compares_every_detail_but_stamps_and_keys(tmp_path):
    _t, _d, formation, keys, _n = dm.read_xml(write_xml(tmp_path / "p.xml"))
    trains = dm.read_vpt(write_vpt(tmp_path / "p.vpt"), formation, keys)
    groups, near = dm.groups_of(trains, "Train")
    assert _named(groups) == [("1A01XX", ["TO", "WO"])]
    assert [(n.a.name, _code(n.b.days), n.differs) for n in near] == [("1A01XX", "ThO", ["lines"]),
                                                                       ("1A01XX", "ThO", ["lines"])]
    assert all("formation" in v.parts for v in groups[0].versions)       # (from the XML's diagrams)


def test_versions_in_other_weeks_or_on_the_same_day_are_not_merged(tmp_path):
    trains = [train("1A01XX", "1", TUE, A01), train("1A01XX", "2", WED, A01, frm="2027-06-02"),
              train("1B01XX", "3", MTW, A01), train("1B01XX", "4", WED, A01)]
    p = tmp_path / "w.xml"
    p.write_text('<diagramExchange startdate="2027-05-16" enddate="2027-12-11"><trainList>' + "".join(trains)
                 + "</trainList></diagramExchange>", encoding="utf-8")
    groups, near = dm.groups_of(dm.read_xml(str(p))[0], "Train")
    assert groups == []
    assert [(n.a.name, n.differs) for n in near] == [("1A01XX", ["dates"])]


def test_a_vpt_that_cannot_be_read_is_refused(tmp_path):
    bad = tmp_path / "bad.vpt"
    bad.write_text("<diagramExchange><train", encoding="utf-8")
    with pytest.raises(dm.DayMergeError, match="not an Attune Voyager"):
        dm.read_vpt(str(bad), {}, {})


def test_the_merge_check_compares_the_vpt_and_lists_the_near_misses(tmp_path):
    """The day merge task's VPT details and near misses, moved into the merge check (stage 1 of the plan to 5.0):
    weekday versions only, and pairs a merge already puts together left out."""
    import openpyxl

    from rstools.berthing.xmlread import read_xml
    from rstools.statspack import merges as M
    x = write_xml(tmp_path / "Plan.xml")
    v = write_vpt(tmp_path / "Plan.vpt")
    plain = M.find(read_xml(x), turns=[])
    assert [(t.headcode, [M.days_code(d) for d in t.days]) for t in plain.trains] == [("1A01XX", ["TO", "WO", "ThO"])]

    def nearly(found):
        return {(n.name, *(_code(d) for d in n.days)): n.what for n in found.near}
    near = nearly(plain)
    assert near[("1A02XX", "MO", "TO")] == "Platforms only" and ("XX4", "MO", "TO") not in near
    full = M.find(read_xml(x), turns=[], vpt=v)
    assert [(t.headcode, [M.days_code(d) for d in t.days]) for t in full.trains] == [("1A01XX", ["TO", "WO"])]
    assert nearly(full)[("1A01XX", "TO", "ThO")] == "Lines only"
    with pytest.raises(M.MergeError, match="not an Attune Voyager"):
        M.find(read_xml(x), turns=[], vpt=x)
    path, summary = M.run(x, str(tmp_path), "check", turns=[], vpt=v)
    wb = openpyxl.load_workbook(path)
    assert "Nearly the same" in wb.sheetnames and wb["Summary"]["B4"].value == "Plan.xml and Plan.vpt"
    rows = [r for r in wb["Nearly the same"].iter_rows(min_row=4, values_only=True) if r[0]]
    assert ("Train", "1A01XX", "TO, ThO", "Lines only") in [(r[0], r[1], r[4], r[7]) for r in rows]


def test_the_command_line(tmp_path, capsys):
    import TrainPlanningTools as cli
    make_smoke(str(tmp_path))
    cli.main(["merge-check", str(tmp_path / "daymerge.xml"), "--vpt", str(tmp_path / "daymerge.vpt"),
              "--out", str(tmp_path), "--name", "merge"])
    assert (tmp_path / "merge.xlsx").is_file() and "1 train merge" in capsys.readouterr().out
    with pytest.raises(SystemExit) as caught:
        cli.main(["merge-check", str(tmp_path / "daymerge.xml"), "--vpt", str(tmp_path / "daymerge.xml")])
    assert caught.value.code == 2 and "--vpt takes .vpt files" in capsys.readouterr().err


def test_a_vpt_dropped_on_the_merge_check_goes_to_its_vpt_box(tmp_path):
    """Stock Tools' task since 5.0.8 (the Stats Pack's before): an XML and a VPT dropped on its boxes go to their
    own box, and each box is checked."""
    import os
    from cwn_compare import stock_checks, stock_drop
    from cwn_compare.options import Options
    from cwn_compare.stock_specs import BERTH_MODES
    from rstools.dropping import Slot, route_drop
    x, v = write_xml(tmp_path / "Plan.xml"), write_vpt(tmp_path / "Plan.vpt")
    slots = [Slot("", lambda p, e=stock_drop.BOX_TYPES[kind]: p.lower().endswith(e), key=i)
             for i, (_l, kind) in enumerate(BERTH_MODES["merges"][1])]
    route_drop([x, v], slots, None)
    assert [s.text for s in slots] == [x, v, ""]
    o = Options(mode="merges")
    assert "could not be found" in stock_checks.berthing(o, [x, os.path.join(str(tmp_path), "no.vpt"), ""])
    assert stock_checks.berthing(o, [x, "", ""]) == ""


def test_versions_that_differ_only_in_their_uid_are_the_same_and_an_rsid_is_named(tmp_path):
    """Each day version of a train has a UID of its own, so it says nothing of the train (5.0.92)."""
    from test_vptedit import train as vpt_train
    from test_vptedit import write as vpt_write
    one, two = (vpt_train("1A01BT", key, days=days) for key, days in (("101", 2), ("102", 4)))      # (UIDs P101, P102)
    versions = dm.read_vpt(vpt_write(tmp_path, one, two), {}, {})
    groups, near = dm.groups_of(versions, "Train")
    assert [len(g.versions) for g in groups] == [2] and not near
    parts = dm.vpt_parts(["01"] + [str(n) for n in range(1, 90)], [])
    assert parts["RSID"] == [(35, "35")] and [at for at, _v in parts["service code"]] == [36, 78]
