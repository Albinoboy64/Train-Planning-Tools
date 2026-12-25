"""Network Rail's timetable for every train in Great Britain (the SCHEDULE feed), for Live: fetched with the planner's
own account once a day, the day's trains picked out (a short-term plan or cancellation wins over the long-term one,
as CIF says) and kept small in the settings folder, so each train Network Rail reports can be shown on its way with
its whole planned journey.

The feed's JSON (one object a line, gzipped): {"JsonScheduleV1": {"CIF_train_uid", "CIF_stp_indicator" (P, N, O or C),
"schedule_start_date", "schedule_end_date", "schedule_days_runs" ("1111100", Monday first), "atoc_code",
"schedule_segment": {"signalling_id", "CIF_train_service_code", "CIF_train_category", "CIF_power_type",
"CIF_timing_load" (a unit's class, or a code for the stock), "CIF_speed" (mph), "schedule_location": [{"location_type"
(LO, LI, LT), "tiploc_code", "arrival", "departure", "pass", "public_arrival", "public_departure", "platform", "line"
(the line it leaves by), "path" (the line it arrives by)}]}}}. Short-notice trains (VSTP) arrive on the feed's VSTP_ALL
topic in the same shape, inside {"VSTPCIFMsgV1": {"schedule": {...}}}, with times to the second ("080000")."""
from __future__ import annotations

import datetime as dt
import gzip
import json
import os
import re
import time
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, Iterator, List, Optional, Tuple

from rstools import clock, limits
from rstools.livefeed.download import SCHEDULE_URL as FULL_URL

STP_RANK = {"C": 3, "N": 2, "O": 2, "P": 1}  # which schedule of a train counts on a day (the highest)
FULL_NAME = "timetable-full.json.gz"         # the whole file, as fetched


@dataclass(slots=True)
class Call:
    tiploc: str
    arr: Optional[int]                  # seconds after the day's midnight (past 24:00 for a train after midnight)
    dep: Optional[int]
    passes: Optional[int]               # the passing time of a point it does not stop at
    platform: str = ""
    line: str = ""
    public: bool = False                # a public (advertised) stop
    path: str = ""                      # the line it arrives by (line: the one it leaves by)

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
    timing_load: str = ""               # CIF's timing load: a unit's class ('377') or a code for the stock
    top_speed: int = 0                  # the speed it is timed at, mph (0 not given)
    service: str = ""                   # its 8-digit train service code (rstools.livefeed.servicecodes names it)

    @property
    def start(self) -> int:
        return self.calls[0].at if self.calls else 0

    @property
    def end(self) -> int:
        return self.calls[-1].at if self.calls else 0


POWER = {"D": "Diesel locomotive", "DEM": "Diesel-electric unit", "DMU": "Diesel unit", "E": "Electric locomotive",
         "ED": "Electro-diesel locomotive", "EML": "Electric unit with a locomotive", "EMU": "Electric unit",
         "HST": "High speed train"}
DMU_LOADS = {"69": "Class 172", "A": "Class 141 to 144", "E": "Class 158, 168, 170 or 175", "N": "Class 165/0",
             "S": "Class 150, 153, 155 or 156", "T": "Class 165/1 or 166", "V": "Class 220 or 221", "X": "Class 159"}


def stock_text(plan: "Plan") -> str:
    """What a train is timed for, in words, from its timing load and power type: 'Booked as Class 377, timed at
    100 mph' ('' when the timetable says neither). A unit's class is the class it is timed for, not a unit
    number: Network Rail's open feeds do not say which units work a train."""
    load, power = plan.timing_load, plan.power
    if len(load) == 3 and load.isascii() and load.isdecimal() and power in ("EMU", "DMU", "DEM", "EML", "HST"):
        what = f"Class {load}"
    elif power in ("DMU", "DEM") and load in DMU_LOADS:
        what = DMU_LOADS[load]
    elif power in ("D", "E", "ED") and load.isascii() and load.isdecimal() and int(load) > 0:
        what = f"{POWER[power].lower()}, {int(load):,} tonnes behind it"
    else:
        what = POWER.get(power, "").lower()
    said = f"Booked as {what}" if what else ""
    if plan.top_speed:
        said = f"{said}, timed at {plan.top_speed} mph" if said else f"Timed at {plan.top_speed} mph"
    return said


def _service(text) -> str:
    t = str(text or "").strip()
    return t if len(t) == 8 and t.isascii() and t.isdecimal() else ""


