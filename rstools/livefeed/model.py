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

import functools
import gzip
import json
import math
import os
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable, Dict, Iterable, Iterator, List, Optional, Tuple

from rstools import limits
from rstools.livefeed.download import store_dir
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
    key: str = ""                   # the train's own key while it is heard of ('1A23-7'): headcodes repeat across
    #                                 Great Britain, so a headcode alone is not a train
    region: str = ""                # the region it is in: Network Rail's STANOX area ('87'), '' not known
    since: float = 0.0              # when first heard of (0: not known)
    placed: float = 0.0             # when it was at tiploc / stanox (0: not known)
    reported: float = 0.0           # the time of the newest TRUST report its lateness is from (0: none)

    def at_place(self) -> float:
        """When it did what `event` says at the place it was last at: TRUST's time, which the train describer may
        have heard from it since."""
        return self.placed if self.placed and self.event != "berth" else self.seen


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
    toc: str = ""                   # TRUST's operator code (GTR's is 88: rstools/livefeed/runrecord.py)


@dataclass
class Cancel:
    """A TRUST cancellation (0002), kept for the running record (rstools/livefeed/runrecord.py)."""
    train_id: str
    headcode: str
    toc: str
    tiploc: str
    when: int                       # seconds since 1970 (UTC)
    how: str                        # TRUST's canx_type: ON CALL, AT ORIGIN, EN ROUTE, OUT OF PLAN
    reason: str                     # TRUST's canx_reason_code


SUMMER_FAST = ("gbtt_timestamp", "planned_timestamp", "actual_timestamp", "canx_timestamp", "dep_timestamp",
               "orig_dep_timestamp", "original_loc_timestamp")
AHEAD = 5 * 60                      # seconds: a TRUST report timed further ahead of this PC's clock is taken as now
ENDED_SHOWN = 2 * 60                # seconds a finished train is still shown where it finished
DAY_OUT = 23 * 3600                 # seconds: a TD message this far from this PC's clock may have the wrong day ...
NEAR_NOW = 2 * 3600                 # ... when a day on brings it this near (a message dated a day early)
IGNORED_AREAS = {"Z1"}              # train describers that are tests (the Open Rail Data wiki)
FAST_BY = 30 * 60                   # seconds: a movement's actual time this far past its message's queue time is fast
MOST_HELD = 2_000_000                # TD messages held for the recording between saves (a minute is ~5,000)
XY = Tuple[float, float]             # a place: metres east and north (British National Grid)
ID_KEPT = 100_000                   # TRUST train IDs held (activations, changed IDs) before those of days gone go
HANDOVER_KM = 25.0                  # a train with the same headcode last this near, in the next region ...
HANDOVER_AREA_KM = 50.0             # ... (or this near, where only the describer area it is in is known; or as far
HANDOVER_SIDE_KM = 100.0            #      as this, the middles of two large areas side by side, when heard of this
HANDOVER_SIDE_SECS = 5 * 60         #      recently: a train shown in both at once) ...
HANDOVER_SECS = 15 * 60             # ... and heard of this recently, is the same train crossing into it
JOURNEY_SECS = 60 * 60              # or heard of this recently (out of the describers' reach since), where one booked
JOURNEY_SLACK = 30 * 60             # journey of the headcode passes both places within this of the times heard
FORGET_AFTER = 6 * 3600             # seconds: a train not heard of for this long is forgotten
RECALL_SECS = 3600                  # a train in the describers takes a kept report of its headcode this recent


def _ms_exact(v) -> int:
    """A message's time in milliseconds (now when it has none)."""
    try:
        return int(str(v))
    except (TypeError, ValueError):
        return int(time.time() * 1000)


def summer_time(t: float) -> bool:
    """Whether the moment t (seconds since 1970) is in British Summer Time: from 01:00 GMT on the last Sunday of
    March to 01:00 GMT on the last Sunday of October."""
    start, end = _summer(time.gmtime(t).tm_year)
    return start <= t < end


