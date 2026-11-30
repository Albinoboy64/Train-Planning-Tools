"""'Refresh when a file is saved' in the Live View (no window code): each compared file's time and size are read
every few seconds, and the comparison is run again once a changed file has stopped changing (so a file still being
saved is not read half-written)."""
from __future__ import annotations

import os
from typing import Dict, Iterable, Optional, Tuple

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
