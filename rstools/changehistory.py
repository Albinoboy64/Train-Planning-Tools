"""The change history (stage 11 of the plan to 5.0): each change summary's train changes are kept in the data
folder's change_history.json, with the verdicts the change check later gives them, so a later summary can say when
a change undoes an earlier one and what was found about that one. Kept: the timetables' file names, the date, and
for each train its headcode, weekdays, the kinds of change and its first departure before and after; no other
timetable detail. A summary of the same two timetables made again takes the earlier one's place; the history keeps
the latest MOST summaries, or as many of them as the file may hold (audit 5: at about 45 big ones it passed the
settings files' size limit and read as empty)."""
from __future__ import annotations

import datetime as _dt
import os
from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

MOST = 60                                   # summaries kept
SAME_TIME = 60                              # seconds: a retime back counts within a minute of the earlier time

ADDED, REMOVED, RETIMED = "Added", "Removed", "Retimed"     # (rstools.trainchange's kinds, as kept)


@dataclass
class Kept:
    """One train's change as a summary kept it."""
    train: str
    days: Tuple[int, ...]
    kinds: Tuple[str, ...]
    was: Optional[int]                      # its time before (seconds) at `at`, None when added
    now: Optional[int]                      # ... and after, None when removed
    at: str = ""                            # where: a retime's first call whose time changed (TIPLOC), else its
    #                                         first call


@dataclass
class Entry:
    old: Tuple[str, ...]                    # the timetables' file names
    new: Tuple[str, ...]
    made: str                               # dd/mm/yyyy
    trains: List[Kept]
    verdicts: Dict[str, str]                # headcode -> the change check's verdicts in words, '' none yet

    def label(self) -> str:
        return f"{', '.join(self.new)} (against {', '.join(self.old)}, summarised {self.made})"


@dataclass
class Reversal:
    train: str
    days: Tuple[int, ...]
    what: str                               # 'added back', 'removed again', 'retimed back to 07:02'
    earlier: Entry

    def text(self) -> str:
        from rstools.days import weekdays_text
        verdict = self.earlier.verdicts.get(self.train, "")
        return (f"{self.train} ({weekdays_text(list(self.days))}) is {self.what}, undoing a change in "
                f"{self.earlier.label()}" + (f"; the change check found: {verdict}" if verdict else "") + ".")


def path() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "change_history.json")


def _names(paths: Sequence[str]) -> Tuple[str, ...]:
    return tuple(sorted(os.path.basename(p) for p in paths))


def load(where: str = "") -> List[Entry]:
    from rstools.fsutil import read_json
    where = where or path()
    if not os.path.isfile(where):
        return []
    try:
        data = read_json(where, "SETTINGS_MAX_BYTES", "Change history file")
    except (OSError, ValueError):
        return []
    out = []
    for e in data.get("summaries", []) if isinstance(data, dict) else []:
        try:
            trains = [Kept(str(t[0]), tuple(int(d) for d in t[1]), tuple(str(k) for k in t[2]),
                           None if t[3] is None else int(t[3]), None if t[4] is None else int(t[4]),
                           str(t[5]) if len(t) > 5 else "")
                      for t in e["trains"]]
            out.append(Entry(tuple(e["old"]), tuple(e["new"]), str(e["made"]), trains,
                             {str(k): str(v) for k, v in (e.get("verdicts") or {}).items()}))
        except (KeyError, TypeError, ValueError, IndexError):
            continue                       # (one damaged summary is passed over, not the history)
    return out


def save(entries: Sequence[Entry], where: str = "") -> bool:
    import json

    from rstools import limits
    from rstools.fsutil import write_json
    room = limits.get("SETTINGS_MAX_BYTES") * 9 // 10
    kept: List[dict] = []
    for e in reversed(list(entries)[-MOST:]):               # (the latest first, until the file is full)
        one = {"old": list(e.old), "new": list(e.new), "made": e.made, "verdicts": dict(sorted(e.verdicts.items())),
               "trains": [[t.train, list(t.days), list(t.kinds), t.was, t.now, t.at] for t in e.trains]}
        room -= len(json.dumps(one, separators=(",", ":"))) + 1
        if room < 0:
            break
        kept.append(one)
    return write_json(where or path(), {"version": 1, "summaries": kept[::-1]}, compact=True)


