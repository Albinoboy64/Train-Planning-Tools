"""Settings written by 5.0.47 read back by the version after it with nothing lost, and those naming a task that was
taken into another opening that one (rstools.retired)."""
import json
from dataclasses import asdict

import pytest
from settings_5_0_47 import SETTINGS, STATSPACK, TIMETABLE

from cwn_compare.options import Options
from rstools import retired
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
    kept = timing.settings_of(timing.from_settings(TIMETABLE))
    assert {k: kept[k] for k in TIMETABLE} == {**TIMETABLE, "mode": "print_tt"}


def test_a_5_0_47_stats_pack_file_loads_with_nothing_lost():
    kept = stats.settings_of(stats.normalise(STATSPACK), {})
    assert {k: kept[k] for k in STATSPACK} == STATSPACK


def test_saved_settings_for_the_train_list_check_open_the_merged_task():
    old = {"mode": "list_tt", "a": "C:/x/list.xlsx", "b": "C:/x/tt.xlsx", "output_name": "mine", "fmt": "pdf"}
    now = timing.from_saved(old, timing.defaults())
    assert (now["mode"], now["a"], now["b"], now["output_name"], now["fmt"]) == (
        "print_tt", "C:/x/list.xlsx", "C:/x/tt.xlsx", "mine", "pdf")


def test_every_retired_task_leads_to_one_that_is_there():
    for tool, modes in (("timing", timing.MODES_ALL), ("live", side.FILES)):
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
