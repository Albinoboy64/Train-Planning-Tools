"""Trains where they are now, from Network Rail's feeds: the train describer's berth steps (TD: CA step, CB cancel, CC
interpose; CT is a heart-beat) and train movements (TRUST: 0003, each train's actual time at a place against its
planned one). SMART says which place (STANOX) and platform a berth step is, CORPUS which TIPLOC a STANOX is; both are
the open data platform's reference files, read once.

Message formats (Network Rail's JSON): TD messages arrive as a list of {"CA_MSG": {"time", "area_id", "msg_type",
"from", "to", "descr"}}, and the signalling (S-class: SF, SG, SH) as {"SF_MSG": {"time", "area_id", "address",
"data"}}, decoded and learned in rstools.livefeed.sclass; TRUST as a list of {"header": {"msg_type",
"msg_queue_timestamp"}, "body": {"train_id", "loc_stanox", "actual_timestamp", "planned_timestamp",
"timetable_variation", "variation_status", "platform", "event_type"}}; besides movements (0003) TRUST sends
activations (0001), cancellations (0002), reinstatements (0005), changes of origin (0006: the train starts at
loc_stanox), changes of identity (0007: a freight or engineering train given a new headcode, revised_train_id)
and changes of location (0008: it calls at loc_stanox instead of original_loc_stanox).

In British Summer Time seven of TRUST's time fields (SUMMER_FAST) arrive an hour fast (the Open Rail Data wiki's
Train Movements page); _summer_fix takes the hour off, judging from each movement's actual time against the time
the message was queued (always right) whether Network Rail still sends them so."""
from __future__ import annotations

import gzip
import json
import os
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple

from rstools import limits
from rstools.livefeed.recording import line_of

STALE = 20 * 60                     # seconds: a train not heard of for this long is no longer shown


@dataclass
class LiveTrain:
    headcode: str
    seen: float                     # when last heard of (seconds since 1970, the feed's time)
    area: str = ""                  # its berth now (train describer)
    berth: str = ""
    tiploc: str = ""                # the place it was last at (a berth step SMART names, or a TRUST report)
    platform: str = ""
    late: Optional[int] = None      # minutes late (negative: early), from TRUST
    train_id: str = ""              # TRUST's ten-character ID
    event: str = ""                 # 'arrival', 'departure' or 'pass' (TRUST), or 'berth' (TD)
    stanox: str = ""                # the place TRUST last named (kept to find its TIPLOC once CORPUS is read)
    came_from: str = ""             # the berth it stepped from (a step's place, once SMART is read)
    uid: str = ""                   # its timetable's train UID (from TRUST's activation), to find its plan
    cancelled: bool = False         # TRUST reported it cancelled
    stepped: float = 0.0            # when it last stepped into a berth (train describer; 0: not known)
    step_secs: float = 0.0          # how long it took over the berth before (0: not known)
    before: str = ""                # the berth it was in before came_from (with step_secs, how fast it is going)
    line: str = ""                  # the line it is on at tiploc (SMART's line for its last berth step)
    origin: str = ""                # where it now starts (TRUST change of origin: its timetable's calls before are
    #                                 not run)
    swaps: Tuple[Tuple[str, str], ...] = ()   # (timetabled place, place it calls at instead), TRUST change of location
    cut_at: str = ""                # where it now ends (TRUST cancelled it en route from there)
    ended: float = 0.0              # when it finished (TRUST: terminated, or cancelled where it was); 0 running
    next_tiploc: str = ""           # where TRUST expects it to report next ...
    next_secs: float = 0.0          # ... and its running time there (seconds), from its last departure or pass
    off_route: bool = False         # TRUST last reported it at a place not in its timetable (diverted)
    direction: str = ""             # 'up' or 'down' (TRUST's automatic reports, or SMART's for its berth step)


