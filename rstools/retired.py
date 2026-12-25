"""Tasks taken into another one, by tool: settings that name the old task open the one that does its work now, with
the same files and choices (the owner's choice, 25 Dec 2026: carried over quietly)."""
from __future__ import annotations

from typing import Any, Dict

# tool ('timing', or 'live' for Side by side) -> the task an earlier version saved -> the task now
TASKS: Dict[str, Dict[str, str]] = {
    # 5.0.48: a timetable checked against a train list is one task with the check against train prints
    "timing": {"list_tt": "print_tt"},
    "live": {"list_tt": "print_tt"},
}


def task_now(tool: str, mode: Any) -> Any:
    """The task that does a saved task's work now (the same one unless it was taken into another)."""
    return TASKS.get(tool, {}).get(mode, mode) if isinstance(mode, str) else mode