def kept_of(items) -> List[Kept]:
    """A summary's items (changesummary.Item) as kept."""
    out = []
    for i in items:
        c = i.change
        kinds = tuple(k for k, _d in c.kinds)
        if RETIMED in kinds and c.was is not None:
            at, was, now = _moved(c.was, c.run)
        else:
            at = c.run.origin
            was = None if ADDED in kinds or c.was is None else c.was.dep
            now = None if REMOVED in kinds else c.run.dep
        out.append(Kept(i.headcode, tuple(i.days), kinds, was, now, at))
    return out


def _moved(was, run) -> Tuple[str, Optional[int], Optional[int]]:
    """A retimed train's first call (of the calls both runs make, in order) whose time changed: where, and its
    time before and after (the departure, else the arrival)."""
    def when(c):
        return c.dep if c.dep is not None else c.arr
    later = {c.loc: c for c in run.calls}
    for c in was.calls:
        d = later.get(c.loc)
        if d is not None and (c.arr, c.dep) != (d.arr, d.dep):
            return c.loc, when(c), when(d)
    return run.origin, was.dep, run.dep


def reversals(entries: Sequence[Entry], old_paths: Sequence[str], new_paths: Sequence[str],
              trains: Sequence[Kept], name=lambda tiploc: tiploc) -> List[Reversal]:
    """The trains of a summary (old to new) that undo a change kept from an earlier summary (any but this pair):
    a train added back that one removed, removed again that one added, or retimed back to within a minute of the
    time that one moved it from. The latest such earlier change of each train is given."""
    from rstools.clock import hhmm
    this = (_names(old_paths), _names(new_paths))
    out: List[Reversal] = []
    before: Dict[str, List[Tuple[Entry, List[Kept]]]] = defaultdict(list)     # train -> its changes, latest first
    for e in reversed(list(entries)):
        if (e.old, e.new) != this:
            mine: Dict[str, List[Kept]] = defaultdict(list)
            for k in e.trains:
                mine[k.train].append(k)
            for train, changes in mine.items():
                before[train].append((e, changes))
    for t in trains:
        for e, changes in before.get(t.train, ()):
            got = None
            for k in changes:
                if not set(k.days) & set(t.days):
                    continue
                if ADDED in t.kinds and REMOVED in k.kinds:
                    got = "added back"
                elif REMOVED in t.kinds and ADDED in k.kinds:
                    got = "removed again"
                elif (RETIMED in t.kinds and RETIMED in k.kinds and t.at == k.at and t.was != t.now
                      and None not in (t.now, k.was, t.was, k.now)
                      and abs((t.now or 0) - (k.was or 0)) <= SAME_TIME and abs((t.was or 0) - (k.now or 0))
                      <= SAME_TIME):
                    got = f"retimed back to {hhmm((t.now or 0) // 60, ':')} at {name(t.at)}"
                if got:
                    break
            if got:
                out.append(Reversal(t.train, t.days, got, e))
                break
    return out


def record(entries: List[Entry], old_paths: Sequence[str], new_paths: Sequence[str], trains: Sequence[Kept],
           today: Optional[_dt.date] = None) -> List[Entry]:
    """The history with this summary's trains kept (in place of an earlier summary of the same two timetables,
    whose verdicts are kept for the trains still in it)."""
    old, new = _names(old_paths), _names(new_paths)
    before = next((e for e in entries if (e.old, e.new) == (old, new)), None)
    verdicts = {k: v for k, v in (before.verdicts if before else {}).items() if any(t.train == k for t in trains)}
    rest = [e for e in entries if e is not before]
    return rest + [Entry(old, new, f"{today or _dt.date.today():%d/%m/%Y}", list(trains), verdicts)]


def add_verdicts(entries: List[Entry], old_paths: Sequence[str], new_paths: Sequence[str],
                 found: Dict[str, str]) -> bool:
    """The change check's verdicts (headcode -> words) put on the summary of the same two timetables; False when
    the history has no such summary."""
    old, new = _names(old_paths), _names(new_paths)
    for e in entries:
        if (e.old, e.new) == (old, new):
            e.verdicts.update(found)
            return True
    return False