def _plan_of(s: dict, short: bool = False) -> Optional[Plan]:
    seg = s.get("schedule_segment") or {}
    if isinstance(seg, list):
        seg = seg[0] if seg else {}
    locs = seg.get("schedule_location") or []
    head = (seg.get("signalling_id") or "").strip()
    speed = str(seg.get("CIF_speed") or "").strip()
    plan = Plan(str(s.get("CIF_train_uid", "")).strip(), head, str(s.get("atoc_code") or "").strip(),
                str(seg.get("CIF_train_category") or ""), str(seg.get("CIF_power_type") or ""), [], short,
                str(seg.get("CIF_timing_load") or "").strip()[:8],
                int(speed) if speed.isascii() and speed.isdecimal() and int(speed) <= 250 else 0,
                _service(seg.get("CIF_train_service_code")))
    kept, times = [], []
    for loc in locs:
        tip = str(loc.get("tiploc_code") or (loc.get("location") or {}).get("tiploc", {}).get("tiploc_id", "")).strip()
        if tip:
            kept.append((tip, loc))
            times += [clock.feed_secs(loc.get(k)) for k in ("arrival", "pass", "departure")]
    times = clock.unroll(times)                     # (past midnight only when more than six hours earlier)
    for n, (tip, loc) in enumerate(kept):
        arr, pas, dep = times[3 * n:3 * n + 3]
        public = bool((loc.get("public_arrival") or "").strip() not in ("", "0000")
                      or (loc.get("public_departure") or "").strip() not in ("", "0000"))
        call = Call(tip, arr, dep, pas, str(loc.get("platform") or "").strip(), str(loc.get("line") or "").strip(),
                    public, str(loc.get("path") or "").strip())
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
    import zlib
    opener = gzip.open if _gzipped(path) else open
    try:
        with opener(path, "rt", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    got = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                if isinstance(got, dict):
                    yield got
    except (zlib.error, EOFError):
        raise OSError("Network Rail's timetable file is damaged, so it will be fetched again.") from None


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


_KEPT_START = re.compile(rb'"schedule_start_date"\s*:\s*"([0-9-]{10})')
_KEPT_END = re.compile(rb'"schedule_end_date"\s*:\s*"([0-9-]{10})')
_CANCELLED = re.compile(rb'"CIF_stp_indicator"\s*:\s*"C"')


def day_records(path: str, day: dt.date, operators: Iterable[str],
                stop: Callable[[], bool] = lambda: False) -> List[dict]:
    """From a full timetable file: the schedules of `operators` (ATOC codes) that run on `day`, with every
    cancellation for it (one names no operator), as day_plans takes them. Each line is looked at before it is read as
    JSON, as most are other operators' or other dates'."""
    limits.check_size(path, "LIVE_SCHEDULE_MAX_BYTES", "timetable file")
    import zlib
    codes = "|".join(re.escape(o) for o in operators)
    ours = re.compile(rb'"atoc_code"\s*:\s*"(?:' + codes.encode("ascii") + rb')"')
    on = day.isoformat().encode("ascii")
    out: List[dict] = []
    opener = gzip.open if _gzipped(path) else open
    try:
        with opener(path, "rb") as fh:
            for n, line in enumerate(fh):
                if n % 20000 == 0 and stop():
                    break
                start, end = _KEPT_START.search(line), _KEPT_END.search(line)
                if start is None or end is None or not start[1] <= on <= end[1] or not (
                        ours.search(line) or _CANCELLED.search(line)):
                    continue
                try:
                    got = json.loads(line)
                except (ValueError, RecursionError):
                    continue
                s = got.get("JsonScheduleV1") if isinstance(got, dict) else None
                if isinstance(s, dict) and _runs_on(s, day):
                    out.append(got)
    except (zlib.error, EOFError):
        raise OSError(f"{os.path.basename(path)} is damaged, so it cannot be read.") from None
    return out


def made_on(path: str) -> Optional[dt.date]:
    """The date a full timetable file was made, from its first line (JsonTimetableV1's timestamp); None when it does
    not say. It has every schedule for that date and later, and none that had ended before it."""
    import zlib
    opener = gzip.open if _gzipped(path) else open
    try:
        with opener(path, "rb") as fh:
            line = fh.readline(100_000)
        return dt.date.fromtimestamp(int(json.loads(line)["JsonTimetableV1"]["timestamp"]))
    except (zlib.error, EOFError, gzip.BadGzipFile):
        raise OSError(f"{os.path.basename(path)} is damaged, so it cannot be read.") from None
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError):
        return None


def full_path(folder: Optional[str] = None) -> str:
    """The full timetable file as Live last fetched it (fetch)."""
    return os.path.join(folder or store_dir(), FULL_NAME)


