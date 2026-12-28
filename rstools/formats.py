"""What the app's readers met in an input and did not read: an element, field, column, record or table that
Attune, TRENT, GTR's loadings, a compendium or Network Rail has added or renamed since the reader was written.

A reader tells this module (`unread`) as it reads; a run takes the notes at its end (`take`) and puts them in its
log, so a planner sees that a file had something new before trusting an output that may have missed it. The
notes are kept for the whole process, not one run: two pages running at once each see the other's notes, which
name their file, so nothing is lost or misplaced. Each file's notes are said once per run, a file the cache
serves (rstools.filecache, not read again) included."""
from __future__ import annotations

import os
import threading
from typing import Dict, Iterable, List

_lock = threading.Lock()
_notes: Dict[str, None] = {}                  # (an ordered set)
_kept: Dict[tuple, Dict[str, None]] = {}      # each file's notes (by its name, time and size), said again
#                                               when rstools.filecache serves it
SHOWN = 8                                     # names listed in one note, the rest counted


def unread(path: str, what: str, names: Iterable[str], shown: int = SHOWN, sep: str = ", ") -> None:
    """Note that `path` had `what` (e.g. 'parts', 'columns', 'record types') this version does not read: `names`
    (the first `shown` of them listed, joined by `sep`)."""
    found = sorted({str(n) for n in names if str(n)})
    if not found:
        return
    listed = sep.join(found[:shown]) + (f" and {len(found) - shown} more" if len(found) > shown else "")
    note = (f"Note: {os.path.basename(path)} has {what} this version does not read: {listed}. The rest of the "
            "file was read as usual; if these parts matter, check the output by hand.")
    _add(path, note)


def missing(path: str, what: str, names: Iterable[str], effect: str) -> None:
    """Note that `path` lacks `what` the app reads (`names`), so `effect` ('the capacities are blank')."""
    found = sorted({str(n) for n in names if str(n)})
    if not found:
        return
    note = (f"Note: {os.path.basename(path)} has no {what} {', '.join(found)}, which this version reads, so "
            f"{effect}. They may have been renamed.")
    _add(path, note)


def cut_short(path: str) -> None:
    """Warn that `path` stops part way through: a download or copy that did not finish still reads, less its last
    trains."""
    _add(path, f"Warning: {os.path.basename(path)} looks cut off: it stops part way through, so trains after that "
               "point are missing. Export or copy the file again.")


def _add(path: str, note: str) -> None:
    with _lock:
        _notes[note] = None
        _kept.setdefault(_key(path), {})[note] = None


def _key(path: str) -> tuple:
    """The file as it is now: a changed file does not repeat what an older reading of it found."""
    plain = os.path.normcase(os.path.abspath(path.removeprefix("\\\\?\\")))
    try:
        st = os.stat(path)
    except OSError:
        return (plain,)
    return plain, st.st_mtime_ns, st.st_size


def say(note: str) -> None:
    """A note about the run itself, not a file it read (its output's name shortened)."""
    with _lock:
        _notes[note] = None


def again(path: str) -> None:
    """Say a file's notes again: the cache gave a run what an earlier reading of the unchanged file found."""
    with _lock:
        for note in _kept.get(_key(path), ()):
            _notes[note] = None


def noted(path: str) -> bool:
    """Whether reading this file, as it is now, found anything to note."""
    with _lock:
        return bool(_kept.get(_key(path)))


def take() -> List[str]:
    """The notes since the last take, oldest first; afterwards there are none."""
    with _lock:
        out = list(_notes)
        _notes.clear()
    return out
