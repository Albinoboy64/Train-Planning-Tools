"""Words and figures a run shows in any window (no window code): the status line's Ready, Stopped and Failed, the
day picks under a row of days, how long a run took, and the Settings page a message names."""
from __future__ import annotations

import re
from typing import Dict, List, Sequence, Tuple


DAY_PICKS = (("All", lambda d: True), ("Weekdays", lambda d: d < 5), ("Weekend", lambda d: d >= 5),
             ("None", lambda d: False))


# Words of the lines a tool returns with its warnings that only inform: nothing in them needs looking at (UXR-12)
INFORMS = ("MAINT diagrams (runs to and from maintenance)", "by the siding road or platform where",
           "as the only unit of", "No link had to be inferred", "so compared there: ",
           "A VPT export has no public times", "hold the possession rows only")



def on_command_line(text: str) -> str:
    """A result's words where there is no Details to open: what the window lists there is in the log."""
    return text.replace("under Details", "in the log")


MARKED = ("Warning: ", "Note: ", "Error: ")


def informs(text: str) -> bool:
    """True for a line returned as a warning that only informs."""
    return text.startswith("Note: ") or any(words in text for words in INFORMS)


def warned(text: str, mark: str = "Warning: ") -> str:
    """A warning as the log says it: 'Warning: ...', or 'Note: ...' for one that only informs; one that carries its
    mark already keeps it (never 'Warning: Note: ...'). `mark`: another mark for the rest."""
    return text if text.startswith(MARKED) else ("Note: " if informs(text) else mark) + text


def to_heed(warnings: Sequence[str]) -> List[str]:
    """The warnings that need looking at, less those that only inform."""
    return [w for w in warnings if not informs(w)]


def by_day(said: Sequence[Tuple[int, str]]) -> List[str]:
    """(weekday, warning) pairs as lines, one for a warning several days share ('Mon–Fri: ...'), in order."""
    from rstools.days import DAY_NAMES, weekdays_text
    days: Dict[str, List[int]] = {}
    for day, text in said:
        days.setdefault(text, []).append(day)
    return [f"{DAY_NAMES[on[0]] if len(on) == 1 else weekdays_text(on)}: {text}" for text, on in days.items()]


READY = "Ready. Press F5 to run."
NOT_RUN = "Not run: see the message"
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

# ... under these headings (every page once, in the order above)
SETTINGS_GROUPS = (("The app", ("General", "Updates", "Accounts and keys", "File limits")),
                   ("Units and locations", ("Fleet data", "Depots", "Stabling locations", "Corridors")),
                   ("Charts and maps", ("Berthing locations", "Berthing notes", "Track map names")),
                   ("Rules", ("Section 4 rules", "Crew rules")))
SAVED_AT_ONCE = "Changes are saved at once."
SAVED_WITH_SAVE = "Changes are saved when you press Save."


def settings_saving(page: str) -> str:
    """The line under a Settings page's name that says how it saves."""
    if page in ("General", "File limits", "Section 4 rules", "Crew rules"):
        return SAVED_AT_ONCE
    if page == "Updates":
        return "Changes are saved at once, the access token when you press Save token."
    if page == "Accounts and keys":
        return "Changes are saved when you press Save, the days of real times and signalling tables at once."
    return SAVED_WITH_SAVE


def settings_page_in(text: str, pages: Sequence[str] = SETTINGS_PAGES) -> str:
    """The Settings page a message names, out of `pages` ('... in Settings > Accounts and keys.' -> 'Accounts and
    keys'), or '' when it names none: for the Open Settings button beside it."""
    longest = sorted(pages, key=len, reverse=True)
    for rest in text.split("Settings > ")[1:]:
        page = next((p for p in longest if rest.startswith(p)), "")
        if page:
            return page
    return ""


_SENTENCE = re.compile(r"(?<!\be\.g)(?<!\bi\.e)(?<!\betc)(?<!\bNo)\. (?=[^a-z])")     # (a full stop that ends one)


def problem_parts(text: str) -> Tuple[str, str]:
    """A message's headline and the rest, for the result bar: its first line, or its first sentence when that line
    is long ('Add your key in Settings > Accounts and keys.', then how to get one). 'e.g.' does not end one."""
    first, _sep, rest = text.strip().partition("\n")
    end = _SENTENCE.search(first) if len(first) > 90 else None
    if end is not None:
        first, more = first[:end.start() + 1], first[end.end():]
        rest = more + ("\n" + rest if rest else "")
    return first.strip(), rest.strip()


# ------------------------------------------------------------------------------------------- how a run ended
# One rule for every page (phase 2 of the plan after 5.0.29): a failure is red and is never notified as a success; a
# run that measured or matched nothing, or left something to look at, is amber and says so first; green means it ran
# and there is nothing to look at.
def result_state(look: Sequence[str] = (), failed: bool = False) -> str:
    """'error', 'warn' or 'ok' for a run that ended: `look` is what needs looking at, in words."""
    return "error" if failed else "warn" if any(look) else "ok"


MOST_SHOWN = 3          # what to look at shown in the result bar (every line of it is under Details)


def look_lines(look: Sequence[str]) -> List[str]:
    """What needs looking at, for the result bar: the first few, then how many more there are."""
    look = [t for t in look if t]
    if len(look) <= MOST_SHOWN + 1:
        return look
    return [*look[:MOST_SHOWN], f"({len(look) - MOST_SHOWN} more under Details.)"]


def result_words(parts: Sequence[str]) -> str:
    """The words under a result's title, a line each: what needs looking at first, then what the run found."""
    return "\n".join(t.strip() for t in parts if t and t.strip())


def saved_words(paths: Sequence[str], most: int = 6) -> str:
    """The files a run saved, a line each with their folder ('and 3 more' past `most`): the same on every page."""
    lines = [f"Saved: {p}" for p in paths[:most]]
    return "\n".join(lines + ([f"and {len(paths) - most} more"] if len(paths) > most else []))


def took(seconds: float, state: str = "ok") -> str:
    """'Finished in 3.2 s': the status line when a run ends, saying so when there is something to look at."""
    more = {"warn": ": something needs checking", "error": ": something failed"}.get(state, "")
    return "Finished in " + duration(seconds) + more
