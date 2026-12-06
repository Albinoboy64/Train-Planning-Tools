"""Recent files offered under a file box, and the rule for which suggestions match what is typed (no window
code): the Tk window's suggestion lists (rstools.autocomplete) and the Qt window's file boxes use the same."""
from __future__ import annotations

import ntpath
import re
from typing import Callable, Dict, Iterable, List, Sequence, Tuple


MISSING = " (moved, renamed or deleted)"


class Choice(str):
    """A suggestion that is shown differently from the text it puts in the box: a recent file is listed by its
    name (`label`) but its full path goes in the box; `missing` files are shown in red and cannot be taken."""
    label: str
    missing: bool

    def __new__(cls, value: str, label: str = "", missing: bool = False):
        obj = super().__new__(cls, value)
        obj.label = label or value
        obj.missing = missing
        return obj

    def __reduce__(self):
        return (Choice, (str(self), self.label, self.missing))


def _label(n: str) -> str:
    return getattr(n, "label", n)


def recent_choices(paths: Iterable[str], full: bool, exists: Callable[[str], bool]) -> List[Choice]:
    """Recent files as suggestions: the file name only (unless `full`), with its folder added where two files
    share a name, and ' (moved, renamed or deleted)' after a file that is no longer there."""
    paths = list(paths)
    names: Dict[str, int] = {}
    for p in paths:
        key = ntpath.basename(p).casefold()
        names[key] = names.get(key, 0) + 1
    out = []
    for p in paths:
        base = ntpath.basename(p) or p
        if full:
            label = p
        elif names[base.casefold()] > 1:
            label = f"{base}  -  {ntpath.basename(ntpath.dirname(p)) or ntpath.dirname(p)}"
        else:
            label = base
        missing = not exists(p)
        out.append(Choice(p, label + (MISSING if missing else ""), missing))
    return out


def matches(typed: str, names: Sequence[str], limit: int = 200) -> List[str]:
    """Names matching the typed text, best first (starts with, then a word starts with, then contains). A Choice
    matches on what it shows as well as its text (a recent file's name or its full path)."""
    t = " ".join(typed.split()).casefold()
    if not t:
        return list(names)[:limit]
    ranked: Tuple[List[str], List[str], List[str]] = ([], [], [])
    for n in names:
        texts = {n.casefold(), _label(n).casefold()}
        if any(x.startswith(t) for x in texts):
            ranked[0].append(n)
        elif any(w.startswith(t) for x in texts for w in re.split(r"[\s\-/\\(),.&'_]+", x) if w):
            ranked[1].append(n)
        elif any(t in x for x in texts):
            ranked[2].append(n)
    return (ranked[0] + ranked[1] + ranked[2])[:limit]
