"""UI overhaul, words: the guide's F1 sections, one name for each thing, and the mechanical rules (no hyphen used as
a dash in the status line, no '(s)' in the command line's help, no contractions in the guide). Synthetic only."""
import ast
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from shared_fixtures import read_repo as _read


def _guide_text() -> str:
    from rstools import guide
    return "\n".join(p for _c, secs in guide.GUIDE for _s, paras in secs for p in paras)


def _sections(chapter: str) -> set:
    from rstools import guide
    return {s for s, _p in guide.sections(chapter)}


def test_every_f1_entry_names_a_section_of_its_tools_chapter():
    from rstools import guide
    for place, (chapter, section) in {**guide.TASK_SECTIONS, **guide.SETTINGS_SECTIONS}.items():
        assert section in _sections(chapter), (place, section)


def test_every_task_of_every_tool_has_its_own_f1_section():
    from cwn_compare.stock_specs import STOCK_GROUPS
    from rstools import guide
    from rstools.statspack.choices import TASK_GROUPS as STATS
    from rstools.timetable.choices import TASK_GROUPS as TIMING
    for tab, groups in (("Stock Tools", STOCK_GROUPS), ("Stats Pack", STATS), ("Timing Tools", TIMING)):
        for _g, tasks in groups:
            for mode, _text in tasks:
                assert (tab, mode) in guide.TASK_SECTIONS, (tab, mode)
    assert guide.place_for("Stock Tools", "add_others")== (
        "Platform workings and station lists", "Add other operators' trains")


def test_side_by_side_and_track_map_f1_keys_are_real():
    from rstools import guide
    from rstools.sidebyside.adapters import MODE_GROUPS
    live = {m for _g, tasks in MODE_GROUPS for m, _t in tasks}
    assert {m for t, m in guide.TASK_SECTIONS if t == "Side by side"} <= live
    assert guide.place_for("Side by side", "s4check") == ("Side by side", "Berthing charts and the Section 4 check")
    assert guide.place_for("Side by side", "cwn") == ("Side by side", "Compare side by side")
    assert {t for t in live if ("Side by side", t) not in guide.TASK_SECTIONS} == set()       # (every task has one)
    assert guide.place_for("Side by side", "running") == ("Side by side", None)         # (Timing Tools' only, 5.0.49)
    assert guide.place_for("Side by side", "berth_next")[1] == "Next-day diagram numbers"
    assert guide.place_for("Live View", "cwn") == (None, None)                    # (the chapter's name before 4.37)
    for view in guide.TRACKMAP_VIEWS:
        assert ("Track map", view) in guide.TASK_SECTIONS
    assert guide.place_for("Track map", "network") == ("The network and Live trains", "The network view")
    assert guide.place_for("Track map", "live") == ("The network and Live trains", "Reading Live trains")


def test_the_track_map_chapter_is_in_sections():
    names = _sections("Track map")
    assert len(names) >= 10
    from rstools import guide
    longest = max(len(p) for s, paras in guide.sections("Track map") for p in paras)
    assert longest < 1200                       # (it had paragraphs of about 1,000 words)


def test_status_line_words_use_no_hyphen_as_a_dash():
    from rstools import run_texts
    from rstools.sidebyside import specs
    assert run_texts.READY == specs.READY == "Ready. Press F5 to run."
    assert run_texts.FAILED == "Failed: see the message"
    labels = [label for boxes in specs.FILES.values() for _k, label, _t, _m in boxes]
    assert not [x for x in labels if " - " in x or "(s)" in x]


def test_live_view_notes_name_the_controls():
    from rstools.sidebyside.model import ADDED, CHANGED, PAIRED, SideItem, SideResult, SideRow, view
    items = [SideItem("1", "", "1A23", CHANGED, "Timing", [SideRow(["a"], CHANGED)], []),
             SideItem("2", "", "1A24", ADDED, "Added", [SideRow(["b"], ADDED)], [])]
    got = view(SideResult("t", ["c"], items, []), ignore_source_only=True, check=False)
    assert got.items[0].state == PAIRED and got.items[0].status == "Paired (check by eye)"
    assert any(n.startswith("Check for differences is off:") for n in got.warnings)
    assert not any("Error checking" in n or "source (first)" in n for n in got.warnings)