@functools.lru_cache(maxsize=64)
def _summer(year: int) -> Tuple[int, int]:
    """(start, end) of British Summer Time in a year, in seconds since 1970. Kept by year: a check asks for every
    report of every train, and working the two Sundays out each time was a quarter of the crowding check (5.0.67)."""
    import calendar

    def last_sunday(month: int) -> int:
        day = max(d for d in range(25, 32) if d <= calendar.monthrange(year, month)[1]
                  and calendar.weekday(year, month, d) == 6)
        return calendar.timegm((year, month, day, 1, 0, 0))
    return last_sunday(3), last_sunday(10)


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
        self.regions: Dict[str, str] = {}                                # area -> its region (STANOX area)
        self.spread: Dict[str, Tuple[str, ...]] = {}                    # area -> the STANOXes its berths are at
        self._area_xy: Dict[str, Optional[XY]] = {}
        self.tiplocs: Dict[str, str] = {}                                # STANOX -> TIPLOC
        self.use_places = True                                           # ... else the shipped timing points'
        self._places: Optional[Dict[str, str]] = None
        self.files: Tuple[Optional[str], ...] = ()                       # the SMART and CORPUS files read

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

    def region_of(self, area: str) -> str:
        """A train describer area's region: the STANOX area most of its berths are in (SMART), '' not known."""
        return self.regions.get(area, "")

    def area_xy(self, area: str) -> Optional[XY]:
        """Where a train describer area is, roughly (the middle of its places in SMART), None not known."""
        if area not in self._area_xy:
            got = [xy for xy in (xy_of(self.tiploc(s)) for s in self.spread.get(area, ())) if xy is not None]
            n = len(got)
            self._area_xy[area] = (sum(x for x, _y in got) / n, sum(y for _x, y in got) / n) if n else None
        return self._area_xy[area]

    @classmethod
    def read(cls, smart: Optional[str], corpus: Optional[str]) -> "Reference":
        ref = cls()
        for row in reference_rows(smart, "BERTHDATA"):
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
        counts: Dict[str, Dict[str, int]] = {}
        for (area, _a, _b), (stanox, _p) in ref.steps.items():
            if len(stanox) >= 2:
                c = counts.setdefault(area, {})
                c[stanox] = c.get(stanox, 0) + 1
        for area, c in counts.items():
            by_region: Dict[str, int] = {}
            for stanox, n in c.items():
                by_region[stanox[:2]] = by_region.get(stanox[:2], 0) + n
            ref.regions[area] = max(sorted(by_region), key=lambda k: by_region[k])
            ref.spread[area] = tuple(sorted(c))
        for row in reference_rows(corpus, "TIPLOCDATA"):
            stanox, tip = str(row.get("STANOX", "")).strip(), str(row.get("TIPLOC", "")).strip()
            if stanox and tip:
                ref.tiplocs.setdefault(stanox, tip)
        return ref


def reference_rows(path: Optional[str], key: str) -> List[dict]:
    """The rows of a reference file (JSON, or JSON gzipped), size-checked; [] when there is none."""
    if not path or not os.path.isfile(path):
        return []
    limits.check_size(path, "LIVE_REFERENCE_MAX_BYTES", "reference file")
    with open(path, "rb") as fh:
        packed = fh.read(2) == bytes((0x1F, 0x8B))     # (gzipped or not, whatever its name says)
    most = limits.get("LIVE_REFERENCE_UNPACKED_MAX_BYTES")
    from rstools.fsutil import loads_json, read_most
    with (gzip.open(path, "rb") if packed else open(path, "rb")) as fh:
        text = read_most(fh, most)                  # (a planted file that unpacks to far more is refused before
    if len(text) > most:                            # it fills the memory)
        raise limits.TooLargeError(f"The reference file {os.path.basename(path)} unpacks to more than "
                                   f"{limits.size_text(most)}, so it was not read.")
    data = loads_json(text.decode("utf-8", "replace"))
    rows = data.get(key, []) if isinstance(data, dict) else []
    return [r for r in rows if isinstance(r, dict)]


class Journeys:
    """Network Rail's booked journeys of the day by headcode (rstools.livefeed.schedule.Plan, or anything with a
    headcode and calls with a tiploc and an `at` in seconds from midnight), to tell whether a train heard of at one
    place and a train with its headcode heard of later at another are one train on its way."""

    def __init__(self, plans: Iterable[Any] = ()) -> None:
        self._by_head: Dict[str, List[Any]] = {}
        for p in plans:
            self._by_head.setdefault(p.headcode, []).append(p)

    def same(self, headcode: str, tip_a: str, when_a: float, tip_b: str, when_b: float) -> bool:
        """One booked journey of `headcode` passes `tip_a` about `when_a` and `tip_b` about `when_b` (times on this
        PC's clock; a journey's times may run past midnight)."""
        if not tip_a or not tip_b or tip_a == tip_b:
            return False
        day_a, day_b = _of_day(when_a), _of_day(when_b)
        for plan in self._by_head.get(headcode, ()):
            at = {c.tiploc: c.at for c in plan.calls}
            if tip_a in at and tip_b in at and _near_in_day(at[tip_a], day_a) and _near_in_day(at[tip_b], day_b):
                return True
        return False


def _of_day(when: float) -> int:
    lt = time.localtime(when)
    return lt.tm_hour * 3600 + lt.tm_min * 60 + lt.tm_sec


