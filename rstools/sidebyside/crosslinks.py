"""Side by side (still `live` in the settings) and the tool pages tied together (no window code): which
Side by side task browses the comparison each Stock Tools, Stats Pack and Timing Tools task writes as a report, and
which box of one takes the files of which box of the other. The window uses it for the result bar's next steps:
*Browse side by side* after a tool's run, and *Make the report in Stock Tools...* (or Stats Pack, Timing Tools) after
a Side by side run; and for Side by side's run button, which says the tool's own run words. The files go box to box
(the original to the original, the reference to the reference), never guessed from their dates.

Box keys: Side by side's are rstools.sidebyside.specs.FILES'. Stock Tools': 'original', 'updated' (the comparison's two
boxes) and 'berth:0', 'berth:1'... (a berthing task's boxes, in the order stock_specs.BERTH_MODES lists them, as
StockTab.box_for names them). Stats Pack's: rstools.statspack.choices.BOXES. Timing Tools': 'a' and 'b' (the two
files compared), then 's4_', 'as_' and 'tv_' and the box's own key (the Section 4 check's, associations check's
and changes sheet's boxes, as TimingTab's state names them)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple

TOOL_NAMES = {"stock": "Stock Tools", "stats": "Stats Pack", "timing": "Timing Tools"}
BROWSE = "Browse side by side"


@dataclass(frozen=True)
class Link:
    """A Side by side task and the tool task that writes the same comparison as a report."""
    live: str                                  # the Side by side task (rstools.sidebyside.adapters.MODE_GROUPS)
    tool: str                                  # 'stock', 'stats' or 'timing'
    mode: str                                  # the tool's task
    boxes: Tuple[Tuple[str, str], ...]         # (Side by side's box, the tool's box), each file to the same box


_PLANS = (("xa", "xml_a"), ("ta", "trent_a"), ("xb", "xml_b"), ("tb", "trent_b"))
_TWO = (("a", "a"), ("b", "b"))
LINKS: Tuple[Link, ...] = (
    Link("cwn", "stock", "compare", (("a", "original"), ("b", "updated"))),
    Link("cwn_round", "stock", "cumulative", (("a", "original"), ("b", "updated"))),
    Link("cwn_check", "stock", "cwn_check", (("a", "berth:0"), ("xa", "berth:1"), ("xb", "berth:2"))),
    Link("berth_next", "stock", "berth_next", (("xa", "berth:0"), ("xb", "berth:1"))),
    Link("date_check", "stock", "date_check", (("xa", "berth:0"), ("xb", "berth:1"))),
    Link("berthing", "stock", "berth_compare", (("a", "berth:0"), ("b", "berth:1"))),
    Link("berth_round", "stock", "berth_round", (("a", "berth:0"), ("xa", "berth:1"), ("xb", "berth:2"),
                                                 ("tb", "berth:3"))),
    Link("sp_plans", "stats", "plans", _PLANS),
    Link("sp_packs", "stats", "packs", (("a", "pack_a"), ("b", "pack_b"))),
    Link("units", "stats", "units_compare", _PLANS),
    Link("capacity", "stats", "seats_compare", _PLANS),
    Link("sp_summaries", "stats", "summaries", (("xa", "xml_a"), ("xb", "xml_b"))),
    Link("sp_merges", "stock", "merges", (("xa", "berth:0"), ("tb", "berth:1"), ("xb", "berth:2"))),
    Link("timetables", "timing", "timetables", _TWO),
    Link("schedule", "timing", "schedule", (("xa", "nr_xml"), ("b", "nr_file"))),
    Link("print_tt", "timing", "print_tt", _TWO),
    Link("prints", "timing", "prints", _TWO),
    Link("lists", "timing", "lists", _TWO),
    Link("s4check", "timing", "section4", (("xa", "s4_xml"), ("a", "s4_pdf"), ("xb", "s4_vpt"),
                                           ("tb", "s4_others"))),
    Link("tprcheck", "timing", "tprcheck", (("xa", "a"), ("a", "b"))),     # (Timing Tools: the XML, then the PDFs)
    Link("s4docs", "timing", "s4docs", _TWO),
    Link("tprs", "timing", "tprs", _TWO),
    Link("associations", "timing", "associations", (("a", "as_base"), ("xa", "as_xml"), ("xb", "as_vpt"))),
    Link("changes", "timing", "tovr", (("a", "tv_report"), ("xa", "tv_xml"), ("xb", "tv_vpt"), ("tb", "tv_previous"))),
)
# Side by side tasks with no tool task to make their report, and why (every one has one as of the UI overhaul). A
# new Side by side task needs a Link above or a reason here (tests/test_overhaul_links.py).
UNLINKED: Dict[str, str] = {}


def for_live(mode: str) -> Optional[Link]:
    """The tool task that makes the report of a Side by side task (None when it has none: UNLINKED)."""
    return next((link for link in LINKS if link.live == mode), None)


def for_tool(tool: str, mode: str) -> Optional[Link]:
    """The Side by side task that browses a tool task's comparison (None when it has none: a task that makes
    something rather than comparing, a check that only lists, or a unit or capacity report of one plan; the Stats
    Pack's comparisons of two plans are tasks of their own since 4.37.0)."""
    return next((link for link in LINKS if link.tool == tool and link.mode == mode), None)


def tool_files(link: Link, live: Dict[str, str]) -> Dict[str, str]:
    """Side by side's box texts as the tool's (every box the link names: a blank one is emptied there too)."""
    return {theirs: (live.get(ours) or "").strip() for ours, theirs in link.boxes}


def live_files(link: Link, tool: Dict[str, str]) -> Dict[str, str]:
    """A tool's box texts as Side by side's (every box the link names: a blank one is emptied there too)."""
    return {ours: (tool.get(theirs) or "").strip() for ours, theirs in link.boxes}


def browse_words(live_mode: str = "") -> str:
    """The tool page's next-step button, the same for every task: *Browse side by side*."""
    del live_mode
    return BROWSE


def report_words(link: Link) -> str:
    """Side by side's next-step button after a run: 'Make the report in Stock Tools...'."""
    return f"Make the report in {TOOL_NAMES[link.tool]}..."


def end_titles(link: Link) -> Tuple[str, str]:
    """The titles of the tool task's result when it finishes and when it fails, read from that tool's rules, so a
    comparison is called the same on both pages ('CWN comparison finished', 'CWN comparison failed')."""
    if link.tool == "timing":
        from rstools.timetable import choices as timing
        return timing.done_title(link.mode), timing.failed_title(link.mode)
    if link.tool == "stock":
        from cwn_compare.stock_state import task_name
        name = task_name(link.mode)
    else:
        from rstools.statspack.choices import FINISHED
        name = FINISHED[link.mode]
    return f"{name} finished", f"{name} failed"


def run_words(link: Link) -> str:
    """The tool task's own run button words ('Compare', 'Check timetable', 'Compare plans'...), read from that
    tool's rules ('' when the tool has no such task). The Stats Pack's rules are read only for its tasks."""
    if link.tool == "stock":
        from cwn_compare.stock_state import layout as stock_layout
        return stock_layout(link.mode).run_text
    if link.tool == "stats":
        from rstools.statspack.choices import MODES
        return MODES[link.mode][1] if link.mode in MODES else ""
    from rstools.timetable import choices as timing
    return timing.layout(link.mode, "timetables").run_text if link.mode in timing.MODES_ALL else ""
