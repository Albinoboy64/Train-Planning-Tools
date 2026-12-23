"""Side by side's Other operators boxes (the berthing chart's round and the Section 4 check) show the one list of
other operators' files every tool shares (Options.other_files, 4.37): a change there goes to Stock Tools, Timing
Tools and the track map, and theirs shows there; Make the report in ... carries the files; a saved setting or
progress naming other files puts them in the list, one naming none leaves it. Synthetic data only; the window tests
are skipped where PySide6 is not installed."""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from rstools.sidebyside import choices
from rstools.sidebyside.specs import FILES


def _exts(mode: str, key: str):
    return next(e for k, _l, e, _m in FILES[mode] if k == key)


def _touch(path) -> str:
    path.write_text("x", encoding="utf-8")
    return str(path)


# ------------------------------------------------------------------------------------------------------ the rules
def test_the_shared_box_of_each_task_and_the_files_it_takes():
    from rstools.timetable import choices as tt
    from rstools.trackmap.otherops import DRAWN
    assert choices.others_box("berth_round") == "tb" == choices.others_box("s4check")
    for mode in ("units", "capacity", "sp_plans", "cwn"):              # (a TRENT box, or none: not the list)
        assert choices.others_box(mode) == "", mode
    assert set(_exts("s4check", "tb")) == set(tt.OTHERS_EXTS)          # what Timing Tools' check takes
    assert set(DRAWN) <= set(_exts("berth_round", "tb"))               # Stock Tools' round takes any in the list
    # a drop on the page (not on the box) still goes where it went before
    assert choices.place_files("berth_round", ["c.pdf"], {}).files == {}
    assert choices.place_files("s4check", ["p.pdf"], {}).files == {"a": "p.pdf"}


def test_a_saved_setting_names_other_files_or_leaves_the_list():
    assert choices.saved_others("s4check", {"tb": "a.vpt ; b.xml ; a.vpt"}) == ["a.vpt", "b.xml"]
    assert choices.saved_others("berth_round", {"tb": ""}) == [] and choices.saved_others("berth_round", {}) == []
    assert choices.saved_others("units", {"tb": "new.docx"}) == []      # (TRENT prints there, not the list)


def test_the_shared_list_is_never_borrowed_and_does_not_stop_borrowing():
    got = choices.borrowed("s4check", {"tb": "shared.vpt"}, {"xa": "p.xml", "tb": "old.vpt"})
    assert got == {"xa": "p.xml"}
    assert choices.borrowed("s4check", {"xa": "mine.xml", "tb": ""}, {"xa": "p.xml"}) == {}


def test_a_file_of_the_task_also_in_the_shared_list_is_no_problem(tmp_path):
    chart, a, b = (_touch(tmp_path / n) for n in ("chart.xlsx", "a.xml", "b.xml"))
    files, problem = choices.files_for_run("berth_round", {"a": chart, "xa": a, "xb": b, "tb": f"{a} ; {b}"})
    assert problem == "" and files["tb"] == [a, b]                      # (Stock Tools takes them too)
    _f, problem = choices.files_for_run("berth_round", {"a": chart, "xa": a, "xb": a})
    assert problem.startswith("The same file is chosen in two boxes")   # (the task's own boxes: as before)
    xml, vpt, theirs = (_touch(tmp_path / n) for n in ("p.xml", "gtr.vpt", "their.cif"))
    files, problem = choices.files_for_run("s4check", {"xa": xml, "xb": vpt, "tb": f"{vpt} ; {theirs}"})
    assert problem == "" and files["tb"] == [vpt, theirs]


def test_the_section4_check_leaves_the_gtr_vpt_out_of_the_others_as_timing_tools_does(monkeypatch):
    from rstools import stationbook
    from rstools.sidebyside.adapters import section4_check
    from rstools.timetable import engine, section4
    seen = {}

    class Stop(Exception):
        pass

    def check(plan, statement, own, theirs):
        seen.update(own=own, theirs=theirs)
        raise Stop

    monkeypatch.setattr(section4, "read_statement", lambda pdfs: "statement")
    monkeypatch.setattr(engine, "read_jobs", lambda jobs: ["plan"])
    monkeypatch.setattr(stationbook, "plan_of", lambda path: path)
    monkeypatch.setattr(section4, "check", check)
    with pytest.raises(Stop):
        section4_check("p.xml", ["s4.pdf"], lambda _m: None, "C:/x/GTR.vpt", ["c:/x/gtr.VPT", "C:/x/their.cif",
                                                                                "C:/x/their.cif"])
    assert seen == {"own": "C:/x/GTR.vpt", "theirs": ["C:/x/their.cif"]}


