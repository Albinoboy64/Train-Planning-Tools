"""Tasks taken into another one, by tool: settings that name the old task open the one that does its work now, with
the same files and choices (the owner's choice, 25 Dec 2026: carried over quietly)."""
from __future__ import annotations

from typing import Any, Dict, NamedTuple, Optional, Tuple

# tool ('stock', 'timing', or 'live' for Side by side) -> the task an earlier version saved -> the task now
TASKS: Dict[str, Dict[str, str]] = {
    # 5.0.50: a CWN split by date is one of the layouts of combining periods (its boxes and layout: carried_over)
    "stock": {"cwn_split": "cwn_periods"},
    # 5.0.48: a timetable checked against a train list is one task with the check against train prints
    # 5.0.49: running against the plan is the delay check between two stations (its choices: choices._from_running)
    "timing": {"list_tt": "print_tt", "running": "delays"},
    "live": {"list_tt": "print_tt"},
}

# 5.0.48: commands and options whose older names were taken out -> what to type now (said by the command line:
# commands.base._Parser and TrainPlanningTools.main)
COMMANDS: Dict[str, str] = {"tovr": "changes-sheet", "day-merge": "merge-check"}
_TO_SECTION4 = {f: "section4 --other-vpt" for f in ("--other-vpt", "--other", "--others")}
OPTIONS: Dict[str, Dict[str, str]] = {
    "timetable": {"--s4-check": "the section4 command: section4 --xml PLAN.xml --pdf SECTION4.pdf",
                  "--vpt": "section4 --vpt", **_TO_SECTION4},
    "section4": {"--other": "--other-vpt", "--others": "--other-vpt"},
    "berthing": {"--operator": "--chart-operator"},
    "stationbook": {"--operator": "--title-operator", "--merge-xml": "--merge", "--others": "--merge"},
    "statspack": {f"--seats-{end}": f"--capacity-{end}" for end in ("group", "corridor", "from", "to")},
}


def task_now(tool: str, mode: Any) -> Any:
    """The task that does a saved task's work now (the same one unless it was taken into another)."""
    return TASKS.get(tool, {}).get(mode, mode) if isinstance(mode, str) else mode


def carried_over(s: Dict[str, Any]) -> Dict[str, Any]:
    """settings.json with what a task taken into another, or moved to a tool's page, had left in it put where that
    work is done now: _cwn_split's and _side_by_side's."""
    return _side_by_side(_cwn_split(s))


def _side_by_side(s: Dict[str, Any]) -> Dict[str, Any]:
    """Side by side last left on a task it no longer lists: that task's files kept for its tool's page (moved_files,
    which the page takes when it is first made), and Side by side on its first task with nothing in its boxes."""
    to = moved(s.get("live_mode"))
    if to is None or not to.boxes:
        return s
    files = {k: v for k, v in moved_files(to, s.get("live_files")).items() if v.strip()}
    return {**s, "live_mode": "", "live_files": {}, "moved_files": {**files}}


def _cwn_split(s: Dict[str, Any]) -> Dict[str, Any]:
    """Stock Tools' settings (settings.json, or saved settings) with those of Split a CWN by date put on Combine the
    CWNs of timetable periods, in its Own tabs layout: its CWN, XML and STP XML in that task's boxes. Its ticks and
    colour are shared settings, so they stay as they are. With another task chosen, files that task has are kept."""
    boxes = s.get("berth_files")
    was = s.get("mode") == "cwn_split"
    if not was and not (isinstance(boxes, dict) and "cwn_split" in boxes):
        return s
    held = dict(boxes) if isinstance(boxes, dict) else {}
    old = held.pop("cwn_split", None)
    files = [p if isinstance(p, str) else "" for p in old] if isinstance(old, list) else []
    cwn, xml, stp = (files + ["", "", ""])[:3]
    there = held.get("cwn_periods")
    out = {**s, "berth_files": held}
    if was or any(files) and not (isinstance(there, list) and any(there)):
        held["cwn_periods"] = [cwn, "", xml, "", stp]
        tools = s.get("cwn_tools")
        out["cwn_tools"] = {**(tools if isinstance(tools, dict) else {}), "layout": "own"}
    if was:
        out["mode"] = task_now("stock", "cwn_split")
    return out


class Moved(NamedTuple):
    """The tool page's task that does a task Side by side listed until 5.0.49."""
    tool: str                                       # 'stock' or 'timing'
    mode: str
    boxes: Tuple[Tuple[str, str], ...] = ()         # (Side by side's box, the tool's)
    fixed: Tuple[Tuple[str, str], ...] = ()         # what the tool's page is set to besides


# 5.0.49 (the owner's choice, 25 Dec 2026): Side by side keeps only the tasks that compare two files
FROM_SIDE_BY_SIDE: Dict[str, Moved] = {
    "running": Moved("timing", "delays", fixed=(("dl_by", "stations"),)),
    "delays": Moved("timing", "delays"),
    "crowding": Moved("timing", "crowding"),
    "robustness": Moved("timing", "robustness"),
    "changesum": Moved("timing", "changesum", (("xa", "cs_old"), ("xb", "cs_new"))),
    "changecheck": Moved("timing", "changecheck"),
    "places": Moved("stock", "places"),
}


def moved(mode: Any) -> Optional[Moved]:
    """Where a task Side by side no longer lists is done now (None for one it has)."""
    return FROM_SIDE_BY_SIDE.get(mode) if isinstance(mode, str) else None


def moved_files(to: Moved, files: Any) -> Dict[str, str]:
    """The boxes of `to` as a Side by side setting or progress file (`files`: its boxes' text) fills them."""
    held = files if isinstance(files, dict) else {}
    return {**{theirs: held[ours] for ours, theirs in to.boxes if isinstance(held.get(ours), str)}, **dict(to.fixed)}
