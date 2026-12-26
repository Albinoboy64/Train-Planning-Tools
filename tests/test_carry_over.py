"""Settings written by 5.0.47 read back by the version after it with nothing lost, and those naming a task that was
taken into another opening that one (rstools.retired)."""
import json
from dataclasses import asdict

import pytest
from settings_5_0_47 import SETTINGS, STATSPACK, TIMETABLE

from cwn_compare.options import Options
from rstools import retired
from rstools.livefeed.delays import Stations
from rstools.sidebyside import choices as side
from rstools.sidebyside import progress
from rstools.statspack import choices as stats
from rstools.timetable import choices as timing
from rstools.timetable import reference

# settings nothing used any more but to read files from before 4.37, taken out in 5.0.48
GONE = {"last_tab", "live_window", "trackmap_others"}


def test_a_5_0_47_settings_file_loads_with_nothing_lost(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps(SETTINGS), encoding="utf-8")
    now = asdict(Options.load(str(path)))
    assert set(SETTINGS) - set(now) == GONE
    assert {k: v for k, v in now.items() if k in SETTINGS} == {k: v for k, v in SETTINGS.items() if k not in GONE}


def test_a_5_0_47_timing_tools_file_loads_with_nothing_lost():
    """The running check's station is the delay check's now (5.0.49)."""
    kept = timing.settings_of(timing.from_settings(TIMETABLE))
    now = {k: v for k, v in TIMETABLE.items() if not k.startswith("rn_")}
    assert {k: kept[k] for k in now} == {**now, "mode": "print_tt", "dl_days": "01234"}
    assert (kept["dl_by"], kept["dl_from"], kept["dl_dwells"]) == ("stations", "BTN", True)
    assert not any(k.startswith("rn_") for k in kept)


def test_saved_settings_for_the_running_check_open_the_delay_check_with_the_same_choices():
    old = {"mode": "running", "rn_from": "BTN", "rn_to": "London Victoria (VIC)", "rn_t1": "07:00", "rn_t2": "10:00",
           "rn_d1": "02/11/2026", "rn_d2": "27/11/2026", "rn_tocs": "GX", "rn_days": "SATURDAY", "dl_xml": "C:/x/a.xml",
           "dl_trains": "1F", "dl_d1": "05/10/2026", "dl_days": "01234", "output_name": "mine"}
    now = timing.from_saved(old, timing.defaults())
    assert (now["mode"], now["dl_by"], now["output_name"]) == ("delays", "stations", "mine")
    q = timing.delays_query(now)
    assert q.stations == Stations("BTN", "VIC", "0700", "1000", ("GX",))
    assert (f"{q.d1:%d/%m/%Y}", f"{q.d2:%d/%m/%Y}", q.weekdays, q.dwells) == ("02/11/2026", "27/11/2026", (5,), True)
    assert timing.files_in_state(old) == []


def test_a_delay_check_saved_beside_the_running_checks_choices_stays_as_it_was():
    old = {"mode": "delays", "rn_from": "BTN", "rn_to": "VIC", "rn_d1": "02/11/2026", "dl_trains": "1F",
           "dl_d1": "05/10/2026", "dl_xml": "C:/x/a.xml"}
    now = timing.from_saved(old, timing.defaults())
    assert (now["dl_by"], now["dl_trains"], now["dl_d1"], now["dl_from"], now["dl_dwells"]) == (
        "xml", "1F", "05/10/2026", "BTN", False)
    assert timing.files_in_state(old) == ["C:/x/a.xml"]


def test_a_5_0_47_stats_pack_file_loads_with_nothing_lost():
    kept = stats.settings_of(stats.normalise(STATSPACK), {})
    new = {"prep": False}                                          # (a unit report added since, off until ticked)
    then = {**STATSPACK, "unit_reports": {**STATSPACK["unit_reports"], **new}}
    assert {k: kept[k] for k in STATSPACK} == then


def test_saved_settings_for_the_train_list_check_open_the_merged_task():
    old = {"mode": "list_tt", "a": "C:/x/list.xlsx", "b": "C:/x/tt.xlsx", "output_name": "mine", "fmt": "pdf"}
    now = timing.from_saved(old, timing.defaults())
    assert (now["mode"], now["a"], now["b"], now["output_name"], now["fmt"]) == (
        "print_tt", "C:/x/list.xlsx", "C:/x/tt.xlsx", "mine", "pdf")


def test_every_retired_task_leads_to_one_that_is_there():
    from cwn_compare.stock_state import TASK_NAMES
    for tool, modes in (("stock", TASK_NAMES), ("timing", timing.MODES_ALL), ("live", side.FILES)):
        for old, now in retired.TASKS[tool].items():
            assert old not in modes and now in modes
            assert retired.task_now(tool, old) == now == retired.task_now(tool, now)
    assert retired.task_now("timing", None) is None and retired.task_now("stats", "list_tt") == "list_tt"


def test_progress_checked_against_a_train_list_in_5_0_47_is_found_again():
    import hashlib
    import os
    files = {"a": ["C:/x/list.xlsx"], "b": ["C:/x/tt.xlsx"]}
    parts = ["list_tt"] + [f"{k}=" + os.path.normcase(os.path.abspath(v[0])) for k, v in files.items()]
    before = hashlib.sha1("\n".join(parts).encode(), usedforsecurity=False).hexdigest()[:20]    # as 5.0.47 named it
    assert progress.comparison_id("print_tt", files) == before
    assert progress.comparison_id("print_tt", {**files, "a": ["C:/x/print.pdf"]}) != before


