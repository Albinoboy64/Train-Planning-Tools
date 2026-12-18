"""Words and figures a run shows in any window (no window code): the status line's Ready, Stopped and Failed, the
day picks under a row of days, how long a run took, and the Settings page a message names."""
from __future__ import annotations

from typing import Sequence, Tuple


DAY_PICKS = (("All", lambda d: True), ("Weekdays", lambda d: d < 5), ("Weekend", lambda d: d >= 5),
             ("None", lambda d: False))


READY = "Ready. Press F5 to run."
STOPPED = "Stopped: nothing was saved"


def stopped(saved=()) -> str:
    """The status line after Stop: nothing saved, or how many outputs the run saved before the stop came."""
    if not saved:
        return STOPPED
    return f"Stopped: {len(saved)} file{' was' if len(saved) == 1 else 's were'} saved before the stop"
FAILED = "Failed: see the message"


def duration(seconds: float) -> str:
    """3.2 s, 45 s, 2 min 5 s."""
    if seconds < 10:
        return f"{seconds:.1f} s"
    if seconds < 60:
        return f"{seconds:.0f} s"
    m, s = divmod(int(round(seconds)), 60)
    return f"{m} min {s} s"


# Settings' pages, in the order its navigation lists them (tpt_qt.settings_window.PAGES)
SETTINGS_PAGES = ("General", "Updates", "Accounts and keys", "File limits", "Fleet data", "Depots",
                  "Stabling locations", "Corridors", "Berthing locations", "Berthing notes", "Track map names",
                  "Section 4 rules", "Crew rules")


def settings_page_in(text: str, pages: Sequence[str] = SETTINGS_PAGES) -> str:
    """The Settings page a message names, out of `pages` ('... in Settings > Accounts and keys.' -> 'Accounts and
    keys'), or '' when it names none: for the Open Settings button beside it."""
    longest = sorted(pages, key=len, reverse=True)
    for rest in text.split("Settings > ")[1:]:
        page = next((p for p in longest if rest.startswith(p)), "")
        if page:
            return page
    return ""


def problem_parts(text: str) -> Tuple[str, str]:
    """A message's headline and the rest, for the result bar: its first line, or its first sentence when that line
    is long ('Add your key in Settings > Accounts and keys.', then how to get one)."""
    first, _sep, rest = text.partition("\n")
    if len(first) > 90 and ". " in first:
        first, more = first.split(". ", 1)
        first, rest = first + ".", more + ("\n" + rest if rest else "")
    return first, rest.strip()


def took(seconds: float) -> str:
    """'Finished in 3.2 s': the status line when a run ends."""
    return "Finished in " + duration(seconds)
