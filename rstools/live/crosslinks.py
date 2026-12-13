"""Live View and the tool pages tied together (no window code): which Live View task browses the comparison each
Stock Tools, Stats Pack and Timing Tools task writes as a report, and which box of one takes the files of which box
of the other. The window uses it for the result bar's next steps: *Browse train by train in Live View* after a
tool's run, and *Make the report in Stock Tools...* (or Stats Pack, Timing Tools) after a Live View run. The files
go box to box (the original to the original, the reference to the reference), never guessed from their dates.

Box keys: Live View's are rstools.live.specs.FILES'. Stock Tools': 'original', 'updated' (the comparison's two
boxes) and 'berth:0', 'berth:1'... (a berthing task's boxes, in the order stock_specs.BERTH_MODES lists them, as
StockTab.box_for names them). Stats Pack's: rstools.statspack.choices.BOXES. Timing Tools': 'a' and 'b' (the two
files compared), then 's4_', 'as_' and 'dm_' and the box's own key (the Section 4, associations and day merge
checks' boxes, as TimingTab's state names them)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, Optional, Tuple

TOOL_NAMES = {"stock": "Stock Tools", "stats": "Stats Pack", "timing": "Timing Tools"}
BROWSE_TRAINS = "Browse train by train in Live View"
BROWSE_ITEMS = "Browse in Live View"          # (a task whose list holds rows, berths or possessions, not trains)


@dataclass(frozen=True)
class Link:
    """A Live View task and the tool task that writes the same comparison as a report."""
    live: str                                  # the Live View task (rstools.live.adapters.MODE_GROUPS)
    tool: str                                  # 'stock', 'stats' or 'timing'
    mode: str                                  # the tool's task
    boxes: Tuple[Tuple[str, str], ...]         # (Live View's box, the tool's box), each file to the same box
    two_plans: bool = False                    # Stats Pack: the task with 'Compare two plans...' ticked


_PLANS = (("xa", "xml_a"), ("ta", "trent_a"), ("xb", "xml_b"), ("tb", "trent_b"))
_TWO = (("a", "a"), ("b", "b"))
LINKS: Tuple[Link, ...] = (
    Link("cwn", "stock", "compare", (("a", "original"), ("b", "updated"))),
    Link("cwn_round", "stock", "cumulative", (("a", "original"), ("b", "updated"))),
    Link("berthing", "stock", "berth_compare", (("a", "berth:0"), ("b", "berth:1"))),
    Link("berth_round", "stock", "berth_round", (("a", "berth:0"), ("xa", "berth:1"), ("xb", "berth:2"),
                                                 ("tb", "berth:3"))),
    Link("sp_plans", "stats", "plans", _PLANS),
    Link("sp_packs", "stats", "packs", (("a", "pack_a"), ("b", "pack_b"))),
    Link("units", "stats", "units", _PLANS, two_plans=True),
    Link("capacity", "stats", "seats", _PLANS, two_plans=True),
    Link("sp_summaries", "stats", "summaries", (("xa", "xml_a"), ("xb", "xml_b"))),
    Link("timetables", "timing", "timetables", _TWO),
    Link("print_tt", "timing", "print_tt", _TWO),
    Link("list_tt", "timing", "list_tt", _TWO),
    Link("prints", "timing", "prints", _TWO),
    Link("lists", "timing", "lists", _TWO),
    Link("s4check", "timing", "section4", (("xa", "s4_xml"), ("a", "s4_pdf"), ("xb", "s4_vpt"),
                                           ("tb", "s4_others"))),
    Link("tprcheck", "timing", "tprcheck", (("xa", "a"), ("a", "b"))),     # (Timing Tools: the XML, then the PDFs)
    Link("s4docs", "timing", "s4docs", _TWO),
    Link("tprs", "timing", "tprs", _TWO),
    Link("associations", "timing", "associations", (("a", "as_base"), ("xa", "as_xml"), ("xb", "as_vpt"))),
    Link("daymerge", "timing", "daymerge", (("xa", "dm_xml"), ("xb", "dm_vpt"))),
)
# Live View tasks with no tool task to make their report, and why (every one has one as of the UI overhaul). A new
# Live View task needs a Link above or a reason here (tests/test_overhaul_links.py).
UNLINKED: Dict[str, str] = {}


def for_live(mode: str) -> Optional[Link]:
    """The tool task that makes the report of a Live View task (None when it has none: UNLINKED)."""
    return next((link for link in LINKS if link.live == mode), None)


def for_tool(tool: str, mode: str, two_plans: bool = False) -> Optional[Link]:
    """The Live View task that browses a tool task's comparison (None when Live View has none: a task that makes
    something rather than comparing, or a unit or capacity report of one plan only)."""
    return next((link for link in LINKS if link.tool == tool and link.mode == mode
                 and (two_plans or not link.two_plans)), None)


def tool_files(link: Link, live: Dict[str, str]) -> Dict[str, str]:
    """Live View's box texts as the tool's (every box the link names: a blank one is emptied there too)."""
    return {theirs: (live.get(ours) or "").strip() for ours, theirs in link.boxes}


def live_files(link: Link, tool: Dict[str, str]) -> Dict[str, str]:
    """A tool's box texts as Live View's (every box the link names: a blank one is emptied there too)."""
    return {ours: (tool.get(theirs) or "").strip() for ours, theirs in link.boxes}


def browse_words(live_mode: str) -> str:
    """The tool page's next-step button: Live View's list holds trains, or rows (and berths, possessions...)."""
    from .choices import items_word
    return BROWSE_TRAINS if items_word(live_mode) == "trains" else BROWSE_ITEMS


def report_words(link: Link) -> str:
    """Live View's next-step button after a run: 'Make the report in Stock Tools...'."""
    return f"Make the report in {TOOL_NAMES[link.tool]}..."