# ------------------------------------------------------------------------------------------------------ the window
@pytest.fixture
def win(main_window):
    pytest.importorskip("PySide6")
    w = main_window(recent=True, notify=True, outputs=True, size=(1300, 900))
    w.show_tool("live")
    return w


def _shown(box) -> list:
    return choices.others_list(box.text())


def test_side_by_side_and_stock_tools_share_the_list_both_ways(win, qtbot, tmp_path):
    from cwn_compare import stock_state
    a, b, c = (_touch(tmp_path / n) for n in ("a.xml", "b.vpt", "c.cif"))
    live, stock = win.page("live"), win.page("stock")
    live.set_mode("berth_round")
    stock.set_mode("berth_round")
    theirs = stock.berth_boxes["berth_round"][3]
    theirs.set_text(f"{a}; {b}")                                    # (Stock Tools shares once the box is still)
    qtbot.waitUntil(lambda: win.opts.other_files == [a, b], timeout=3000)
    assert _shown(live.boxes["tb"]) == [a, b]
    assert "track map" in live.boxes["tb"].toolTip()
    live.take_files([c], "tb")                                      # dropped on Side by side's box: added, shared
    assert win.opts.other_files == [a, b, c]
    assert stock_state.entries(theirs.text()) == [a, b, c]
    live.boxes["tb"].set_text("")                                   # (the field's clear icon)
    assert win.opts.other_files == [] and theirs.text() == ""
    win.show_tool("stock")                                          # changed while Side by side is hidden...
    theirs.set_text(c)
    qtbot.waitUntil(lambda: win.opts.other_files == [c], timeout=3000)
    win.show_tool("live")                                           # ...and shown there
    assert _shown(live.boxes["tb"]) == [c]


def test_side_by_side_and_timing_tools_share_the_list_both_ways(win, qtbot, monkeypatch, tmp_path):
    from rstools.timetable import choices as tt
    a, b, c = (_touch(tmp_path / n) for n in ("a.vpt", "b.xml", "c.pdf"))
    live, timing = win.page("live"), win.page("timing")
    live.set_mode("s4check")
    timing.set_mode(tt.S4)
    theirs = timing.s4_boxes["others"]
    theirs.set_text(f"{a} ; {b}")
    assert win.opts.other_files == [a, b] and _shown(live.boxes["tb"]) == [a, b]
    monkeypatch.setattr(live, "_choose", lambda parent, key: [c])
    live.boxes["tb"].browse.click()                                 # Add...: shared at once
    assert win.opts.other_files == [a, b, c] and _shown(theirs) == [a, b, c]
    box = live.boxes["tb"]
    box.edit.setFocus()
    qtbot.waitUntil(lambda: box.edit.window().focusWidget() is box.edit, timeout=5000)
    box.edit.setText(a)                                             # typed: not at each key...
    assert win.opts.other_files == [a, b, c]
    box.edit.editingFinished.emit()                                 # ...but when the typing ends
    assert win.opts.other_files == [a] and _shown(theirs) == [a]


def test_another_task_never_takes_the_list_and_coming_back_shows_it(win, tmp_path):
    a = _touch(tmp_path / "a.docx")                                 # (a print: it would fit a TRENT box)
    live = win.page("live")
    live.set_mode("s4check")
    win.set_option("other_files", [a])
    assert _shown(live.boxes["tb"]) == [a]
    live.set_mode("units")                                          # its box of the same key is TRENT prints
    assert live.boxes["tb"].text() == "" and win.opts.other_files == [a]
    live.boxes["tb"].set_text(str(tmp_path / "new.docx"))           # (and filling it is not the shared list)
    assert win.opts.other_files == [a]
    live.set_mode("berth_round")
    assert _shown(live.boxes["tb"]) == [a]


