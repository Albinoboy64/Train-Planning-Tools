"""Real running kept for two years: a compact record of each GTR train's real times and cancellations (with
TRUST's reason code), made from Live's kept TRUST reports once each day has ended, so the delay reports and the
later stages can compare six-month timetable periods after Live's own days (90 by default) have gone.

It lives in the delay reports' store (`delays.cache_dir()`, the settings folder's hsp-cache, beside HSP's
answers), a file a month: running-YYYY-MM.json.gz =
    {"version": 1, "days": {"YYYY-MM-DD": {TRUST train ID: [headcode, [[TIPLOC, a|d|p, planned, actual, late],
                                                                        ...], [how, reason, TIPLOC] or null]}}}
with the times in seconds from that day's midnight (UTC) and late in minutes as TRUST gives it. Cancellations wait
in cancelled-YYYY-MM-DD.jsonl in the same folder until their day is added. Nothing else of the feed is kept, and
nothing of the record leaves the PC (apart from the planner's own backups)."""
from __future__ import annotations

import calendar
import gzip
import json
import os
import time
from typing import Callable, Dict, Iterable, List, Optional, Set, Tuple

from rstools.livefeed.model import Cancel, Movement

GTR = frozenset({"88"})     # TRUST's operator code for GTR (Southern, Thameslink, Great Northern, Gatwick Express)
KEEP_DAYS = 2 * 365 + 1
VERSION = 1
PREFIX, CANCELS = "running-", "cancelled-"
EVENTS = {"arrival": "a", "departure": "d", "pass": "p"}
WORDS = {v: k for k, v in EVENTS.items()}
DAYS_A_CALL = 2                     # days added each time `add_ended_days` is called (it is called every minute)


def folder() -> str:
    from rstools.livefeed.delays import cache_dir
    return cache_dir()


def _midnight(day: str) -> int:
    return calendar.timegm(time.strptime(day, "%Y-%m-%d"))


def _month_path(where: str, day: str) -> str:
    return os.path.join(where, f"{PREFIX}{day[:7]}.json.gz")


def _read_month(path: str) -> dict:
    try:
        with gzip.open(path, "rt", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError, EOFError):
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


def days_held(where: str = "") -> Set[str]:
    where = where or folder()
    out: Set[str] = set()
    if os.path.isdir(where):
        for name in os.listdir(where):
            if name.startswith(PREFIX) and name.endswith(".json.gz"):
                out.update(_read_month(os.path.join(where, name))["days"])
    return out


# ------------------------------------------------------------------------------------------------- adding
def add_cancels(cancels: Iterable[Cancel], where: str = "") -> int:
    """GTR's cancellations heard, kept by day until the day is added to the record; how many were kept."""
    where = where or folder()
    rows: Dict[str, List[str]] = {}
    for c in cancels:
        if c.toc in GTR:
            day = time.strftime("%Y-%m-%d", time.gmtime(c.when))
            rows.setdefault(day, []).append(json.dumps(vars(c), separators=(",", ":")))
    if rows:
        os.makedirs(where, exist_ok=True)
    for day, lines in rows.items():
        with open(os.path.join(where, f"{CANCELS}{day}.jsonl"), "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
    return sum(len(v) for v in rows.values())


def _cancels_of(where: str, day: str) -> Dict[str, Cancel]:
    out: Dict[str, Cancel] = {}
    path = os.path.join(where, f"{CANCELS}{day}.jsonl")
    if os.path.isfile(path):
        with open(path, encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    c = Cancel(**json.loads(line))
                except (ValueError, TypeError):
                    continue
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
    first), and remove what is older than two years; the days added."""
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
        data["days"][day] = day_record(moves.values(), _cancels_of(where, day), day)
        _write_month(path, data)
        try:
            os.remove(os.path.join(where, f"{CANCELS}{day}.jsonl"))
        except OSError:
            pass
        added.append(day)
    _forget_old(where, now)
    return added


def _forget_old(where: str, now: float) -> None:
    cut = time.strftime("%Y-%m-%d", time.gmtime(now - KEEP_DAYS * 86400))
    if not os.path.isdir(where):
        return
    for name in os.listdir(where):
        path = os.path.join(where, name)
        if name.startswith(CANCELS) and name[len(CANCELS):len(CANCELS) + 10] < cut:
            os.remove(path)
        elif name.startswith(PREFIX) and name.endswith(".json.gz") and name[len(PREFIX):len(PREFIX) + 7] <= cut[:7]:
            data = _read_month(path)
            days = {d: v for d, v in data["days"].items() if d >= cut}
            if not days:
                os.remove(path)
            elif len(days) < len(data["days"]):
                data["days"] = days
                _write_month(path, data)


# ------------------------------------------------------------------------------------------------- reading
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
            for train_id, row in data["days"].get(day, {}).items():
                headcode, points = str(row[0]), row[1]
                for tiploc, ev, planned, actual, late in points:
                    m = Movement(train_id, headcode, tiploc, "", WORDS.get(ev, "pass"), base + actual,
                                 None if planned is None else base + planned, late, "", "88")
                    if wanted(m):
                        out.append(m)
    return out


def cancellations(days: Iterable[str], where: str = "") -> List[Tuple[str, str, str, str, str, str, Optional[int]]]:
    """The cancellations kept for the days given: (day, TRUST train ID, headcode, how, reason code, TIPLOC, its
    first planned time in seconds from the day's midnight or None), from the record, and for a day not yet added
    to it, from the cancellations waiting for it."""
    where = where or folder()
    by_month: Dict[str, List[str]] = {}
    for day in days:
        by_month.setdefault(day[:7], []).append(day)
    out: List[Tuple[str, str, str, str, str, str, Optional[int]]] = []
    for month, wanted_days in sorted(by_month.items()):
        data = _read_month(os.path.join(where, f"{PREFIX}{month}.json.gz"))
        for day in sorted(wanted_days):
            held = data["days"].get(day)
            if held is None:
                for train_id, c in sorted(_cancels_of(where, day).items()):
                    out.append((day, train_id, c.headcode, c.how, c.reason, c.tiploc, None))
                continue
            for train_id, row in sorted(held.items()):
                if not row[2]:
                    continue
                planned = [p[2] for p in row[1] if p[2] is not None]
                how, reason, tiploc = (list(row[2]) + ["", "", ""])[:3]
                out.append((day, train_id, str(row[0]), str(how), str(reason), str(tiploc),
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
