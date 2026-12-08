"""Words and figures a run shows in any window (no window code): the status line's Ready, Stopped and Failed, the
day picks under a row of days, and how long a run took."""
from __future__ import annotations


DAY_PICKS = (("All", lambda d: True), ("Weekdays", lambda d: d < 5), ("Weekend", lambda d: d >= 5),
             ("None", lambda d: False))


READY = "Ready - press F5 to run"
STOPPED = "Stopped: nothing was saved"


def stopped(saved=()) -> str:
    """The status line after Stop: nothing saved, or how many outputs the run saved before the stop came."""
    if not saved:
        return STOPPED
    return f"Stopped: {len(saved)} file{' was' if len(saved) == 1 else 's were'} saved before the stop"
FAILED = "Failed - see the message"


def duration(seconds: float) -> str:
    """3.2 s, 45 s, 2 min 5 s."""
    if seconds < 10:
        return f"{seconds:.1f} s"
    if seconds < 60:
        return f"{seconds:.0f} s"
    m, s = divmod(int(round(seconds)), 60)
    return f"{m} min {s} s"


def took(seconds: float) -> str:
    """'Finished in 3.2 s': the status line when a run ends."""
    return "Finished in " + duration(seconds)
