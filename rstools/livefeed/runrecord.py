"""Real running kept for two years: a compact record of each GTR train's real times and cancellations (with
TRUST's reason code), made from Live's kept TRUST reports once each day has ended, so the delay check, the change
check and the other real-running reports can compare six-month timetable periods after Live's own days (90 by
default) have gone.

It lives in the delay reports' store (`delays.cache_dir()`, the settings folder's hsp-cache, beside HSP's
answers), a file a month: running-YYYY-MM.json.gz =
    {"version": 1, "days": {"YYYY-MM-DD": {TRUST train ID: [headcode, [[TIPLOC, a|d|p, planned, actual, late],
                                                                        ...], [how, reason, TIPLOC] or null]}}}
with the times in seconds from that day's midnight (UTC) and late in minutes as TRUST gives it. Cancellations wait
in cancelled-YYYY-MM-DD.jsonl in the same folder until their day is added, filed under the train's own day (the
day in its TRUST ID, nearest the day the cancellation was made in Great Britain); one heard after its day was
added stays there and is read with it. Nothing else of the feed is kept, and
nothing of the record leaves the PC (apart from the planner's own backups)."""
from __future__ import annotations

import calendar
import datetime as _dt
import gzip
import json
import os
import threading
import time
import zlib
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

from rstools.livefeed.model import Cancel, Movement

GTR = frozenset({"88"})     # TRUST's operator code for GTR (Southern, Thameslink, Great Northern, Gatwick Express)
KEEP_DAYS = 2 * 365 + 1
VERSION = 1
PREFIX, CANCELS = "running-", "cancelled-"
EVENTS = {"arrival": "a", "departure": "d", "pass": "p"}
WORDS = {v: k for k, v in EVENTS.items()}
DAYS_A_CALL = 2                     # days added each time `add_ended_days` is called (it is called every minute)
_HELD: Dict[str, Tuple[Tuple[int, int], frozenset]] = {}  # month file -> ((mtime, size), its days): not unpacked
_BUSY = threading.Lock()            # each minute (audit 5: a year's record took ~11 s, so two calls overlapped)


def folder() -> str:
    from rstools.livefeed.delays import cache_dir
    return cache_dir()


def _midnight(day: str) -> int:
    return calendar.timegm(time.strptime(day, "%Y-%m-%d"))


def _month_path(where: str, day: str) -> str:
    return os.path.join(where, f"{PREFIX}{day[:7]}.json.gz")


def _read_month(path: str) -> dict:
    from rstools import limits
    from rstools.fsutil import loads_json, read_most
    most = limits.get("RUN_RECORD_MAX_BYTES")      # (a file restored from a backup could unpack without end)
    try:
        with gzip.open(path, "rb") as fh:
            body = read_most(fh, most)
        if len(body) > most:
            return {"version": VERSION, "days": {}}
        data = loads_json(body.decode("utf-8"))
    except (OSError, ValueError, EOFError, zlib.error):     # (audit 5: a damaged deflate block is a zlib.error)
        return {"version": VERSION, "days": {}}
    if not isinstance(data, dict) or data.get("version") != VERSION or not isinstance(data.get("days"), dict):
        return {"version": VERSION, "days": {}}
    return data


def _write_month(path: str, data: dict) -> None:
    from rstools.fsutil import atomic_path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with atomic_path(path) as tmp:
        with open(tmp, "wb") as raw, gzip.GzipFile("", "wb", fileobj=raw, mtime=0) as fh:
            fh.write(json.dumps(data, separators=(",", ":"), sort_keys=True).encode("utf-8"))
    _remember(path, data)


def _stamp(path: str) -> Optional[Tuple[int, int]]:
    try:
        st = os.stat(path)
    except OSError:
        return None
    return st.st_mtime_ns, st.st_size


def _remember(path: str, data: dict) -> None:
    stamp = _stamp(path)
    if stamp is not None:
        _HELD[os.path.abspath(path)] = (stamp, frozenset(data["days"]))