def vstp_plan(body: dict, day: dt.date) -> Optional[Plan]:
    """A short-notice train from the VSTP feed, if it runs on `day` (None for a deletion or another day)."""
    msg = body.get("VSTPCIFMsgV1") if isinstance(body, dict) else None
    s = (msg or {}).get("schedule") if isinstance(msg, dict) else None
    if not isinstance(s, dict) or str(s.get("transaction_type", "Create")).lower() == "delete":
        return None
    if not _runs_on(s, day) or str(s.get("CIF_stp_indicator", "N")).strip() == "C":
        return None
    return _plan_of(s, short=True)


def vstp_plan_from_bytes(body: bytes, day: dt.date) -> Optional[Plan]:
    """A VSTP feed message as it arrives (JSON bytes): its train, as vstp_plan; None too when it cannot be read."""
    try:
        return vstp_plan(json.loads(body.decode("utf-8", "replace")), day)
    except (ValueError, RecursionError):
        return None


# ------------------------------------------------------------------------------------------- kept on this PC
def store_dir() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "livefeed")


def day_path(day: dt.date, folder: Optional[str] = None) -> str:
    return os.path.join(folder or store_dir(), f"timetable-{day.isoformat()}.json.gz")


def save_day(plans: List[Plan], day: dt.date, folder: Optional[str] = None) -> str:
    """The day's trains, kept in the settings folder (written safely); files older than the day before are removed
    (the day before's is kept for its trains still running after midnight)."""
    from rstools.fsutil import atomic_path
    folder = folder or store_dir()
    os.makedirs(folder, exist_ok=True)
    path = day_path(day, folder)
    rows = [[p.uid, p.headcode, p.operator, p.category, p.power, int(p.short_notice),
             [[c.tiploc, c.arr, c.dep, c.passes, c.platform, c.line, int(c.public), c.path] for c in p.calls],
             p.timing_load, p.top_speed, p.service]
            for p in plans]
    with atomic_path(path) as tmp:
        with gzip.GzipFile(tmp, "wb", mtime=0) as fh:
            fh.write(json.dumps({"day": day.isoformat(), "trains": rows}, separators=(",", ":")).encode("utf-8"))
    before = (day - dt.timedelta(days=1)).isoformat()
    for name in os.listdir(folder):
        if name.startswith("timetable-") and name.endswith(".json.gz") and name < f"timetable-{before}":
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
        from rstools import limits
        from rstools.fsutil import read_most
        most = limits.get("LIVE_SCHEDULE_MAX_BYTES")
        with gzip.open(path, "rb") as fh:
            raw = read_most(fh, most)                   # (never more than the limit, however far it unpacks)
        if len(raw) > most:
            return None
        data = json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, EOFError, RecursionError):
        return None
    out = []
    for row in data.get("trains", []) if isinstance(data, dict) else []:
        try:
            uid, head, op, cat, power, short, calls = row[:7]
            load, speed = (str(row[7]), int(row[8])) if len(row) >= 9 else ("", 0)
            service = _service(row[9]) if len(row) >= 10 else ""      # (kept since 4.35.20)
            kept = [Call(c[0], c[1], c[2], c[3], c[4], c[5], bool(c[6]), str(c[7]) if len(c) > 7 else "")
                    for c in calls]
            out.append(Plan(uid, head, op, cat, power, kept, bool(short), load, speed, service))
        except (TypeError, ValueError, IndexError):
            continue
    return out


def fetch(email: str, password: str, folder: Optional[str] = None, url: str = "",
          progress: Callable[[int], None] = lambda n: None, stop: Callable[[], bool] = lambda: False) -> str:
    """Download the full daily timetable with the account (rstools.livefeed.download); the path."""
    from rstools.livefeed import download
    try:
        return download.fetch(email, password, url or FULL_URL, FULL_NAME, folder or store_dir(),
                              "LIVE_SCHEDULE_MAX_BYTES", progress, stop)
    except OSError as exc:
        if "refused" in str(exc):
            raise OSError(str(exc) + " The timetable is Network Rail's SCHEDULE feed.") from None
        raise


PUBLISHED = 6 * 3600 + 1800         # seconds after midnight (06:30): the day's timetable file is out by then


def published(day: dt.date) -> dt.datetime:
    return dt.datetime.combine(day, dt.time()) + dt.timedelta(seconds=PUBLISHED)


def early(day: dt.date, folder: Optional[str] = None) -> bool:
    """Whether the day's timetable kept was fetched before that morning's file was published, so from the day
    before's file (audit 5: Live fetched it just after midnight and kept it all day)."""
    try:
        fetched = dt.datetime.fromtimestamp(os.path.getmtime(day_path(day, folder)))
    except (OSError, OverflowError, ValueError):
        return False
    return fetched < published(day)


def today(at: Optional[float] = None) -> dt.date:
    return dt.date.fromtimestamp(at if at is not None else time.time())