def _near_in_day(booked: int, heard: int) -> bool:
    d = abs(booked - heard) % 86400
    return min(d, 86400 - d) <= JOURNEY_SLACK


class LiveState:
    """Every train heard of, kept up to date as messages arrive (from the feed's thread; read from the window's)."""

    def __init__(self, ref: Optional[Reference] = None) -> None:
        self.ref = ref or Reference()
        self.trains: Dict[str, LiveTrain] = {}             # the train's key -> the train
        self._by_head: Dict[str, List[str]] = {}           # headcode -> the keys of the trains showing it
        self._by_id: Dict[str, str] = {}                   # first TRUST train ID -> the train's key
        self._made = 0                                     # keys given (each train its own)
        self.berths: Dict[Tuple[str, str], str] = {}       # (area, berth) -> headcode in it
        self.movements: List[Movement] = []                # TRUST reports not yet kept to disk
        self.cancels: List[Cancel] = []                    # TRUST cancellations not yet kept to disk
        self.uids: Dict[str, str] = {}                     # TRUST train ID -> timetable UID (activations)
        self.actuals: Dict[str, List[Movement]] = {}       # TRUST train ID -> its reports today (its panel)
        self.messages = 0
        self.original: Dict[str, str] = {}                 # a changed TRUST train ID -> its first (activation) ID
        self.renamed: Dict[str, str] = {}                  # first TRUST train ID -> its headcode now (0007)
        self.clock = time.time                             # this PC's clock (a test sets its own)
        self.summer_fast = True                            # TRUST's times still an hour fast in summer (judged)
        self.signalling: Any = None                        # rstools.livefeed.sclass.Signalling, given by Live
        self.journeys = Journeys()                         # the day's booked journeys, given by Live once read
        self.recording: Optional[List[str]] = None         # TD messages to keep (rstools.livefeed.recording), if on
        self._kept_last: Dict[str, Movement] = {}          # TRUST train ID -> its last report kept before (recall)
        self._kept_heads: Dict[str, List[str]] = {}        # headcode -> those train IDs
        self._pruned_at = 0.0
        self._lock = threading.Lock()

    def recall(self, movements: Iterable[Movement]) -> None:
        """TRUST reports kept on this PC from before Live was switched on (today's, rstools.livefeed.model.kept):
        each train's times for its panel, and its lateness for a train then heard of in the describers with its
        headcode in the same region (a train TRUST reports again is linked by its own ID, as ever)."""
        by_id: Dict[str, List[Movement]] = {}
        for m in sorted(movements, key=lambda m: m.actual):
            if len(m.train_id) >= 6:
                by_id.setdefault(m.train_id, []).append(m)
        with self._lock:
            for train_id, got in by_id.items():
                train_id = self.original.get(train_id, train_id)
                have = self.actuals.get(train_id, [])
                heard = {(m.stanox, m.event, m.planned) for m in have}
                self.actuals[train_id] = [m for m in got if (m.stanox, m.event, m.planned) not in heard] + have
                self._kept_last[train_id] = got[-1]
                self._kept_heads.setdefault(got[-1].headcode or train_id[2:6].upper(), []).append(train_id)
            for t in list(self.trains.values()):
                if not t.train_id:
                    self._link_kept(t, t.region, t.seen)

    def _link_kept(self, t: LiveTrain, region: str, when: float) -> None:
        """A train heard of only in the describers: the kept report of its headcode in its region, within the
        hour, gives its train ID (its times) and how late it was."""
        best: Optional[Movement] = None
        for train_id in self._kept_heads.get(t.headcode, ()):
            m = self._kept_last.get(train_id)
            if m is None or train_id in self._by_id or not -600 <= when - m.actual <= RECALL_SECS:
                continue
            if region and m.stanox[:2] != region:
                continue
            if best is None or m.actual > best.actual:
                best = m
        if best is None:
            return
        t.train_id = best.train_id
        self._by_id[best.train_id] = t.key
        if t.late is None:
            t.late = best.late
        t.uid = t.uid or self.uids.get(best.train_id, "")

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
        except (ValueError, RecursionError):
            return
        if isinstance(items, dict):
            items = [items]
        with self._lock:
            for item in items if isinstance(items, list) else []:
                if not isinstance(item, dict):
                    continue
                self.messages += 1
                if "header" in item and "body" in item:
                    head, body_ = item["header"] or {}, item["body"] or {}
                    if not (isinstance(head, dict) and isinstance(body_, dict)):
                        continue                        # (not a TRUST report: skipped, the rest of the batch read)
                    try:
                        self._trust(head, body_)
                    except (TypeError, ValueError, AttributeError, KeyError, OverflowError):
                        continue                        # (one malformed report never drops the others)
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
        step = self.ref.steps.get((area, a, b)) if kind == "CA" else None
        stanox = step[0] if step else self.ref.berths.get((area, b), "")
        tip = self.ref.tiploc(stanox)
        region = self.ref.region_of(area)
        t = self._find(descr, region, tip, area, when) or self._new(descr, when)
        t.region = region or t.region
        if kind == "CA" and t.area == area and t.berth == a and t.stepped and when > t.stepped:
            t.step_secs, t.before = when - t.stepped, t.came_from      # (the step into a, and how long it stayed)
        else:
            t.step_secs, t.before = 0.0, ""
        t.stepped = when
        if t.ended and when > t.ended + ENDED_SHOWN:     # (it has moved on since it finished)
            t.ended = 0.0
        t.seen, t.area, t.berth, t.event = when, area, b, "berth"
        t.came_from = a if kind == "CA" else ""
        if tip:
            first = not t.tiploc
            if tip != t.tiploc:
                t.line = t.platform = ""                # (what it had at the place before)
            t.tiploc, t.placed = tip, when
            if step:
                t.platform = step[1] or t.platform
                t.line = self.ref.lines.get((area, a, b), "") or t.line
                t.direction = self.ref.ways.get((area, a, b), "") or t.direction
            if first and not t.train_id:
                self._join(t, when)
        if not t.train_id and self._kept_last:
            self._link_kept(t, region, when)

    def _join(self, t: LiveTrain, when: float) -> None:
        """A train first placed at a timing point (heard of before only in berths no place is known for): the
        earlier train with its headcode it is, taking its place, where that one was last heard of before this one
        and within the hour, and one booked journey of the headcode passes where it was and here."""
        earlier = [c for c in (self.trains.get(k) for k in self._by_head.get(t.headcode, ())) if c is not None
                   and c is not t and t.since and c.seen <= t.since and t.since - c.seen <= JOURNEY_SECS
                   and self.journeys.same(t.headcode, c.tiploc, c.seen, t.tiploc, when)]
        if not earlier:
            return
        c = max(earlier, key=lambda e: e.seen)
        for name in ("seen", "area", "berth", "event", "came_from", "stepped", "step_secs", "before", "tiploc",
                     "platform", "line", "direction", "ended", "placed"):
            setattr(c, name, getattr(t, name))
        c.region = t.region or c.region
        self._drop(t)

    # ------------------------------------------------------------------ which train a message is about
    def _new(self, headcode: str, when: float) -> LiveTrain:
        self._made += 1
        t = LiveTrain(headcode, when, key=f"{headcode}-{self._made}", since=when)
        self.trains[t.key] = t
        self._by_head.setdefault(headcode, []).append(t.key)
        return t

    def _replace(self, old: LiveTrain, new: LiveTrain) -> LiveTrain:
        """`new` in old's place (same key: another working of the headcode where the old one was)."""
        new.key, new.region = old.key, old.region
        self.trains[old.key] = new
        return new

    def _rehead(self, t: LiveTrain, headcode: str) -> None:
        keys = self._by_head.get(t.headcode, [])
        if t.key in keys:
            keys.remove(t.key)
            if not keys:
                del self._by_head[t.headcode]
        t.headcode = headcode
        self._by_head.setdefault(headcode, []).append(t.key)

    def _drop(self, t: LiveTrain) -> None:
        self.trains.pop(t.key, None)
        keys = self._by_head.get(t.headcode, [])
        if t.key in keys:
            keys.remove(t.key)
            if not keys:
                del self._by_head[t.headcode]

    def _where(self, tip: str, area: str) -> Tuple[Optional[XY], bool]:
        """Where a train is (its timing point's place, exact; else roughly, its describer area's)."""
        xy = xy_of(tip)
        return (xy, True) if xy is not None else (self.ref.area_xy(area) if area else None, False)

    def _find(self, headcode: str, region: str, tip: str, area: str, when: float) -> Optional[LiveTrain]:
        """The train showing this headcode that a message from `region` (at timing point `tip`, in describer area
        `area`, each if known) is about: the one in that region; else one crossing into it from the next (last
        heard of near there, lately; or within the hour, where one booked journey of the headcode passes where it
        was and `tip`, out of the describers' reach in between); with the region not known, the one heard of last.
        None: a train not heard of before."""
        found = [self.trains[k] for k in self._by_head.get(headcode, ()) if k in self.trains]
        if not found:
            return None
        if not region:
            return max(found, key=lambda c: c.seen)
        same = [c for c in found if c.region == region or not c.region]
        if same:
            return max(same, key=lambda c: (c.region == region, c.seen))
        here, exact = self._where(tip, area)
        near = []
        for c in found:
            if when - c.seen > HANDOVER_SECS:
                continue
            if tip and c.tiploc == tip:
                near.append((0.0, c))
                continue
            there, both = self._where(c.tiploc, c.area)
            if here is None or there is None:
                continue
            d = ((here[0] - there[0]) ** 2 + (here[1] - there[1]) ** 2) ** 0.5 / 1000
            if exact and both:
                ok = d <= HANDOVER_KM
            else:
                ok = d <= HANDOVER_AREA_KM or (d <= HANDOVER_SIDE_KM and when - c.seen <= HANDOVER_SIDE_SECS)
            if ok:
                near.append((d, c))
        if near:
            return min(near, key=lambda dc: dc[0])[1]
        booked = [c for c in found if when - c.seen <= JOURNEY_SECS
                  and self.journeys.same(headcode, c.tiploc, c.seen, tip, when)]
        return max(booked, key=lambda c: c.seen) if booked else None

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

    def _train_of(self, train_id: str, when: Optional[float], stanox: str = "") -> Optional[LiveTrain]:
        """The train with this TRUST ID: the one it is already linked to, else the train showing its headcode
        where it is reported (`stanox`: its region and place; else the region it started in, the ID's first two
        digits), else a new one. Another working of the headcode found there (another train ID) is forgotten,
        keeping only where it is in the train describer."""
        if len(train_id) < 6:
            return None
        train_id = self.original.get(train_id, train_id)
        key = self._by_id.get(train_id)
        if key is not None and key in self.trains:
            return self.trains[key]
        headcode = self.renamed.get(train_id) or train_id[2:6].upper()
        when = float(when or time.time())
        region = stanox[:2] if len(stanox) >= 2 else train_id[:2] if train_id[:2].isdecimal() else ""
        t = self._find(headcode, region, self.ref.tiploc(stanox), "", when)
        if t is None:
            t = self._new(headcode, when)
        elif t.train_id and t.train_id != train_id:
            self._by_id.pop(t.train_id, None)
            t = self._replace(t, LiveTrain(headcode, t.seen, area=t.area, berth=t.berth, came_from=t.came_from,
                                           stepped=t.stepped, step_secs=t.step_secs, before=t.before,
                                           tiploc=t.tiploc, platform=t.platform, line=t.line,
                                           placed=t.placed))
        t.region = t.region or region
        t.train_id = train_id
        self._by_id[train_id] = t.key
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
            where = str(body.get("loc_stanox") or body.get("sched_origin_stanox") or "").strip()
            t = self._train_of(train_id, when, where)
            if t is None:
                return
            if kind == "0001":
                t.uid = str(body.get("train_uid", "")).strip() or t.uid
                self.uids[train_id] = t.uid
                return
            how = str(body.get("canx_type", "")).strip().upper()
            tip = self.ref.tiploc(str(body.get("loc_stanox", "")).strip())
            if len(self.cancels) < MOST_HELD:
                self.cancels.append(Cancel(train_id, t.headcode, str(body.get("toc_id", "")).strip(), tip,
                                           int(when or time.time()), how,
                                           str(body.get("canx_reason_code", "")).strip()[:4]))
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
        t = self._train_of(train_id, actual, stanox)
        assert t is not None
        # A report can be heard long after its time (TRUST waits for a clerk, or a location's reports come together).
        # One older than what is known never moves the train back, nor hides it: it counts for its times, and for
        # the train's lateness when it is the newest report. A time well ahead of this PC's clock counts as now.
        clock = self.clock()
        at = float(clock if actual - clock > AHEAD else actual)
        t.seen = max(t.seen, at)
        t.uid = t.uid or self.uids.get(train_id, "")
        corrected = str(body.get("correction_ind", "")).lower() == "true"
        if at >= t.reported or corrected and stanox == t.stanox and t.event in ("berth", event):
            t.reported, t.late = at, late
        ends = str(body.get("train_terminated", "")).lower() == "true"
        same_place = tip == t.tiploc if tip else stanox == t.stanox
        # (at the place it is at: a report of what the train describer showed first, or one put right)
        if at >= t.placed or same_place and (t.event == "berth" or corrected and t.event == event):
            t.placed, t.event, t.stanox = at, event, stanox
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
            t.next_tiploc, t.next_secs = "", 0.0
            nxt = self.ref.tiploc(str(body.get("next_report_stanox", "")).strip())
            run = _num(body.get("next_report_run_time"))
            if not ends and event != "arrival" and nxt and run is not None and run > 0:
                t.next_tiploc, t.next_secs = nxt, run * 60.0
        if ends and (same_place or t.seen <= at + ENDED_SHOWN):      # (else it has moved on since it finished)
            t.ended, t.next_tiploc, t.next_secs = at, "", 0.0
        planned = _ms(body.get("planned_timestamp"))
        move = Movement(train_id, headcode, tip, stanox, event, actual, planned, late, plat,
                        str(body.get("toc_id", "")).strip()[:4])
        if corrected:                                   # (puts right an earlier report)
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
        seen = self._find(new, t.region, t.tiploc, t.area, float(when or t.seen))
        if seen is not None and seen is not t and not seen.train_id:
            if seen.stepped > t.stepped:                 # (the describer already shows it as the new headcode)
                t.area, t.berth, t.came_from, t.stepped = seen.area, seen.berth, seen.came_from, seen.stepped
                t.step_secs, t.before, t.seen = seen.step_secs, seen.before, max(t.seen, seen.seen)
            self._drop(seen)
        self._rehead(t, new)
        self.original[revised] = first
        self.renamed[first] = new
        self.uids.setdefault(revised, t.uid)

    def _trust_change(self, kind: str, train_id: str, body: dict) -> None:
        """A reinstatement (0005: it runs again, from loc_stanox), a change of origin (0006: it starts at
        loc_stanox) or a change of location (0008: it calls at loc_stanox instead of original_loc_stanox)."""
        when = _ms(body.get("reinstatement_timestamp") or body.get("coo_timestamp") or body.get("event_timestamp"))
        t = self._train_of(train_id, when, str(body.get("loc_stanox", "")).strip())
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
        at = at if at is not None else time.time()
        cut = at - STALE
        with self._lock:
            self._prune(at)
            now = cut + STALE
            return [LiveTrain(**vars(t)) for t in self.trains.values()
                    if t.seen >= cut and not (t.ended and now - t.ended > ENDED_SHOWN)]

    def _prune(self, at: float) -> None:
        """Let go of what is long gone as at `at` (the lock held): reports of trains long gone, activations of
        days gone, trains not heard of for FORGET_AFTER. Called by now() and, every minute, by take_movements(),
        so the state does not grow all day while nothing reads it."""
        cut = at - STALE
        if self.actuals and abs(cut - self._pruned_at) > 60:                   # (reports of trains long gone,
            self._pruned_at = cut                                              # let go: a day's are 500 MB)
            live = {t.train_id for t in self.trains.values() if t.seen >= cut - 3 * STALE}
            recent = cut + STALE - RECALL_SECS                                 # (kept ones still linkable)
            self.actuals = {k: v for k, v in self.actuals.items()
                            if k in live or (k in self._kept_last and v and v[-1].actual >= recent)}
            self._kept_last = {k: m for k, m in self._kept_last.items() if m.actual >= recent}
            self._kept_heads = {}
            for k, m in self._kept_last.items():
                self._kept_heads.setdefault(m.headcode or k[2:6].upper(), []).append(k)
        if len(self.uids) + len(self.original) > ID_KEPT:               # (activations of days gone, let go)
            days = {time.strftime("%d", time.localtime(cut + STALE - d * 86400)) for d in (0, 1)}
            for held in (self.uids, self.original, self.renamed):
                for k in [k for k in held if k[8:10] not in days]:
                    del held[k]
        gone =[t for t in self.trains.values() if t.seen < cut + STALE - FORGET_AFTER]
        for t in gone:                                          # (trains long gone, forgotten)
            self._drop(t)
            self._by_id.pop(t.train_id, None)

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

    def take_cancels(self) -> List[Cancel]:
        """The TRUST cancellations heard since last time."""
        with self._lock:
            out, self.cancels = self.cancels, []
        return out

    def give_back(self, movements: List[Movement], cancels: List[Cancel], recording: List[str]) -> None:
        """What could not be kept to disk (a full disk, a file held by a backup), to be tried again with the next
        minute's: ahead of what has been heard since, and never more than MOST_HELD of each."""
        with self._lock:
            self.movements = (movements + self.movements)[-MOST_HELD:]
            self.cancels = (cancels + self.cancels)[-MOST_HELD:]
            if self.recording is not None:
                self.recording = (recording + self.recording)[-MOST_HELD:]

    def take_movements(self) -> List[Movement]:
        """The TRUST reports heard since last time. Asked for every minute whatever the window shows, so what is
        long gone is let go here too, as at the latest time heard (never ahead of this PC's clock)."""
        with self._lock:
            out, self.movements = self.movements, []
            latest = max((t.seen for t in self.trains.values()), default=0.0)
            if latest:
                self._prune(min(self.clock(), latest))
        return out


