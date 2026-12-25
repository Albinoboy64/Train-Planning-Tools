"""Tasks taken into another one, by tool: settings that name the old task open the one that does its work now, with
the same files and choices (the owner's choice, 25 Dec 2026: carried over quietly)."""
from __future__ import annotations

from typing import Any, Dict, NamedTuple, Optional, Tuple

# tool ('timing', or 'live' for Side by side) -> the task an earlier version saved -> the task now
TASKS: Dict[str, Dict[str, str]] = {
    # 5.0.48: a timetable checked against a train list is one task with the check against train prints
    # 5.0.49: running against the plan is the delay check between two stations (its choices: choices._from_running)
    "timing": {"list_tt": "print_tt", "running": "delays"},
    "live": {"list_tt": "print_tt"},
}


def task_now(tool: str, mode: Any) -> Any:
    """The task that does a saved task's work now (the same one unless it was taken into another)."""
    return TASKS.get(tool, {}).get(mode, mode) if isinstance(mode, str) else mode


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
