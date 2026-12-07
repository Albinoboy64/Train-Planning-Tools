"""Network Rail's timetable for every train in Great Britain (the SCHEDULE feed), for Live: fetched with the planner's
own account once a day, the day's trains picked out (a short-term plan or cancellation wins over the long-term one,
as CIF says) and kept small in the settings folder, so each train Network Rail reports can be shown on its way with
its whole planned journey.

The feed's JSON (one object a line, gzipped): {"JsonScheduleV1": {"CIF_train_uid", "CIF_stp_indicator" (P, N, O or
C), "schedule_start_date", "schedule_end_date", "schedule_days_runs" ("1111100", Monday first), "atoc_code",
"schedule_segment": {"signalling_id", "CIF_train_category", "CIF_power_type", "schedule_location": [{"location_type"
(LO, LI, LT), "tiploc_code", "arrival", "departure", "pass", "public_arrival", "public_departure", "platform",
"line"}]}}}. Short-notice trains (VSTP) arrive on the feed's VSTP_ALL topic in the same shape, inside
{"VSTPCIFMsgV1": {"schedule": {...}}}, with times to the second ("080000")."""
from __future__ import annotations

import datetime as dt
import gzip
import json
import os
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Tuple

from rstools import limits

FULL_URL = "https://publicdatafeeds.networkrail.co.uk/ntrod/CifFileAuthenticate?type=CIF_ALL_FULL_DAILY&day=toc-full"
STP_RANK = {"C": 3, "N": 2, "O": 2, "P": 1}  # which schedule of a train counts on a day (the highest)


@dataclass(slots=True)
class Call:
    tiploc: str
    arr: Optional[int]                  # seconds after the day's midnight (past 24:00 for a train after midnight)
    dep: Optional[int]
    passes: Optional[int]               # the passing time of a point it does not stop at
    platform: str = ""
    line: str = ""
    public: bool = False                # a public (advertised) stop

    @property
    def at(self) -> int:
        """When it is here: its departure, passing or arrival time."""
        for v in (self.dep, self.passes, self.arr):
            if v is not None:
                return v
        return 0


@dataclass(slots=True)
class Plan:
    uid: str
    headcode: str
    operator: str                       # ATOC code ('SN', 'TL', 'GX'...)
    category: str = ""
    power: str = ""
    calls: List[Call] = field(default_factory=list)
    short_notice: bool = False          # a VSTP train

    @property
    def start(self) -> int:
        return self.calls[0].at if self.calls else 0

    @property
    def end(self) -> int:
        return self.calls[-1].at if self.calls else 0


def _secs(text, after: int = -1) -> Optional[int]:
    """'0800', '0800H' or '080000' as seconds; carried past midnight when earlier than `after`."""
    t = (text or "").strip() if isinstance(text, str) else ""
    if len(t) < 4 or not t[:4].isascii() or not t[:4].isdecimal():
        return None
    v = int(t[:2]) * 3600 + int(t[2:4]) * 60
    if t[4:5] == "H":
        v += 30
    elif len(t) >= 6 and t[4:6].isascii() and t[4:6].isdecimal():
        v += int(t[4:6])
    while after >= 0 and v < after:
        v += 86400
    return v


def _plan_of(s: dict, short: bool = False) -> Optional[Plan]:
    seg = s.get("schedule_segment") or {}
    if isinstance(seg, list):
        seg = seg[0] if seg else {}
    locs = seg.get("schedule_location") or []
    head = (seg.get("signalling_id") or "").strip()
    plan = Plan(str(s.get("CIF_train_uid", "")).strip(), head, str(s.get("atoc_code") or "").strip(),
                str(seg.get("CIF_train_category") or ""), str(seg.get("CIF_power_type") or ""), [], short)
    last = -1
    for loc in locs:
        tip = str(loc.get("tiploc_code") or (loc.get("location") or {}).get("tiploc", {}).get("tiploc_id", "")).strip()
        if not tip:
            continue
        arr = _secs(loc.get("arrival"), last)
        dep = _secs(loc.get("departure"), arr if arr is not None else last)
        pas = _secs(loc.get("pass"), last)
        public = bool((loc.get("public_arrival") or "").strip() not in ("", "0000")
                      or (loc.get("public_departure") or "").strip() not in ("", "0000"))
        call = Call(tip, arr, dep, pas, str(loc.get("platform") or "").strip(), str(loc.get("line") or "").strip(),
                    public)
        last = max(last, call.at)
        plan.calls.append(call)
    return plan if plan.uid and len(plan.calls) >= 2 else None


def _runs_on(s: dict, day: dt.date) -> bool:
    try:
        start = dt.date.fromisoformat(str(s.get("schedule_start_date"))[:10])
        end = dt.date.fromisoformat(str(s.get("schedule_end_date"))[:10])
    except ValueError:
        return False
    days = str(s.get("schedule_days_runs") or "")
    return start <= day <= end and len(days) == 7 and days[day.weekday()] == "1"