def live_key(t: LiveTrain) -> str:
    """What tells a real train from every other while it is heard of (its headcode alone may be shown by another
    train elsewhere in Great Britain)."""
    return t.key or t.headcode


_PLACES: Dict[str, XY] = {}


def xy_of(tiploc: str) -> Optional[XY]:
    """A timing point's place (metres east and north): BPLAN's timing points, else NaPTAN's stations."""
    if not tiploc:
        return None
    if not _PLACES:
        from rstools.network import places, stations
        _PLACES.update({tip: (st[1], st[2]) for tip, st in stations.load().items()})
        _PLACES.update({tip: (p.east, p.north) for tip, p in places.load().items()})
    return _PLACES.get(tiploc)


def lateness_band(late: Optional[int]) -> int:
    """0 on time (or not known), 1 up to 5 minutes late, 2 more than 5, 3 early."""
    if late is None or late == 0:
        return 0
    if late < 0:
        return 3
    return 1 if late <= 5 else 2


# ------------------------------------------------------------------------------------------- kept times
# A day's TRUST reports are kept gzipped (trust-YYYY-MM-DD.jsonl.gz), a member a minute as the train describer's
# recordings are, so a crash loses at most the minute being written and the rest of the day still reads. Days kept
# by earlier versions are plain (trust-YYYY-MM-DD.jsonl): they are read as ever and left to age out, and a plain
# file already started today is added to until the day ends, so a day is in one file.
KEPT_PREFIX, KEPT_PLAIN, KEPT_PACKED = "trust-", ".jsonl", ".jsonl.gz"
_UNPACKED: Dict[str, Tuple[int, int]] = {}      # a packed day file -> (its size on disk, unpacked), once counted