def test_the_report_in_the_tool_carries_the_shared_files_and_back(win, tmp_path):
    xml, chart, old, new = (_touch(tmp_path / n) for n in ("p.xml", "chart.xlsx", "old.xml", "new.xml"))
    a, b = (_touch(tmp_path / n) for n in ("a.vpt", "b.cif"))
    live, timing, stock = win.page("live"), win.page("timing"), win.page("stock")
    live.set_mode("s4check")
    live.fill_boxes({"xa": xml})
    live.take_files([a, b], "tb")
    assert win.opts.other_files == [a, b]
    files, problem = choices.files_for_run("s4check", live._boxes())   # (what a run keeps for the result bar)
    assert problem == ""
    live._result_files = files
    (_words, go), = win.report_action("s4check", live._result_box_texts())
    win.set_option("other_files", [])                               # (changed since: the run's files still go)
    go()
    assert win.current_tool() == "timing" and _shown(timing.s4_boxes["others"]) == [a, b]
    assert win.opts.other_files == [a, b]
    (_words, back), = win.browse_action("timing", "section4", timing.box_texts())
    back()
    assert win.current_tool() == "live" and live.mode() == "s4check" and _shown(live.boxes["tb"]) == [a, b]
    # the berthing chart's round: into Stock Tools' Other operators box
    live.set_mode("berth_round")
    live.fill_boxes({"a": chart, "xa": old, "xb": new})
    files, problem = choices.files_for_run("berth_round", live._boxes())
    assert problem == "" and files["tb"] == [a, b]
    live._result_files = files
    (_words, go), = win.report_action("berth_round", live._result_box_texts())
    go()
    assert stock.mode() == "berth_round"
    assert [box.text() for box in stock.berth_boxes["berth_round"][:3]] == [chart, old, new]
    from cwn_compare import stock_state
    assert stock_state.entries(stock.berth_boxes["berth_round"][3].text()) == [a, b] == win.opts.other_files


def test_a_saved_setting_or_progress_with_other_files_puts_them_in_the_list(win, tmp_path):
    from rstools.sidebyside import progress
    a, b = str(tmp_path / "a.vpt"), str(tmp_path / "b.xml")
    live = win.page("live")
    live.set_mode("s4check")
    win.set_option("other_files", [a])
    state = live.get_state()
    assert state["files"]["tb"] == a                                # (a saved setting keeps the list)
    live.set_state({**state, "files": {**state["files"], "tb": b}})
    assert win.opts.other_files == [b] and _shown(live.boxes["tb"]) == [b]
    live.set_state({**state, "files": {**state["files"], "tb": ""}})   # none: the shared list is kept
    assert win.opts.other_files == [b] and _shown(live.boxes["tb"]) == [b]
    live.set_state({"mode": "units", "files": {"tb": str(tmp_path / "new.docx")}})   # TRENT prints, not the list
    assert live.mode() == "units" and win.opts.other_files == [b]
    path = str(tmp_path / "progress.json")
    gone = str(tmp_path / "gone.xml")                               # (not there: the run after loading stops)
    assert progress.save(path, "s4check", {"xa": [gone], "tb": [a, b]}, {}, {})
    live.load_progress(path)
    assert live.mode() == "s4check" and win.opts.other_files == [a, b] and _shown(live.boxes["tb"]) == [a, b]
    assert progress.save(path, "s4check", {"xa": [gone]}, {}, {})   # progress naming none: the list is kept
    live.load_progress(path)
    assert win.opts.other_files == [a, b] and live.boxes["xa"].text() == gone
    assert not live.running
    live.clear_inputs()                                             # Clear remembered inputs: the list too
    assert win.opts.other_files == [] and live.boxes["tb"].text() == ""


def test_the_shared_list_leaves_out_blanks_and_a_file_named_twice_on_every_page():
    """Only Timing Tools left out a file named twice; every page now shares through one rule (widgets.
    share_other_files): blanks gone, the same path in other capitals kept once, the first spelling kept."""
    pytest.importorskip("PySide6")
    from types import SimpleNamespace

    from tpt_qt.widgets import share_other_files
    window = SimpleNamespace(opts=SimpleNamespace(other_files=[]))
    share_other_files(window, [r"C:\Plans\SN.xml", " ", r"c:\plans\sn.xml", r"C:\Plans\TL.xml"])
    assert window.opts.other_files == [r"C:\Plans\SN.xml", r"C:\Plans\TL.xml"]


def test_a_boxs_file_types_read_as_words_once_each():
    from rstools.sidebyside.specs import type_words
    assert type_words((".xlsx", ".xlsm", ".pdf")) == "Excel or PDF"
    assert type_words((".xml", ".vpt", ".cif")) == "Attune XML or Attune VPT export or .cif"
