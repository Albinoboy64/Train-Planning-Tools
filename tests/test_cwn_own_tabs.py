"""Combine the CWNs of timetable periods, Own tabs layout (5.0.50): what Split a CWN by date made, from the window's
job and both commands, and the saved settings of the task it was."""
import json
import os
import queue
import zipfile

import pytest
from test_cli import _run
from test_nextday import split_plan, write_cwn

from cwn_compare import stock_checks, stock_jobs, stock_state
from cwn_compare.datesplit import split_cwn
from cwn_compare.options import Options
from rstools import retired

OWN = {"layout": "own"}


@pytest.fixture
def files(tmp_path):
    (tmp_path / "split.xml").write_text(split_plan())
    write_cwn(str(tmp_path / "cwn.xlsx"))
    return str(tmp_path / "cwn.xlsx"), str(tmp_path / "split.xml")


def _parts(path):
    """A workbook's parts, without the times it was made."""
    with zipfile.ZipFile(path) as z:
        return {n: z.read(n) for n in z.namelist() if n != "docProps/core.xml"}


def _job(o, boxes):
    q = queue.Queue()
    stock_jobs.berthing("cwn_periods", stock_checks.berthing_files(o, boxes), o, q)
    said = []
    while not q.empty():
        said.append(q.get())
    assert not [m for m in said if m[0] == "error"], said


CHOICES = [({}, {}, []),
           ({"berth_short_weeks": True}, {"short_weeks": True}, ["--short-weeks"]),
           ({"berth_split_files": True}, {"separate": True}, ["--each-split"]),
           ({"berth_calendar": True}, {"calendar": True}, ["--calendar"]),
           ({"berth_only_changed": True, "colour": "92D050"}, {"only_changed": True, "colour": "92D050"},
            ["--only-changed", "--colour", "92D050"])]


@pytest.mark.parametrize("ticks, args, flags", CHOICES)
def test_every_choice_gives_the_split_cwn(files, tmp_path, ticks, args, flags):
    cwn, xml = files
    outs = {k: tmp_path / k for k in ("engine", "job", "periods", "split")}
    for folder in outs.values():
        folder.mkdir()
    split_cwn(cwn, [xml], str(outs["engine"]), "x", **{"colour": "FFFF00", **args})
    o = Options(mode="cwn_periods", output_dir=str(outs["job"]), output_name="x", cwn_tools=dict(OWN),
                **{"colour": "FFFF00", **ticks})
    _job(o, [cwn, "", xml, "", ""])
    _run(["cwn-periods", cwn, "--xml", xml, "--layout", "own", *flags, "--out", str(outs["periods"]), "--name", "x"])
    _run(["cwn-split", cwn, "--xml", xml, *flags, "--out", str(outs["split"]), "--name", "x"])
    made = {k: {n: _parts(folder / n) for n in os.listdir(folder)} for k, folder in outs.items()}
    assert made["engine"] and len(made["engine"]) == (2 if "separate" in args else 1)
    assert made["job"] == made["engine"] and made["periods"] == made["engine"] and made["split"] == made["engine"]


def test_the_stp_xml_goes_with_the_xml(files, tmp_path):
    """The STP XML's trains take the place of the base's, as on Split's STP box."""
    cwn, xml = files
    stp = tmp_path / "stp.xml"
    stp.write_text(split_plan())
    for name in ("engine", "job"):
        (tmp_path / name).mkdir()
    split_cwn(cwn, [xml, str(stp)], str(tmp_path / "engine"), "x", colour="FFFF00")
    _job(Options(mode="cwn_periods", output_dir=str(tmp_path / "job"), output_name="x", colour="FFFF00",
                 cwn_tools=dict(OWN)), [cwn, "", xml, "", str(stp)])
    assert _parts(tmp_path / "job" / "x.xlsx") == _parts(tmp_path / "engine" / "x.xlsx")


def test_files_in_boxes_the_layout_does_not_use_are_left_out(files):
    cwn, xml = files
    o = Options(mode="cwn_periods", cwn_tools=dict(OWN))
    boxes = [cwn, "later.xlsx", xml, "vpt.zip", "stp.xml"]
    assert stock_checks.berthing_files(o, boxes) == [cwn, "", xml, "", "stp.xml"]
    o.cwn_tools = {"layout": "separate"}
    assert stock_checks.berthing_files(o, boxes) == [cwn, "later.xlsx", xml, "vpt.zip", ""]
    o.cwn_tools = dict(OWN)
    problem = stock_checks.berthing(o, [cwn, "", "", "", ""])
    assert str(problem).startswith("Choose the Attune XML the CWN was made from")


def test_the_old_command_says_which_to_use(files, tmp_path):
    cwn, xml = files
    _code, out, err = _run(["cwn-split", cwn, "--xml", xml, "--out", str(tmp_path), "--name", "old"])
    assert "cwn-periods CWN.xlsx --xml PLAN.xml" in err and "--layout own" in err and "Note: cwn-split" not in out
    _code, _out, err = _run(["cwn-periods", cwn, "--xml", xml, "--layout", "own", "--out", str(tmp_path)])
    assert "cwn-split" not in err