def _kept_day(name: str) -> str:
    """The day (YYYY-MM-DD) of a kept TRUST file's name, or '' for any other file."""
    if name.startswith(KEPT_PREFIX) and name.endswith((KEPT_PLAIN, KEPT_PACKED)):
        return name[len(KEPT_PREFIX):len(KEPT_PREFIX) + 10]
    return ""


def keep(movements: Iterable[Movement], folder: Optional[str] = None, days: int = 90,
         today: Optional[float] = None) -> int:
    """Add TRUST reports to the day's file (one JSON line each, gzipped) in the settings folder, and remove files
    older than `days`; the number added. Never more than LIVE_KEPT_MAX_BYTES a day is kept (counted unpacked)."""
    folder = folder or store_dir()
    os.makedirs(folder, exist_ok=True)
    now = today if today is not None else time.time()
    day = time.strftime("%Y-%m-%d", time.gmtime(now))
    plain = os.path.join(folder, f"{KEPT_PREFIX}{day}{KEPT_PLAIN}")
    target = plain if os.path.isfile(plain) else os.path.join(folder, f"{KEPT_PREFIX}{day}{KEPT_PACKED}")
    most = limits.get("LIVE_KEPT_MAX_BYTES")
    added = 0
    rows = [json.dumps(vars(m), separators=(",", ":")) for m in movements]
    data = ("\n".join(rows) + "\n").encode("utf-8")
    size = _kept_size(target, most) if rows else 0
    if rows and size + len(data) <= most:
        if target == plain:
            with open(target, "ab") as fh:
                fh.write(data)
        else:
            with gzip.open(target, "ab", compresslevel=6) as gz:      # (a gzip member of its own)
                gz.write(data)
            _UNPACKED[target] = (os.path.getsize(target), size + len(data))
        added = len(rows)
    cut = time.strftime("%Y-%m-%d", time.gmtime(now - days * 86400))
    for name in os.listdir(folder):
        if "" < _kept_day(name) < cut:
            try:
                os.remove(os.path.join(folder, name))
            except OSError:
                pass
            _UNPACKED.pop(os.path.join(folder, name), None)
    return added