def _days_in(path: str) -> frozenset:
    """The days a month file holds, unpacked only when the file is new or has changed since it was last read."""
    stamp = _stamp(path)
    got = _HELD.get(os.path.abspath(path))
    if stamp is None:
        return frozenset()
    if got is None or got[0] != stamp:
        _remember(path, _read_month(path))
        got = _HELD.get(os.path.abspath(path), (stamp, frozenset()))
    return got[1]


def days_held(where: str = "") -> Set[str]:
    where = where or folder()
    out: Set[str] = set()
    if os.path.isdir(where):
        for name in os.listdir(where):
            if name.startswith(PREFIX) and name.endswith(".json.gz"):
                out.update(_days_in(os.path.join(where, name)))
    return out


def _gb_date(t: float) -> _dt.date:
    """The date in Great Britain (GMT, or BST in summer) at the moment t."""
    from rstools.livefeed.model import summer_time
    return _dt.datetime.fromtimestamp(t + (3600 if summer_time(t) else 0), _dt.timezone.utc).date()


def train_day(train_id: str, near: _dt.date) -> _dt.date:
    """The day a train ran by its TRUST ID, whose 9th and 10th characters are the day of the month it started (the
    Open Rail Data wiki's Train Activation): the date with that day nearest `near`; `near` when the ID does not say."""
    dd = train_id[8:10]
    if len(dd) == 2 and dd.isdecimal():
        for k in (0, 1, -1, 2, -2):
            d = near + _dt.timedelta(days=k)
            if d.day == int(dd):
                return d
    return near