@pytest.mark.parametrize("dropped, boxes, files", [
    (["p.pdf", "tt.xlsx"], {}, {"a": "p.pdf", "b": "tt.xlsx"}),            # a print: the workbook is the timetable
    (["tt.xlsx"], {"a": "p.pdf"}, {"b": "tt.xlsx"}),
    (["list.csv"], {}, {"a": "list.csv"}),
    (["q.pdf"], {"a": "p.pdf"}, {"a": "p.pdf ; q.pdf"}),
])
def test_side_by_side_drops_for_the_merged_check(dropped, boxes, files):
    placed = side.place_files("print_tt", dropped, {"a": "", "b": "", **boxes})
    assert {k: v for k, v in placed.files.items() if v} == {**{k: v for k, v in boxes.items() if k in placed.files},
                                                             **files}


def test_side_by_side_refuses_a_mixed_reference(tmp_path):
    for name in ("p.pdf", "l.xlsx", "tt.xlsx"):
        (tmp_path / name).write_text("x")
    p, lst, tt = (str(tmp_path / n) for n in ("p.pdf", "l.xlsx", "tt.xlsx"))
    assert side.files_for_run("print_tt", {"a": f"{p} ; {lst}", "b": tt}) == ({}, reference.ONE_KIND)
    assert side.files_for_run("print_tt", {"a": lst, "b": tt}) == ({"a": [lst], "b": [tt]}, "")


# ------------------------------------------------------ Side by side's tasks moved to their own tool (5.0.49)
def test_every_task_taken_out_of_side_by_side_leads_to_a_tools_own_task():
    from cwn_compare.stock_state import layout
    for old, to in retired.FROM_SIDE_BY_SIDE.items():
        assert old not in side.FILES and retired.moved(old) == to
        assert to.mode in timing.MODES_ALL if to.tool == "timing" else layout(to.mode).run_text
    assert retired.moved("cwn") is None and retired.moved(None) is None
    files = {"xa": "C:/x/old.xml", "xb": "C:/x/new.xml", "a": "C:/x/other.xlsx"}
    assert retired.moved_files(retired.FROM_SIDE_BY_SIDE["changesum"], files) == {
        "cs_old": "C:/x/old.xml", "cs_new": "C:/x/new.xml"}
    assert retired.moved_files(retired.FROM_SIDE_BY_SIDE["crowding"], None) == {}


def test_side_by_side_left_on_the_change_summary_gives_its_two_xmls_to_timing_tools(main_window, tmp_path):
    """(26 Dec 2026, the owner) An update from before 5.0.49 opened Side by side on Compare two CWNs with the change
    summary's two XMLs gone. They wait in the settings until Timing Tools has shown that task."""
    pytest.importorskip("PySide6")
    old, new = str(tmp_path / "old.xml"), str(tmp_path / "new.xml")
    for p in (old, new):
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("<x/>")
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({**SETTINGS, "live_mode": "changesum", "live_files": {"xa": old, "xb": new}}),
                    encoding="utf-8")
    opts = Options.load(str(path))
    assert (opts.live_mode, opts.live_files, opts.moved_files) == ("", {}, {"cs_old": old, "cs_new": new})
    assert opts.save(str(path)) and Options.load(str(path)).moved_files == opts.moved_files    # (a later start too)
    window = main_window()
    window.opts = opts
    assert window.page("live").mode() == "cwn" and not any(window.page("live")._boxes().values())
    page = window.page("timing")
    page.set_mode("prints")
    assert opts.moved_files                              # (the change summary not shown yet: kept for next time)
    page.set_mode("changesum")
    assert (page._state()["cs_old"], page._state()["cs_new"]) == (old, new) and opts.moved_files == {}


def test_side_by_side_left_on_a_moved_task_without_files_loads_as_it_was():
    for mode in ("crowding", "cwn", "", None, 3):
        s = {"live_mode": mode, "live_files": {"a": "C:/x/a.xlsx"}}
        assert retired.carried_over(s) == s
    assert retired.carried_over({"live_mode": "changesum", "live_files": {"xa": " "}})["moved_files"] == {}


def test_a_saved_side_by_side_setting_or_progress_for_one_opens_the_tools_task(main_window, tmp_path):
    pytest.importorskip("PySide6")
    old, new = str(tmp_path / "old.xml"), str(tmp_path / "new.xml")
    for p in (old, new):
        with open(p, "w", encoding="utf-8") as fh:
            fh.write("<x/>")
    state = {"mode": "changesum", "files": {"xa": old, "xb": new}, "auto": True}
    window = main_window()
    window.opts.saved["mine"] = {"tab": 3, "name": "Mine", "state": state}
    window.load_saved("mine", run=False)
    page = window.page("timing")
    assert window.current_tool() == "timing" and page.mode() == "changesum"
    assert (page._state()["cs_old"], page._state()["cs_new"]) == (old, new)
    page.set_mode("prints")
    path = str(tmp_path / "progress.json")
    assert progress.save(path, "crowding", {}, {"x": "y"}, {"mode": "crowding", "files": {}}, set())
    live = window.page("live")
    window.show_tool("live")
    live.load_progress(path)
    assert window.current_tool() == "timing" and page.mode() == "crowding" and live.mode() == "cwn"