def _kept_size(path: str, most: int) -> int:
    """A day file's size as kept, unpacked (0 when it is not there; over `most` once it is past the day's limit).
    A packed file is counted once, then followed as it is added to, and counted again if something else wrote it."""
    if not os.path.isfile(path):
        return 0
    size = os.path.getsize(path)
    if not path.endswith(KEPT_PACKED):
        return size
    known = _UNPACKED.get(path)
    if known is not None and known[0] == size:
        return known[1]
    unpacked = sum(len(line) for line in _kept_lines(path, most + 1))
    _UNPACKED[path] = (size, unpacked)
    return unpacked


def kept(folder: Optional[str] = None, *, wanted: Optional[Callable[[Movement], bool]] = None,
         since: Optional[float] = None, stop: Callable[[], bool] = lambda: False) -> List[Movement]:
    """The TRUST reports kept (oldest day first), read a file and a line at a time so only the reports wanted are
    held: `wanted(m)` False leaves a report out, as does an actual time before `since` (seconds since 1970; whole
    days before it are not opened). A correction replaces the report it puts right, and decides whether it is
    wanted. `stop()` True ends the reading early (what was read so far is returned)."""
    out: Dict[Tuple[str, str, str, Optional[int]], Movement] = {}    # (in the order each was last reported)
    for path in _kept_files(folder, since):
        if stop():
            break
        _read_kept(path, out, since, wanted)
    return list(out.values())