@dataclass
class Movement:
    """One TRUST report, kept for the actual-against-planned report."""
    train_id: str
    headcode: str
    tiploc: str
    stanox: str
    event: str
    actual: int                     # seconds since 1970 (UTC)
    planned: Optional[int]
    late: Optional[int]
    platform: str = ""


SUMMER_FAST = ("gbtt_timestamp", "planned_timestamp", "actual_timestamp", "canx_timestamp", "dep_timestamp",
               "orig_dep_timestamp", "original_loc_timestamp")
ENDED_SHOWN = 2 * 60                # seconds a finished train is still shown where it finished
DAY_OUT = 23 * 3600                 # seconds: a TD message this far from this PC's clock may have the wrong day ...
NEAR_NOW = 2 * 3600                 # ... when a day on brings it this near (a message dated a day early)
IGNORED_AREAS = {"Z1"}              # train describers that are tests (the Open Rail Data wiki)
FAST_BY = 30 * 60                   # seconds: a movement's actual time this far past its message's queue time is fast
MOST_HELD = 2_000_000                # TD messages held for the recording between saves (a minute is ~5,000)


def _ms_exact(v) -> int:
    """A message's time in milliseconds (now when it has none)."""
    try:
        return int(str(v))
    except (TypeError, ValueError):
        return int(time.time() * 1000)


def summer_time(t: float) -> bool:
    """Whether the moment t (seconds since 1970) is in British Summer Time: from 01:00 GMT on the last Sunday of
    March to 01:00 GMT on the last Sunday of October."""
    import calendar
    year = time.gmtime(t).tm_year

    def last_sunday(month: int) -> float:
        day = max(d for d in range(25, 32) if d <= calendar.monthrange(year, month)[1]
                  and calendar.weekday(year, month, d) == 6)
        return calendar.timegm((year, month, day, 1, 0, 0))
    return last_sunday(3) <= t < last_sunday(10)


def _num(v) -> Optional[int]:
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


def _ms(v) -> Optional[int]:
    try:
        return int(int(str(v)) / 1000)
    except (TypeError, ValueError):
        return None


class Reference:
    """SMART's berth steps and CORPUS's STANOX to TIPLOC, read from the reference files."""

    def __init__(self) -> None:
        self.steps: Dict[Tuple[str, str, str], Tuple[str, str]] = {}     # (area, from, to) -> (STANOX, platform)
        self.lines: Dict[Tuple[str, str, str], str] = {}                 # (area, from, to) -> line it is on there
        self.ways: Dict[Tuple[str, str, str], str] = {}                  # (area, from, to) -> 'up' or 'down'
        self.berths: Dict[Tuple[str, str], str] = {}                     # (area, berth) -> STANOX
        self.tiplocs: Dict[str, str] = {}                                # STANOX -> TIPLOC
        self.use_places = True                                           # ... else the shipped timing points'
        self._places: Optional[Dict[str, str]] = None

    def tiploc(self, stanox: str) -> str:
        """The TIPLOC of a STANOX: CORPUS's, else the shipped timing points' (BPLAN, rstools.network.places)."""
        stanox = (stanox or "").strip()
        got = self.tiplocs.get(stanox, "")
        if got or not stanox or not self.use_places:
            return got
        if self._places is None:
            from rstools.network.places import by_stanox
            self._places = by_stanox()
        return self._places.get(stanox, "")

    @classmethod
    def read(cls, smart: Optional[str], corpus: Optional[str]) -> "Reference":
        ref = cls()
        for row in _rows(smart, "BERTHDATA"):
            area, a, b = str(row.get("TD", "")).strip(), str(row.get("FROMBERTH", "")).strip(), \
                str(row.get("TOBERTH", "")).strip()
            stanox = str(row.get("STANOX", "")).strip()
            if area and stanox:
                ref.steps[(area, a, b)] = (stanox, str(row.get("PLATFORM", "")).strip())
                line = str(row.get("TOLINE") or row.get("FROMLINE") or "").strip()
                if line:
                    ref.lines[(area, a, b)] = line
                way = {"A": "up", "B": "up", "C": "down", "D": "down"}.get(str(row.get("EVENT", "")).strip().upper())
                if way:
                    ref.ways[(area, a, b)] = way
                if b:
                    ref.berths.setdefault((area, b), stanox)
        for row in _rows(corpus, "TIPLOCDATA"):
            stanox, tip = str(row.get("STANOX", "")).strip(), str(row.get("TIPLOC", "")).strip()
            if stanox and tip:
                ref.tiplocs.setdefault(stanox, tip)
        return ref