@pytest.mark.parametrize("extra", [["--short-weeks"], ["--each-split"], ["--calendar"], ["--only-changed"],
                                   ["--colour", "Yellow"], ["--stp", "s.xml"]])
def test_own_tabs_choices_are_refused_with_another_layout(files, extra):
    cwn, xml = files
    code, _out, err = _run(["cwn-periods", cwn, "--xml", xml, *extra])
    assert code == 2 and extra[0] in err and "own" in err


def test_comparing_choices_and_later_cwns_are_refused_with_own_tabs(files):
    cwn, xml = files
    for argv in ([cwn, cwn, "--xml", xml], [cwn, "--xml", xml, "--names", "A", "B"], [cwn]):
        code, _out, err = _run(["cwn-periods", *argv, "--layout", "own"])
        assert code == 2 and err, argv


# ------------------------------------------------------------------------------------ saved settings of the old task
def test_saved_settings_for_split_open_combine_with_the_same_files_and_choices():
    old = {"mode": "cwn_split", "berth_files": {"cwn_split": ["C:/c.xlsx", "C:/p.xml", "C:/s.xml"]},
           "berth_short_weeks": True, "berth_calendar": True, "berth_split_files": True, "berth_only_changed": True,
           "colour": "92D050", "output_name": "mine", "cwn_tools": {"days": "SO", "layout": "separate"}}
    o = stock_state.options_from_state(old, Options())
    assert (o.mode, o.output_name, o.colour) == ("cwn_periods", "mine", "92D050")
    assert o.berth_files["cwn_periods"] == ["C:/c.xlsx", "", "C:/p.xml", "", "C:/s.xml"]
    assert "cwn_split" not in o.berth_files
    assert o.cwn_tools["layout"] == "own" and o.cwn_tools["days"] == "SO"
    assert o.berth_short_weeks and o.berth_calendar and o.berth_split_files and o.berth_only_changed
    assert stock_state.files_in_state(old) == ["C:/c.xlsx", "C:/p.xml", "C:/s.xml"]
    assert old["berth_files"] == {"cwn_split": ["C:/c.xlsx", "C:/p.xml", "C:/s.xml"]}         # (not changed itself)


def test_a_settings_file_with_split_chosen_opens_combine(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"mode": "cwn_split", "berth_files": {"cwn_split": ["c.xlsx", "p.xml", ""]}}))
    o = Options.load(str(path))
    assert (o.mode, o.cwn_tools["layout"]) == ("cwn_periods", "own")
    assert o.berth_files["cwn_periods"] == ["c.xlsx", "", "p.xml", "", ""]


def test_combines_own_files_are_kept_where_another_task_was_chosen():
    s = {"mode": "compare", "berth_files": {"cwn_split": ["c.xlsx", "p.xml", ""], "cwn_periods": ["a", "b", "", ""]},
         "cwn_tools": {"layout": "separate"}}
    now = retired.carried_over(s)
    assert (now["mode"], now["cwn_tools"], now["berth_files"]) == (
        "compare", {"layout": "separate"}, {"cwn_periods": ["a", "b", "", ""]})
    free = retired.carried_over({**s, "berth_files": {"cwn_split": ["c.xlsx", "p.xml", ""]}})
    assert free["berth_files"]["cwn_periods"] == ["c.xlsx", "", "p.xml", "", ""]
    assert free["cwn_tools"]["layout"] == "own" and free["mode"] == "compare"


@pytest.mark.parametrize("broken", [None, "x", {"cwn_split": None}, {"cwn_split": [1, None]}, {"cwn_split": "a"}])
def test_damaged_saved_boxes_do_not_stop_the_task_opening(broken):
    o = stock_state.options_from_state({"mode": "cwn_split", "berth_files": broken}, Options())
    assert o.mode == "cwn_periods"


def test_the_page_shows_the_layouts_own_boxes_and_choices(main_window, files):
    pytest.importorskip("PySide6")
    window = main_window()
    window.show_tool("stock")
    tab = window.page("stock")
    tab.set_mode("cwn_periods")
    boxes = tab.berth_boxes["cwn_periods"]
    choose = tab.period_layout
    choose.setCurrentIndex(choose.findData("separate"))
    assert [b.isVisibleTo(tab) for b in boxes] == [True, True, True, True, False]
    assert not tab.calendar.isVisibleTo(tab) and not tab.colour_row.isVisibleTo(tab)
    choose.setCurrentIndex(choose.findData("own"))
    assert [b.isVisibleTo(tab) for b in boxes] == [True, False, True, False, True]
    assert tab.calendar.isVisibleTo(tab) and tab.colour_row.isVisibleTo(tab)
    window.opts.saved["mine"] = {"tab": 0, "name": "Mine", "state": {
        "mode": "cwn_split", "berth_files": {"cwn_split": [files[0], files[1], ""]}, "berth_calendar": True}}
    choose.setCurrentIndex(choose.findData("merged"))
    window.load_saved("mine", run=False)
    assert tab.mode() == "cwn_periods" and choose.currentData() == "own" and tab.calendar.isChecked()
    assert boxes[0].text().endswith("cwn.xlsx") and boxes[2].text().endswith("split.xml")
