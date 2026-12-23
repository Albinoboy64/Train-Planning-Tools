"""'Refresh when a file is saved' in Side by side (no window code): each compared file's time and size are read
every few seconds, and the comparison is run again once a changed file has stopped changing (so a file still being
saved is not read half-written)."""
from __future__ import annotations

import os
from typing import Dict, Iterable, Optional, Sequence, Tuple

Stamp = Optional[Tuple[float, int]]          # (modified time, size); None if the file cannot be looked at
Pending = Optional[Tuple[Tuple[str, Stamp], ...]]


def stamp(path: str) -> Stamp:
    try:
        st = os.stat(path)
        return (st.st_mtime, st.st_size)
    except OSError:
        return None


def read_stamps(paths: Iterable[str]) -> Dict[str, Stamp]:
    """Each file's stamp (read on a helper thread: a slow drive never holds up the window)."""
    out: Dict[str, Stamp] = {}
    for p in paths:
        try:
            out[p] = stamp(p)
        except Exception:
            out[p] = None
    return out


def named(paths: Sequence[str]) -> str:
    """Files by name for a sentence: the first three, then how many more."""
    more = f" and {len(paths) - 3} more" if len(paths) > 3 else ""
    return ", ".join(os.path.basename(p) for p in paths[:3]) + more


def gone(stamps: Dict[str, Stamp], pending: Pending) -> Tuple[str, ...]:
    """The compared files that were not there at the last look (`pending`) and still are not (`stamps`): one look
    alone can fall between the two halves of a save."""
    return tuple(p for p, st in pending or () if st is None and p in stamps and stamps[p] is None)


def gone_text(paths: Sequence[str]) -> str:
    """What the notes over the list say of compared files that have gone ('' for none)."""
    return f"No longer found: {named(paths)}. The list shows what was compared before." if paths else ""


def settled(watch: Dict[str, Stamp], stamps: Dict[str, Stamp], pending: Pending) -> Tuple[bool, Pending]:
    """(refresh now, what to remember until the next look). `watch`: the stamps when last compared; `stamps`: those
    read now; `pending`: the changed files seen at the last look. A refresh is due when the files that changed are
    the same, with the same stamps, as at the last look (the save is complete) and all can be read."""
    changed = [p for p, st in watch.items() if p in stamps and stamps[p] != st]
    if not changed:
        return False, pending
    now = tuple((p, stamps[p]) for p in changed)
    if now == pending and all(s is not None for _p, s in now):
        return True, None
    return False, now