def lines_of(path: str) -> Iterator[dict]:
    """Each JSON object of a feed file (gzipped or not), size-checked; unreadable lines are left out."""
    limits.check_size(path, "LIVE_SCHEDULE_MAX_BYTES", "timetable file")
    opener = gzip.open if _gzipped(path) else open
    with opener(path, "rt", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            try:
                got = json.loads(line)
            except ValueError:
                continue
            if isinstance(got, dict):
                yield got


def _gzipped(path: str) -> bool:
    with open(path, "rb") as fh:
        return fh.read(2) == b"\x1f\x8b"


def day_plans(objects: Iterable[dict], day: dt.date, stop: Callable[[], bool] = lambda: False) -> List[Plan]:
    """The trains running on `day`: for each train (UID) its schedule of the highest STP rank that covers the day,
    none where that is a cancellation."""
    best: Dict[str, Tuple[int, Optional[Plan]]] = {}         # (only the winner so far is kept, made small)
    for n, obj in enumerate(objects):
        if n % 20000 == 0 and stop():
            break
        s = obj.get("JsonScheduleV1")
        if not isinstance(s, dict) or str(s.get("transaction_type", "Create")).lower() == "delete":
            continue
        if not _runs_on(s, day):
            continue
        uid = str(s.get("CIF_train_uid", "")).strip()
        rank = STP_RANK.get(str(s.get("CIF_stp_indicator", "P")).strip(), 1)
        if uid and (uid not in best or rank > best[uid][0]):
            best[uid] = (rank, None if rank == STP_RANK["C"] else _plan_of(s))
    return [plan for _uid, (_rank, plan) in sorted(best.items()) if plan is not None]


def vstp_plan(body: dict, day: dt.date) -> Optional[Plan]:
    """A short-notice train from the VSTP feed, if it runs on `day` (None for a deletion or another day)."""
    msg = body.get("VSTPCIFMsgV1") if isinstance(body, dict) else None
    s = (msg or {}).get("schedule") if isinstance(msg, dict) else None
    if not isinstance(s, dict) or str(s.get("transaction_type", "Create")).lower() == "delete":
        return None
    if not _runs_on(s, day) or str(s.get("CIF_stp_indicator", "N")).strip() == "C":
        return None
    return _plan_of(s, short=True)


# ------------------------------------------------------------------------------------------- kept on this PC
def store_dir() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "livefeed")


def day_path(day: dt.date, folder: Optional[str] = None) -> str:
    return os.path.join(folder or store_dir(), f"timetable-{day.isoformat()}.json.gz")


def save_day(plans: List[Plan], day: dt.date, folder: Optional[str] = None) -> str:
    """The day's trains, kept in the settings folder (written safely); older days' files are removed."""
    from rstools.fsutil import atomic_path
    folder = folder or store_dir()
    os.makedirs(folder, exist_ok=True)
    path = day_path(day, folder)
    rows = [[p.uid, p.headcode, p.operator, p.category, p.power, int(p.short_notice),
             [[c.tiploc, c.arr, c.dep, c.passes, c.platform, c.line, int(c.public)] for c in p.calls]] for p in plans]
    with atomic_path(path) as tmp:
        with gzip.GzipFile(tmp, "wb", mtime=0) as fh:
            fh.write(json.dumps({"day": day.isoformat(), "trains": rows}, separators=(",", ":")).encode("utf-8"))
    for name in os.listdir(folder):
        if name.startswith("timetable-") and name.endswith(".json.gz") and name < f"timetable-{day.isoformat()}":
            try:
                os.remove(os.path.join(folder, name))
            except OSError:
                pass
    return path


def load_day(day: dt.date, folder: Optional[str] = None) -> Optional[List[Plan]]:
    """The day's trains as kept (None when that day has not been fetched)."""
    path = day_path(day, folder)
    if not os.path.isfile(path):
        return None
    try:
        with gzip.open(path, "rb") as fh:
            data = json.loads(fh.read().decode("utf-8"))
    except (OSError, ValueError, EOFError):
        return None
    out = []
    for row in data.get("trains", []) if isinstance(data, dict) else []:
        try:
            uid, head, op, cat, power, short, calls = row
            out.append(Plan(uid, head, op, cat, power, [Call(c[0], c[1], c[2], c[3], c[4], c[5], bool(c[6]))
                                                        for c in calls], bool(short)))
        except (TypeError, ValueError, IndexError):
            continue
    return out


def fetch(email: str, password: str, folder: Optional[str] = None, url: str = "",
          progress: Callable[[int], None] = lambda n: None, stop: Callable[[], bool] = lambda: False) -> str:
    """Download the full daily timetable with the account (to the settings folder, written safely, the size
    limited); the path. The password goes only in the request's Authorization header to Network Rail."""
    import base64
    import urllib.request                  # (web code, loaded only when Live fetches the timetable)
    from rstools.fsutil import atomic_path
    folder = folder or store_dir()
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, "timetable-full.json.gz")
    token = base64.b64encode(f"{email}:{password}".encode("utf-8")).decode("ascii")
    req = urllib.request.Request(url or FULL_URL, headers={"Authorization": f"Basic {token}",
                                               "User-Agent": "TrainPlanningTools-live"})
    most = limits.get("LIVE_SCHEDULE_MAX_BYTES")
    got = 0
    import urllib.error
    try:
        opened = urllib.request.urlopen(req, timeout=120)
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        raise OSError(f"Network Rail refused the timetable download ({code}). Check the account in Settings > Live "
                      "data, and that the SCHEDULE feed is switched on for it.") from None
    with opened as resp, atomic_path(path) as tmp:
        with open(tmp, "wb") as out:
            while True:
                if stop():
                    raise OSError("Stopped.")
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                got += len(chunk)
                if got > most:
                    raise OSError("The timetable file is larger than the File limits allow.")
                out.write(chunk)
                progress(got)
    return path


def today(at: Optional[float] = None) -> dt.date:
    return dt.date.fromtimestamp(at if at is not None else time.time())