def test_the_command_line_help_has_no_s_in_brackets():
    from shared_fixtures import command_line_sources
    helps = 0
    for name, text in command_line_sources().items():
        tree = ast.parse(text)
        helps += sum(isinstance(n, ast.keyword) and n.arg == "help" for n in ast.walk(tree))
        bad = [n.lineno for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
               and re.search(r"[A-Za-z]\(s\)", n.value)]
        assert bad == [], name
    assert helps > 300                                  # (the options' help was read)


def test_the_guide_reads_as_settled():
    from rstools import guide
    text = _guide_text()
    assert not re.findall(r"\b\w+n't\b|\b(?:it's|you're|there's)\b", text, re.I)
    for old in ("railway period", "TRENT diagram print", "Train Header Details", "Live account", "data feeds account",
                "in the output folder", "Edit location sets", "Ticks are saved", "its tick comes off",
                "TrainPlanningTools.exe section4", "Consolidated TT Comparison", "Live's", "a Days change",
                "Split a CWN into its date splits", "while the Station book task is chosen", "London Blackfriars\\"):
        assert old not in text, old
    timing = " ".join(guide.sections("Timing Tools")[0][1])
    assert "Timetable changes" in timing and "changes sheet" in timing
    live = " ".join(guide.sections("Side by side")[0][1])
    for task in ("TPR check", "associations check", "merge check", "timetable summaries",
                 "next-day diagram numbers"):
        assert task in live, task
    assert guide.sections("Live View") == []
    for old in ("Live View", "Settings > Live data", "Stock Tools' Save to folder", "Maps > Coverage report",
                "Maps > Data on the network", "ERROR:", "Possible match -"):
        assert old not in text, old
    assert "Settings > General > Save outputs to" in text and "Settings > Accounts and keys" in text


def test_the_readme_lists_the_guides_chapters_and_names_the_settings_pages():
    """UXR-18: one short list of the guide's chapters, in the guide's order, in place of a heading per section."""
    from rstools import guide
    readme = _read("README.md")
    using = readme[readme.index("## Using the app"):readme.index("## Known issues")]
    assert re.findall(r"(?m)^\* \*\*([^*]+)\*\*:", using) == [chapter for chapter, _secs in guide.GUIDE]
    assert "###" not in using
    top = readme[:readme.index("## Using the app")]
    for page in ("*General*", "*Updates*", "*Accounts and keys*", "*File limits*", "*Track map names*",
                 "*Section 4 rules*"):
        assert page in top, page
    assert "Show full paths in recent files" not in readme and "*Open outputs when finished*" in top
    command_line = readme[readme.index("## Command line (optional)"):readme.index("## For developers")]
    assert not re.search(r"(?m)^TrainPlanningTools\.exe ", command_line)


def _guide_text() -> str:
    from rstools import guide
    return " ".join(p for _chapter, secs in guide.GUIDE for _s, paras in secs for p in paras)


def test_audit5_f1_on_the_timetables_page_opens_its_chapter():
    """UI-7: the Timetables page has its own entry in TAB_CHAPTERS, not the guide's first chapter by luck."""
    from rstools import guide
    assert guide.place_for("Timetables", "") == ("Timetables", None)
    assert guide.TAB_CHAPTERS["Timetables"] in {c for c, _s in guide.GUIDE}


def test_audit5_the_guide_names_settings_fleet_data():
    """UI-11: the guide names the Settings page Fleet data, as the window does."""
    text = _guide_text()
    assert "Settings > Fleet)" not in text and "from Settings > Fleet data)" in text


def test_audit5_the_guide_says_the_link_and_grade_are_crew_work():
    """PK-11: Crew turn splits compares the link and grade (rstools.crew.turnsplits), and the guide says so."""
    from rstools import guide
    text = " ".join(p for _s, paras in guide.sections("CWNs") for p in paras if "Crew turn splits" in p)
    assert "the link and grade" in text