def kept_by_day(folder: Optional[str] = None, *, stop: Callable[[], bool] = lambda: False) -> Iterator[List[Movement]]:
    """The TRUST reports kept, a day at a time (oldest first), so a report over many weeks never holds them all:
    a correction replaces the report it puts right within its day."""
    by_day: Dict[str, List[str]] = {}
    for path in _kept_files(folder, None):
        by_day.setdefault(_kept_day(os.path.basename(path)), []).append(path)
    for day in sorted(by_day):
        if stop():
            return
        out: Dict[Tuple[str, str, str, Optional[int]], Movement] = {}
        for path in by_day[day]:                # (a day both plain and packed: the plain one was written first)
            _read_kept(path, out, None, None)
        yield list(out.values())


def kept_days(folder: Optional[str] = None) -> List[str]:
    """The days with TRUST reports kept (2026-12-01), oldest first."""
    return sorted({_kept_day(os.path.basename(p)) for p in _kept_files(folder, None)})


def _kept_files(folder: Optional[str], since: Optional[float]) -> List[str]:
    """The kept day files, oldest first (a day's plain file before its packed one)."""
    folder = folder or store_dir()
    if not os.path.isdir(folder):
        return []
    first_day = time.strftime("%Y-%m-%d", time.gmtime(since - 86400)) if since is not None else ""
    return [os.path.join(folder, name) for name in sorted(os.listdir(folder))
            if _kept_day(name) and _kept_day(name) >= first_day]