# ------------------------------------------------------------------------------------------------- adding
def add_cancels(cancels: Iterable[Cancel], where: str = "") -> int:
    """GTR's cancellations heard, kept by day until the day is added to the record; how many were kept."""
    where = where or folder()
    rows: Dict[str, List[str]] = {}
    for c in cancels:
        if c.toc in GTR:                    # (a cancellation is often made the evening before: the train's day)
            day = train_day(c.train_id, _gb_date(c.when)).isoformat()
            rows.setdefault(day, []).append(json.dumps(vars(c), separators=(",", ":")))
    if rows:
        os.makedirs(where, exist_ok=True)
    for day, lines in rows.items():
        with open(os.path.join(where, f"{CANCELS}{day}.jsonl"), "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    return sum(len(v) for v in rows.values())


def _cancels_of(where: str, day: str) -> Dict[str, Cancel]:
    from rstools.fsutil import loads_json
    out: Dict[str, Cancel] = {}
    path = os.path.join(where, f"{CANCELS}{day}.jsonl")
    if os.path.isfile(path):
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    c = Cancel(**loads_json(line))
                except (ValueError, TypeError):
                    continue
                if not (isinstance(c.train_id, str) and isinstance(c.headcode, str)):
                    continue                                # (audit 5: a damaged line)
                out[c.train_id] = c                     # (the last word on a train)
    return out


def day_record(moves: Iterable[Movement], cancels: Dict[str, Cancel], day: str) -> dict:
    """One day's GTR trains, compact."""
    base = _midnight(day)
    out: Dict[str, list] = {}
    for m in moves:
        if m.toc not in GTR or not m.tiploc:
            continue
        row = out.setdefault(m.train_id, [m.headcode, [], None])
        row[1].append([m.tiploc, EVENTS.get(m.event, "p"), None if m.planned is None else m.planned - base,
                       m.actual - base, m.late])
    for train_id, c in cancels.items():
        row = out.setdefault(train_id, [c.headcode, [], None])
        row[2] = [c.how, c.reason, c.tiploc]
    for row in out.values():
        row[1].sort(key=lambda p: (p[3], p[0]))
    return out


def add_ended_days(live_folder: Optional[str] = None, where: str = "", today: Optional[float] = None,
                   most: int = DAYS_A_CALL) -> List[str]:
    """Add to the record each day Live kept that has ended and is not in it yet (at most `most` a call, oldest
    first), and remove what is older than two years; the days added. A call made while another is still at work
    does nothing."""
    if not _BUSY.acquire(blocking=False):
        return []
    try:
        return _add_ended_days(live_folder, where, today, most)
    finally:
        _BUSY.release()


def _add_ended_days(live_folder: Optional[str], where: str, today: Optional[float], most: int) -> List[str]:
    from rstools.livefeed import model
    where = where or folder()
    now = time.time() if today is None else today
    this_day = time.strftime("%Y-%m-%d", time.gmtime(now))
    held = days_held(where)
    by_day: Dict[str, List[str]] = {}
    for path in model._kept_files(live_folder, None):
        day = model._kept_day(os.path.basename(path))
        if day < this_day and day not in held:
            by_day.setdefault(day, []).append(path)
    added: List[str] = []
    for day in sorted(by_day)[:most]:
        moves: Dict = {}
        for path in by_day[day]:
            model._read_kept(path, moves, None, None)
        path = _month_path(where, day)
        data = _read_month(path)
        if not data["days"] and os.path.exists(path):  # (never kept empty: damaged, so kept aside, not written over)
            _keep_damaged(path)
        data["days"][day] = day_record(moves.values(), _cancels_of(where, day), day)
        _write_month(path, data)
        try:
            os.remove(os.path.join(where, f"{CANCELS}{day}.jsonl"))
        except OSError:
            pass
        added.append(day)
    _forget_old(where, now)
    return added


def _keep_damaged(path: str) -> None:
    """A month file that cannot be read, copied aside as 'running-YYYY-MM.json (damaged).gz' (a name the record never
    reads back as a month) before a day is added to a fresh one in its place, and said in the error log (audit 5:
    its days were lost)."""
    from rstools import errorlog
    from rstools.fsutil import keep_damaged_copy
    name = os.path.basename(path)
    copy = keep_damaged_copy(path)
    kept = f" It was kept as {os.path.basename(copy)} in the same folder." if copy else ""
    errorlog.write(f"The running record's file {name} could not be read, so a new one was started.{kept}")


def _forget_old(where: str, now: float) -> None:
    cut = time.strftime("%Y-%m-%d", time.gmtime(now - KEEP_DAYS * 86400))
    if not os.path.isdir(where):
        return
    for name in os.listdir(where):
        path = os.path.join(where, name)
        if name.startswith(CANCELS) and name[len(CANCELS):len(CANCELS) + 10] < cut:
            os.remove(path)
        elif (name.startswith(PREFIX) and name.endswith(".json.gz") and name[len(PREFIX):len(PREFIX) + 7] <= cut[:7]
              and min(_days_in(path), default="") < cut):
            data = _read_month(path)
            days = {d: v for d, v in data["days"].items() if d >= cut}
            if not days:
                os.remove(path)
            elif len(days) < len(data["days"]):
                data["days"] = days
                _write_month(path, data)


# ------------------------------------------------------------------------------------------------- reading
def _point_ok(p) -> bool:
    """A point of the record as it is written: [TIPLOC, a|d|p, planned, actual, late], times whole numbers."""
    return (isinstance(p, list) and len(p) == 5 and isinstance(p[0], str) and isinstance(p[1], str)
            and type(p[3]) is int and all(v is None or type(v) is int for v in (p[2], p[4])))


def _trains(day) -> Dict[str, Tuple[str, list, Optional[list]]]:
    """A day of a month file: TRUST train ID -> (headcode, its points, its cancellation or None), any train,
    point or cancellation of the wrong shape left out (audit 5: a damaged month file, or one put back by Restore)."""
    out: Dict[str, Tuple[str, list, Optional[list]]] = {}
    if isinstance(day, dict):
        for train_id, row in day.items():
            if isinstance(row, list) and len(row) == 3 and isinstance(row[1], list):
                out[train_id] = (str(row[0]), [p for p in row[1] if _point_ok(p)],
                                 row[2] if isinstance(row[2], list) else None)
    return out


def movements(days: Iterable[str], where: str = "",
              wanted: Callable[[Movement], bool] = lambda m: True) -> List[Movement]:
    """The record's reports for the days given, as Live's own kept reports read (for days Live no longer keeps)."""
    where = where or folder()
    by_month: Dict[str, List[str]] = {}
    for day in days:
        by_month.setdefault(day[:7], []).append(day)
    out: List[Movement] = []
    for month, wanted_days in sorted(by_month.items()):
        data = _read_month(os.path.join(where, f"{PREFIX}{month}.json.gz"))
        for day in sorted(wanted_days):
            base = _midnight(day)
            for train_id, (headcode, points, _canx) in _trains(data["days"].get(day)).items():
                for tiploc, ev, planned, actual, late in points:
                    m = Movement(train_id, headcode, tiploc, "", WORDS.get(ev, "pass"), base + actual,
                                 None if planned is None else base + planned, late, "", "88")
                    if wanted(m):
                        out.append(m)
    return out


def cancellations(days: Iterable[str], where: str = "") -> List[Tuple[str, str, str, str, str, str, Optional[int]]]:
    """The cancellations kept for the days given: (day, TRUST train ID, headcode, how, reason code, TIPLOC, its
    first planned time in seconds from the day's midnight (UTC) or None), from the record, and for a day not yet
    added to it (or heard after it was), from the cancellations waiting for it. The planned times include the
    train's reports of the day before, as a day's first hour in summer is the UTC day before (negative then)."""
    where = where or folder()
    months: Dict[str, dict] = {}

    def trains_on(day: str) -> Dict[str, Tuple[str, list, Optional[list]]]:
        if day[:7] not in months:
            months[day[:7]] = _read_month(os.path.join(where, f"{PREFIX}{day[:7]}.json.gz"))
        return _trains(months[day[:7]]["days"].get(day))
    out: List[Tuple[str, str, str, str, str, str, Optional[int]]] = []
    for day in sorted(set(days)):
        held = trains_on(day)
        before = trains_on((_dt.date.fromisoformat(day) - _dt.timedelta(days=1)).isoformat())
        canx = {train_id: (row[0], list(row[2])) for train_id, row in held.items() if row[2]}
        for train_id, c in _cancels_of(where, day).items():
            canx[train_id] = (c.headcode, [c.how, c.reason, c.tiploc])
        for train_id, (headcode, said) in sorted(canx.items()):
            planned = [p[2] for p in held.get(train_id, ("", [], None))[1] if p[2] is not None]
            planned += [p[2] - 86400 for p in before.get(train_id, ("", [], None))[1] if p[2] is not None]
            how, reason, tiploc = (said + ["", "", ""])[:3]
            out.append((day, train_id, headcode, str(how), str(reason), str(tiploc),
                        min(planned) if planned else None))
    return out


def size(where: str = "") -> Tuple[int, str]:
    """(bytes on disk, the first month held as YYYY-MM or '') of the record, from the files' names and sizes."""
    where = where or folder()
    total, months = 0, []
    if os.path.isdir(where):
        for name in os.listdir(where):
            if name.startswith(PREFIX) and name.endswith(".json.gz"):
                total += os.path.getsize(os.path.join(where, name))
                months.append(name[len(PREFIX):len(PREFIX) + 7])
    return total, min(months, default="")


def in_words(where: str = "") -> str:
    """The record's size for Settings."""
    total, first = size(where)
    if not first:
        return ("Nothing kept yet: each day Live trains was on is added once the day has ended, and kept for two "
                "years.")
    month = time.strftime("%B %Y", time.strptime(first + "-01", "%Y-%m-%d"))
    return (f"{total / 1e6:.1f} MB, from {month}: GTR's real times and cancellations, a day added once it has "
            "ended and kept for two years (in the folder with HSP's answers).")