def _rows(path: Optional[str], key: str) -> List[dict]:
    """The rows of a reference file (JSON, or JSON gzipped), size-checked; [] when there is none."""
    if not path or not os.path.isfile(path):
        return []
    limits.check_size(path, "LIVE_REFERENCE_MAX_BYTES", "reference file")
    with open(path, "rb") as fh:
        packed = fh.read(2) == bytes((0x1F, 0x8B))     # (gzipped or not, whatever its name says)
    most = limits.get("LIVE_REFERENCE_UNPACKED_MAX_BYTES")
    text = bytearray()
    with (gzip.open(path, "rb") if packed else open(path, "rb")) as fh:
        while chunk := fh.read(1 << 20):            # (read a piece at a time: a planted file that unpacks to far
            text += chunk                           # more is refused before it fills the memory)
            if len(text) > most:
                raise limits.TooLargeError(f"The reference file {os.path.basename(path)} unpacks to more than "
                                           f"{limits.size_text(most)}, so it was not read.")
    data = json.loads(text.decode("utf-8", "replace"))
    rows = data.get(key, []) if isinstance(data, dict) else []
    return [r for r in rows if isinstance(r, dict)]


class LiveState:
    """Every train heard of, kept up to date as messages arrive (from the feed's thread; read from the window's)."""

    def __init__(self, ref: Optional[Reference] = None) -> None:
        self.ref = ref or Reference()
        self.trains: Dict[str, LiveTrain] = {}
        self.berths: Dict[Tuple[str, str], str] = {}       # (area, berth) -> headcode in it
        self.movements: List[Movement] = []                # TRUST reports not yet kept to disk
        self.uids: Dict[str, str] = {}                     # TRUST train ID -> timetable UID (activations)
        self.actuals: Dict[str, List[Movement]] = {}       # TRUST train ID -> its reports today (its panel)
        self.messages = 0
        self.original: Dict[str, str] = {}                 # a changed TRUST train ID -> its first (activation) ID
        self.renamed: Dict[str, str] = {}                  # first TRUST train ID -> its headcode now (0007)
        self.clock = time.time                             # this PC's clock (a test sets its own)
        self.summer_fast = True                            # TRUST's times still an hour fast in summer (judged)
        self.signalling: Any = None                        # rstools.livefeed.sclass.Signalling, given by Live
        self.recording: Optional[List[str]] = None         # TD messages to keep (rstools.livefeed.recording), if on
        self._lock = threading.Lock()

    def set_ref(self, ref: Reference) -> None:
        """The reference files once read (messages may come first): trains not yet placed are placed now."""
        with self._lock:
            self.ref = ref
            for t in self.trains.values():
                if t.tiploc:
                    continue
                step = ref.steps.get((t.area, t.came_from, t.berth)) if t.came_from else None
                stanox = t.stanox or (step[0] if step else ref.berths.get((t.area, t.berth), ""))
                t.tiploc = ref.tiploc(stanox)
                if step and t.tiploc:
                    t.platform = step[1] or t.platform
                    t.line = ref.lines.get((t.area, t.came_from, t.berth), "")

    def take(self, topic: str, body: bytes) -> None:
        """One message's body from the feed."""
        try:
            items = json.loads(body.decode("utf-8", "replace"))
        except ValueError:
            return
        if isinstance(items, dict):
            items = [items]
        with self._lock:
            for item in items if isinstance(items, list) else []:
                if not isinstance(item, dict):
                    continue
                self.messages += 1
                if "header" in item and "body" in item:
                    self._trust(item["header"] or {}, item["body"] or {})
                else:
                    for kind, msg in item.items():
                        if not isinstance(msg, dict):
                            continue
                        raw = _ms_exact(msg.get("time"))
                        shift = self._day_shift(raw // 1000)      # (the same corrected time for every use)
                        if self.recording is not None and len(self.recording) < MOST_HELD:
                            line = line_of(kind[:2], msg, raw + shift * 1000)
                            if line:
                                self.recording.append(line)
                        if kind in ("CA_MSG", "CB_MSG", "CC_MSG"):
                            self._td(kind[:2], msg, raw // 1000 + shift)
                        elif kind in ("SF_MSG", "SG_MSG", "SH_MSG") and self.signalling is not None:
                            self.signalling.take(kind[:2], msg, raw // 1000 + shift)

    def _day_shift(self, when: int) -> int:
        """Seconds to add to a TD message's time (0, or a day either way) when it has the wrong day: Network Rail
        dates each message with the day it is received, so one sent near midnight can be a day out (the Open Rail
        Data wiki's TD page). Judged against this PC's clock, never against other messages, so a gap in the feed
        or one wrongly dated message cannot put every later time a day out."""
        now = self.clock()
        if when - now > DAY_OUT:
            return -86400
        if now - when > DAY_OUT and abs(when + 86400 - now) <= NEAR_NOW:
            return 86400
        return 0

    def _td_time(self, m: dict) -> int:
        """A TD message's time, put right when it has the wrong day (_day_shift)."""
        when = _ms_exact(m.get("time")) // 1000
        return when + self._day_shift(when)

    def _td(self, kind: str, m: dict, when: Optional[int] = None) -> None:
        area = str(m.get("area_id", "")).strip()
        if area in IGNORED_AREAS:
            return
        descr = str(m.get("descr", "")).strip().upper()
        a, b = str(m.get("from", "")).strip(), str(m.get("to", "")).strip()
        if when is None:
            when = self._td_time(m)
        if kind == "CB":
            if self.berths.get((area, a)) == descr:
                del self.berths[(area, a)]
            return
        if not descr or not b:
            return
        if kind == "CA":
            self.berths.pop((area, a), None)
            if self.signalling is not None:
                self.signalling.step(area, a, b, when)
        self.berths[(area, b)] = descr
        t = self.trains.get(descr) or LiveTrain(descr, when)
        if kind == "CA" and t.area == area and t.berth == a and t.stepped and when > t.stepped:
            t.step_secs, t.before = when - t.stepped, t.came_from      # (the step into a, and how long it stayed)
        else:
            t.step_secs, t.before = 0.0, ""
        t.stepped = when
        if t.ended and when > t.ended + ENDED_SHOWN:     # (it has moved on since it finished)
            t.ended = 0.0
        t.seen, t.area, t.berth, t.event = when, area, b, "berth"
        t.came_from = a if kind == "CA" else ""
        step = self.ref.steps.get((area, a, b)) if kind == "CA" else None
        stanox = step[0] if step else self.ref.berths.get((area, b), "")
        tip = self.ref.tiploc(stanox)
        if tip:
            if tip != t.tiploc:
                t.line = t.platform = ""                # (what it had at the place before)
            t.tiploc = tip
            if step:
                t.platform = step[1] or t.platform
                t.line = self.ref.lines.get((area, a, b), "") or t.line
                t.direction = self.ref.ways.get((area, a, b), "") or t.direction
        self.trains[descr] = t

    def _summer_fix(self, kind: str, head: dict, body: dict) -> dict:
        """The message's body with the hour taken off its SUMMER_FAST times when it was sent in summer time and
        Network Rail's times are still fast (each movement tells: its actual time against its queue time)."""
        queued = _ms(head.get("msg_queue_timestamp"))
        if queued is None or not summer_time(queued):
            return body
        if kind == "0003":
            actual = _ms(body.get("actual_timestamp"))
            if actual is not None:
                self.summer_fast = actual - queued > FAST_BY
        if not self.summer_fast:
            return body
        out = dict(body)
        for k in SUMMER_FAST:
            v = _ms(out.get(k))
            if v is not None and v > 0:
                out[k] = str((v - 3600) * 1000)
        return out

    def _train_of(self, train_id: str, when: Optional[float]) -> Optional[LiveTrain]:
        """The train with this TRUST ID (by its headcode); a train before it with the same headcode (another
        train ID) is forgotten, keeping only where it is in the train describer."""
        if len(train_id) < 6:
            return None
        train_id = self.original.get(train_id, train_id)
        headcode = self.renamed.get(train_id) or train_id[2:6].upper()
        t = self.trains.get(headcode)
        if t is None:
            t = LiveTrain(headcode, when or time.time())
        elif t.train_id and t.train_id != train_id:
            t = LiveTrain(headcode, t.seen, area=t.area, berth=t.berth, came_from=t.came_from, stepped=t.stepped,
                          step_secs=t.step_secs, before=t.before, tiploc=t.tiploc, platform=t.platform, line=t.line)
        t.train_id = train_id
        self.trains[headcode] = t
        return t

    def _trust(self, head: dict, body: dict) -> None:
        kind = str(head.get("msg_type", ""))
        body = self._summer_fix(kind, head, body)
        train_id = str(body.get("train_id", "")).strip()
        train_id = self.original.get(train_id, train_id)       # (a changed identity: reported as its first)
        if kind in ("0005", "0006", "0008"):
            self._trust_change(kind, train_id, body)
            return
        if kind == "0007":
            self._new_identity(train_id, str(body.get("revised_train_id", "")).strip(),
                               _ms(body.get("event_timestamp")))
            return
        if kind in ("0001", "0002"):                             # an activation (its timetable) or a cancellation
            when = _ms(body.get("creation_timestamp") or body.get("canx_timestamp"))
            t = self._train_of(train_id, when)
            if t is None:
                return
            if kind == "0001":
                t.uid = str(body.get("train_uid", "")).strip() or t.uid
                self.uids[train_id] = t.uid
                return
            how = str(body.get("canx_type", "")).strip().upper()
            tip = self.ref.tiploc(str(body.get("loc_stanox", "")).strip())
            if how == "EN ROUTE" and tip:                       # (it runs as far as there)
                t.cut_at = tip
            elif how == "OUT OF PLAN":                          # (off its route, where it is: it ends there)
                t.ended = float(when or time.time())
            else:                                               # (on call, at its origin, or not said)
                t.cancelled = True
            return
        if kind != "0003":
            return
        headcode = train_id[2:6].upper() if len(train_id) >= 6 else ""
        stanox = str(body.get("loc_stanox", "")).strip()
        actual = _ms(body.get("actual_timestamp"))
        if not headcode or actual is None:
            return
        try:
            late: Optional[int] = int(str(body.get("timetable_variation", "")).strip())
        except ValueError:
            late = None
        status = str(body.get("variation_status", "")).upper()
        if late is not None and status == "EARLY":
            late = -late
        tip = self.ref.tiploc(stanox)
        event = {"ARRIVAL": "arrival", "DEPARTURE": "departure"}.get(str(body.get("event_type", "")).upper(), "pass")
        plat = str(body.get("platform", "")).strip()
        t = self._train_of(train_id, actual)
        assert t is not None
        t.seen, t.late, t.event, t.stanox = actual, late, event, stanox
        t.uid = t.uid or self.uids.get(train_id, "")
        if tip:
            if tip != t.tiploc:
                t.line = t.platform = ""
            t.tiploc, t.platform = tip, plat or t.platform
            t.line = str(body.get("line_ind", "")).strip().upper() or t.line
        t.off_route = str(body.get("offroute_ind", "")).lower() == "true"
        way = str(body.get("direction_ind", "")).strip().lower()
        if way in ("up", "down"):
            t.direction = way
        t.cancelled = False
        if str(body.get("train_terminated", "")).lower() == "true":
            t.ended, t.next_tiploc, t.next_secs = float(actual), "", 0.0
        else:
            nxt = self.ref.tiploc(str(body.get("next_report_stanox", "")).strip())
            run = _num(body.get("next_report_run_time"))
            if event != "arrival" and nxt and run is not None and run > 0:
                t.next_tiploc, t.next_secs = nxt, run * 60.0
            else:
                t.next_tiploc, t.next_secs = "", 0.0
        planned = _ms(body.get("planned_timestamp"))
        move = Movement(train_id, headcode, tip, stanox, event, actual, planned, late, plat)
        if str(body.get("correction_ind", "")).lower() == "true":      # (puts right an earlier report)
            same = (stanox, event, planned)
            self.movements = [m for m in self.movements
                              if not (m.train_id == train_id and (m.stanox, m.event, m.planned) == same)]
            self.actuals[train_id] = [m for m in self.actuals.get(train_id, [])
                                      if (m.stanox, m.event, m.planned) != same]
        self.movements.append(move)
        self.actuals.setdefault(train_id, []).append(move)

    def _new_identity(self, train_id: str, revised: str, when: Optional[int]) -> None:
        """A change of identity: the train (still reported by its first train ID too) now runs as the revised ID's
        headcode, which the train describer then shows; what the describer already has of that headcode is
        kept."""
        if len(train_id) < 6 or len(revised) < 6:
            return
        first = self.original.get(train_id, train_id)
        t = self._train_of(first, when)
        assert t is not None
        new = revised[2:6].upper()
        if new == t.headcode:
            return
        self.trains.pop(t.headcode, None)
        seen = self.trains.get(new)
        if seen is not None and not seen.train_id and seen.stepped > t.stepped:
            t.area, t.berth, t.came_from, t.stepped = seen.area, seen.berth, seen.came_from, seen.stepped
            t.step_secs, t.before, t.seen = seen.step_secs, seen.before, max(t.seen, seen.seen)
        t.headcode = new
        self.trains[new] = t
        self.original[revised] = first
        self.renamed[first] = new
        self.uids.setdefault(revised, t.uid)

    def _trust_change(self, kind: str, train_id: str, body: dict) -> None:
        """A reinstatement (0005: it runs again, from loc_stanox), a change of origin (0006: it starts at
        loc_stanox) or a change of location (0008: it calls at loc_stanox instead of original_loc_stanox)."""
        when = _ms(body.get("reinstatement_timestamp") or body.get("coo_timestamp") or body.get("event_timestamp"))
        t = self._train_of(train_id, when)
        if t is None:
            return
        t.uid = t.uid or self.uids.get(train_id, "")
        tip = self.ref.tiploc(str(body.get("loc_stanox", "")).strip())
        if kind == "0005":
            t.cancelled, t.cut_at, t.ended = False, "", 0.0
        if kind in ("0005", "0006") and tip:
            t.origin = tip
            if not t.stanox and not t.area:             # (not reported anywhere yet: it waits at its new origin)
                t.tiploc = tip
        elif kind == "0008" and tip:
            was = self.ref.tiploc(str(body.get("original_loc_stanox", "")).strip())
            if was and was != tip:
                t.swaps = tuple((a, b) for a, b in t.swaps if a != was) + ((was, tip),)

    def now(self, at: Optional[float] = None) -> List[LiveTrain]:
        """The trains heard of in the last STALE seconds (copies, safe to read in another thread)."""
        cut = (at if at is not None else time.time()) - STALE
        with self._lock:
            if len(self.actuals) > 2 * len(self.trains) + 100:      # (reports of trains long gone, let go)
                live = {t.train_id for t in self.trains.values() if t.seen >= cut - 3 * STALE}
                self.actuals = {k: v for k, v in self.actuals.items() if k in live}
            now = cut + STALE
            return [LiveTrain(**vars(t)) for t in self.trains.values()
                    if t.seen >= cut and not (t.ended and now - t.ended > ENDED_SHOWN)]

    def reports_of(self, train_id: str) -> List[Movement]:
        """The train's TRUST reports heard today (copies)."""
        with self._lock:
            return list(self.actuals.get(train_id, ()))

    def take_recording(self) -> List[str]:
        """The TD messages heard since last time, as recording lines."""
        with self._lock:
            if self.recording is None:
                return []
            out, self.recording = self.recording, []
        return out

    def take_movements(self) -> List[Movement]:
        with self._lock:
            out, self.movements = self.movements, []
        return out


def lateness_band(late: Optional[int]) -> int:
    """0 on time (or not known), 1 up to 5 minutes late, 2 more than 5, 3 early."""
    if late is None or late == 0:
        return 0
    if late < 0:
        return 3
    return 1 if late <= 5 else 2


# ------------------------------------------------------------------------------------------- kept times
def store_dir() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "livefeed")


def keep(movements: Iterable[Movement], folder: Optional[str] = None, days: int = 90,
         today: Optional[float] = None) -> int:
    """Add TRUST reports to the day's file (one JSON line each) in the settings folder, and remove files older than
    `days`; the number added. Never more than LIVE_KEPT_MAX_BYTES a day is kept."""
    folder = folder or store_dir()
    os.makedirs(folder, exist_ok=True)
    now = today if today is not None else time.time()
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    target = os.path.join(folder, f"trust-{day}.jsonl")
    most = limits.get("LIVE_KEPT_MAX_BYTES")
    added = 0
    rows = [json.dumps(vars(m), separators=(",", ":")) for m in movements]
    if rows and (not os.path.isfile(target) or os.path.getsize(target) < most):
        with open(target, "a", encoding="utf-8") as fh:
            for line in rows:
                fh.write(line + "\n")
                added += 1
    cut = time.strftime("%Y-%m-%d", time.gmtime(now - days * 86400))
    for name in os.listdir(folder):
        if name.startswith("trust-") and name.endswith(".jsonl") and name[6:16] < cut:
            try:
                os.remove(os.path.join(folder, name))
            except OSError:
                pass
    return added


def kept(folder: Optional[str] = None, *, wanted: Optional[Callable[[Movement], bool]] = None,
         since: Optional[float] = None, stop: Callable[[], bool] = lambda: False) -> List[Movement]:
    """The TRUST reports kept (oldest day first), read a file and a line at a time so only the reports wanted are
    held: `wanted(m)` False leaves a report out, as does an actual time before `since` (seconds since 1970; whole
    days before it are not opened). A correction replaces the report it puts right, and decides whether it is
    wanted. `stop()` True ends the reading early (what was read so far is returned)."""
    folder = folder or store_dir()
    if not os.path.isdir(folder):
        return []
    first_day = time.strftime("%Y-%m-%d", time.gmtime(since - 86400)) if since is not None else ""
    out: Dict[Tuple[str, str, str, Optional[int]], Movement] = {}    # (in the order each was last reported)
    for name in sorted(os.listdir(folder)):
        if not (name.startswith("trust-") and name.endswith(".jsonl")) or name[6:16] < first_day:
            continue
        if stop():
            break
        with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as fh:
            for line in fh:
                try:
                    m = Movement(**json.loads(line))
                    key = (m.train_id, m.stanox, m.event, m.planned)
                    out.pop(key, None)              # (a correction is kept after the first)
                    if (since is None or m.actual >= since) and (wanted is None or wanted(m)):
                        out[key] = m
                except (ValueError, TypeError):
                    continue
    return list(out.values())