def _kept_lines(path: str, most: int) -> Iterator[bytes]:
    """A day file's lines (each with its line end), plain or gzipped, up to `most` bytes unpacked: the rest is let
    go, so a file grown past the day's limit (or a small gzip that unpacks to far more) is never read whole. In a
    gzipped file a minute cut short by a crash is passed over and the minutes after it are still read."""
    from rstools.livefeed.recording import _unpacked
    with open(path, "rb") as fh:
        if path.endswith(KEPT_PACKED):
            pieces: Iterator[Optional[bytes]] = _unpacked(fh)
        else:
            pieces = iter(lambda: fh.read(1 << 20), b"")
        left, rest = most, b""
        for piece in pieces:
            if piece is None:                   # (a damaged member: its unfinished line is let go)
                rest = b""
                continue
            piece = piece[:left]
            left -= len(piece)
            rows = (rest + piece).split(b"\n")
            rest = rows.pop()
            for row in rows:
                yield row + b"\n"
            if left <= 0:
                return
        if rest:
            yield rest


def _read_kept(path: str, out: dict, since: Optional[float], wanted: Optional[Callable[[Movement], bool]]) -> None:
    for row in _kept_rows(_kept_lines(path, limits.get("LIVE_KEPT_MAX_BYTES"))):
        try:
            m = Movement(**row)
            if not _well_typed(m):          # (audit 5: a damaged line's values reached the reports)
                continue
            key = (m.train_id, m.stanox, m.event, m.planned)
            out.pop(key, None)              # (a correction is kept after the first)
            if (since is None or m.actual >= since) and (wanted is None or wanted(m)):
                out[key] = m
        except TypeError:
            continue


def _kept_rows(lines: Iterator[bytes]) -> Iterator[dict]:
    """The lines' JSON objects, a damaged line passed over. They are read some hundreds at a time as one list, twice
    as quick as one by one, and one by one where a line among them cannot be."""
    from itertools import batched
    for some in batched(lines, 500, strict=False):
        texts = [line.decode("utf-8", "replace") for line in some]
        try:
            rows = json.loads("[" + ",".join(texts) + "]")
        except (ValueError, RecursionError):
            rows = []
        if len(rows) != len(texts):
            rows = []
            for text in texts:
                try:
                    rows.append(json.loads(text))
                except (ValueError, RecursionError):
                    continue
        yield from (r for r in rows if isinstance(r, dict))


def _well_typed(m: Movement) -> bool:
    """Whether a kept report read back has the types Movement is written with (texts, and seconds as numbers)."""
    # (written out plainly: it is asked of every kept report, over a million for two days' records)
    return (isinstance(m.train_id, str) and isinstance(m.headcode, str) and isinstance(m.tiploc, str)
            and isinstance(m.stanox, str) and isinstance(m.event, str) and isinstance(m.platform, str)
            and isinstance(m.toc, str) and _whole(m.actual) and (m.planned is None or _whole(m.planned))
            and (m.late is None or _whole(m.late)))


def _whole(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
