"""Where Live's trains are drawn on the network, worked out away from the window.

Placing every train in Great Britain along its timetabled way (rstools.livefeed.position) is pure Python, and in a
thread of the window's own process it shares Python's lock with the window: the window could not answer for 50 to
100 ms at a time while it ran. `Apart` does it in a helper process of its own instead, which keeps the railway, the
day's timetable and what it has found of the trains' ways, and is told each time only what has changed: the
trains as they are now, and the timetables added or dropped. The day's timetable itself is read there from the
file the window read it from (packing 35 MB of it to send would hold the window for a second). Until the helper is
ready, and if it ever fails, the trains are placed here as before (`Placing`)."""
from __future__ import annotations

import itertools
import multiprocessing
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

WARM_SECS = 0.015                   # each time, a few more legs' ways along the rails are found ...
WARM_BUSY, BUSY_FROM = 0.05, 20     # ... or more while many are still wanted (just after Live is turned on)
WARM_APART = 0.1                    # ... and more in the helper process, where it holds nothing up
TIMEOUT = 30.0                      # seconds a placing may take in the helper before it is taken to have failed
FAILS_MOST = 2                      # helper failures in a session before the trains are placed here for good
RESTART_AFTER = 60.0                # seconds after a helper failure before it is started again (placed here meanwhile)


@dataclass
class RouteLite:
    headcode: str
    start: float
    end: float


@dataclass
class NetLite:
    """What placing needs of a network (rstools.network.model.Network): its grid origin, its places and its trains'
    headcodes and times."""
    north: Any
    places: Dict[str, Tuple[float, float]]
    routes: List[RouteLite] = field(default_factory=list)


def lite(net) -> NetLite:
    return NetLite(net.north, dict(net.places),
                   [RouteLite(getattr(r, "headcode", ""), r.start, r.end) for r in net.routes])


class Placing:
    """Live's trains placed on a network: the Positioner for it, each berth's signal (TPS and SMART), and the
    trains not activated while Live was on matched to their timetables."""

    def __init__(self, warm: float = 0.0) -> None:
        self.warm_more = warm                            # (seconds: the helper process finds more ways each time)
        self.positioner: Any = None
        self._pos_net: Any = None
        self._pos_bad: Any = None
        self._placer: Any = None
        self._berths: Any = None
        self._matches: Dict[str, str] = {}
        self._index: Dict[str, list] = {}
        self._index_for: Any = None
        self._stanox_of: Any = None
        from rstools.livefeed.motion import Mover
        self.mover = Mover()                             # (each train moved on smoothly from placing to placing)
        self.chosen: Dict[str, Any] = {}                 # (each train's berth used or not, decided once a berth)
        self.clocks: Dict[str, Any] = {}                 # (each train's time along its timetable, as drawn)
        self._smooth = True

    def position(self, net, bad) -> None:
        from rstools.livefeed import position
        if self.positioner is None or self._pos_net is not net or self._pos_bad is not bad:
            placer = position.placer_for(net, bad)
            track, leg = (placer.track, placer.leg) if placer is not None else (None, None)
            self.positioner = position.Positioner(position.place_finder(net, bad), position.way_finder(net),
                                                  track, leg, position.snapper(net))
            self._pos_net, self._pos_bad, self._placer, self._berths = net, bad, placer, None

    def berth_places(self, net, ref, bad, build: bool = True):
        """Where each train describer berth's signal is on the network (BerthPlaces.at), or None when TPS or SMART
        is not read; build False gives None until it has been built."""
        from rstools.livefeed import position
        if not build:
            got = self._berths
            ready = got is not None and self._pos_net is net and got.ref is ref and got.ready()
            return got.at if ready else None
        self.position(net, bad)
        if ref is None or not getattr(ref, "berths", None) or self._placer is None:
            return None
        if self._berths is None or self._berths.ref is not ref:
            self._berths = position.BerthPlaces(self._placer, ref)
        return self._berths.at

    def matched_up(self, trains: list, t: float, plans: Dict[str, Any]) -> list:
        """Each train its timetable's UID: from its activation, else matched by headcode and time (remembered for
        the train, so it is found once; rstools.livefeed.onmap.match_plan)."""
        from rstools.livefeed import onmap
        if not plans:
            return trains
        if self._index_for is not plans:
            self._index, self._index_for = onmap.by_headcode(plans), plans
            self._matches = {}                           # (the timetable has changed: match again)
            if self._stanox_of is None:
                from rstools.network import places
                gb = places.load()
                self._stanox_of = lambda tip: gb[tip].stanox if tip in gb else ""
        for tr in trains:
            if tr.uid and tr.uid in plans:
                continue
            key = tr.train_id or tr.key or tr.headcode
            uid = self._matches.get(key)
            if uid is None or uid not in plans:
                plan = onmap.match_plan(tr, self._index, t, self._stanox_of)
                uid = plan.uid if plan is not None else ""
                self._matches[key] = uid
            if uid:
                tr.uid = uid
        return trains

    def spots(self, net, trains: list, t: float, plans: Dict[str, Any], ref, bad, now: Optional[float] = None,
              smooth: bool = False) -> list:
        """Every live train on the network at time t (rstools.livefeed.onmap.placed; `now` the feed's clock, seconds
        since 1970): `smooth`, each moved on smoothly from where it was drawn at the last placing
        (rstools.livefeed.motion); else each where it was last reported."""
        import time
        from rstools.livefeed import onmap
        self.position(net, bad)
        backlog = len(self.positioner.wanted) + len(self.positioner.wanted_spots)
        self.positioner.warm(max(self.warm_more, WARM_BUSY if backlog > BUSY_FROM else WARM_SECS))
        trains = self.matched_up(trains, t, plans)
        berth_at = self.berth_places(net, ref, bad)
        berth_way = self._berths.between if berth_at is not None else None
        berth_time = self._berths.timing if berth_at is not None else None
        now = time.time() if now is None else now
        if smooth != self._smooth:                       # (turned on or off: every train starts afresh)
            from rstools.livefeed.motion import Mover
            self.mover, self._smooth = Mover(), smooth
            self.clocks.clear()
        got = onmap.placed(net, trains, t, plans, self.positioner, berth_at=berth_at, berth_way=berth_way,
                           now=now, berth_time=berth_time, chosen=self.chosen,
                           clocks=self.clocks, smooth=smooth)
        if smooth:
            self.mover.move(got, now)
        return got

    def marks(self, net, states, ref, bad, signals: bool, tracks: bool, build: bool = True,
              links: Optional[Dict[str, Any]] = None) -> list:
        """The learned signals (and occupied track circuits) to draw (rstools.livefeed.onmap.network_signalling)."""
        from rstools.livefeed.onmap import network_signalling
        if not states:
            return []
        return network_signalling(net, states, ref, signals, tracks,
                                  berth_at=self.berth_places(net, ref, bad, build=build), links=links)


# ------------------------------------------------------------------------------------------- the helper's side
@dataclass
class Job:
    """One placing, with what has changed since the last (None: as before)."""
    session: int
    t: float = 0.0
    trains: List[Any] = field(default_factory=list)
    net: Optional[NetLite] = None
    bad: Optional[set] = None
    ref_files: Optional[Tuple[str, ...]] = None      # () for no reference files
    plans: Optional[List[Tuple[str, Any]]] = None    # every timetable: (uid, plan or (day, uid) of a kept day's)
    changed: Optional[List[Tuple[str, Any]]] = None  # ... or those added or replaced since the last
    dropped: Optional[List[str]] = None              # ... and those let go
    folder: str = ""                                 # where the kept days are (rstools.livefeed.schedule)
    signalling: Optional[Tuple[list, bool, bool]] = None   # the learned bits, and whether signals and tracks show
    links: Optional[Dict[str, list]] = None          # berth steps (sclass.Signalling.berth_steps), when new
    now: float = 0.0                                 # the window's clock (seconds since 1970; 0: the helper's own)
    smooth: bool = False                             # trains moved smoothly between reports, or only where reported


@dataclass
class Placed:
    """A Job's answer: (train index, x, y, planned route, heading, speed) for each train placed, each train's
    timetable UID as matched (index, uid), and the signalling marks (None when not asked)."""
    spots: List[Tuple[int, float, float, Optional[int], Optional[float], float]]
    uids: List[Tuple[int, str]]
    marks: Optional[list]


_STATE: Dict[str, Any] = {}


def _kept_day(day: str, folder: str) -> Dict[str, Any]:
    days = _STATE.setdefault("days", {})
    got = days.get(day)
    if got is None:
        import datetime as dt

        from rstools import quietgc
        from rstools.livefeed import schedule
        with quietgc.held():
            got = {p.uid: p for p in schedule.load_day(dt.date.fromisoformat(day), folder or None) or ()}
        days[day] = got
    return got


def _plan_of(item: Any, folder: str) -> Any:
    if isinstance(item, tuple):
        return _kept_day(item[0], folder).get(item[1])
    return item


def step(job: Job) -> Placed:
    """In the helper process: the state brought up to date, then the trains placed."""
    s = _STATE
    if s.get("session") != job.session:
        s.clear()
        s.update(session=job.session, net=None, bad=set(), ref=None, plans={}, links=None,
                 placing=Placing(WARM_APART))
    if job.net is not None:
        s["net"] = job.net
    if job.bad is not None:
        s["bad"] = job.bad
    if job.links is not None:
        s["links"] = job.links
    if job.ref_files is not None:
        from rstools.livefeed.model import Reference
        s["ref"] = Reference.read(*job.ref_files) if job.ref_files else None
    if job.plans is not None:
        s["plans"] = {uid: p for uid, item in job.plans if (p := _plan_of(item, job.folder)) is not None}
    elif job.changed or job.dropped:
        plans = dict(s["plans"])                         # (a new dict each time: as the window does)
        for uid in job.dropped or ():
            plans.pop(uid, None)
        for uid, item in job.changed or ():
            p = _plan_of(item, job.folder)
            if p is not None:
                plans[uid] = p
        s["plans"] = plans
    s.pop("days", None)                  # (the day files read for them: only the timetables in use are held)
    net, placing = s["net"], s["placing"]
    if net is None:
        return Placed([], [], None)
    trains = job.trains
    index = {id(tr): i for i, tr in enumerate(trains)}
    got = placing.spots(net, trains, job.t, s["plans"], s["ref"], s["bad"], job.now or None, job.smooth)
    spots = [(index[id(sp.train)], sp.x, sp.y, sp.planned, sp.heading, sp.speed) for sp in got
             if id(sp.train) in index]
    uids = [(i, tr.uid) for i, tr in enumerate(trains) if tr.uid]
    marks = None
    if job.signalling is not None:
        states, signals, tracks = job.signalling
        marks = placing.marks(net, states, s["ref"], s["bad"], signals, tracks, links=s["links"]) \
            if (signals or tracks) else []
    return Placed(spots, uids, marks)


# ------------------------------------------------------------------------------------------- the window's side
_SESSIONS = itertools.count(1)


SENT_MOST = 500                     # changed timetables sent as they are; more are read from the day's file


class Apart:
    """The helper process that places the trains, and what it has been told (so each Job carries only changes).
    ready() is False until its first placing is done; place() then gives the trains' spots and marks. A failure
    (the helper ended, or took too long) ends it; after FAILS_MOST the trains are placed in the window's process
    for the rest of the session (`gave_up`)."""

    def __init__(self) -> None:
        self._pool: Any = None
        self._first: Any = None                          # the first Job's future (ready once it is done)
        self._warming = False
        self._closed = False
        self.session = next(_SESSIONS)
        self.fails = 0
        self._failed_at: Optional[float] = None         # (time.monotonic) when the helper last failed
        self._net_src: Any = None                       # the network sent (the window's own), as sent
        self._net: Optional[NetLite] = None
        self._bad: Any = None
        self._links: Any = None
        self._ref: Any = None
        self._plans: Optional[Dict[str, Any]] = None    # the timetables the helper has (the window's objects)
        self._kept: Dict[int, Tuple[str, str, Any]] = {}   # id(plan) -> (day, uid, plan) of a kept day's file
        self.folder = ""

    @property
    def gave_up(self) -> bool:
        return self.fails >= FAILS_MOST

    def kept_day(self, day: str, plans: Sequence[Any], folder: str) -> None:
        """These timetables are those of the day kept in folder (rstools.livefeed.schedule.load_day): the helper
        reads them there, not sent."""
        self.folder = folder
        self._kept = {id(p): (day, p.uid, p) for p in plans}       # (the day before's, let go)

    def _item(self, uid: str, p: Any) -> Any:
        kept = self._kept.get(id(p))
        return (kept[0], kept[1]) if kept is not None and kept[2] is p else p

    def job(self, net, trains: list, t: float, plans: Dict[str, Any], ref, bad,
            signalling: Optional[Tuple[list, bool, bool]] = None, smooth: bool = False,
            links: Optional[Dict[str, list]] = None) -> Job:
        """A Job for the helper: the trains now, and what has changed since the last Job made."""
        import time
        job = Job(self.session, t, list(trains), folder=self.folder, signalling=signalling, now=time.time(),
                  smooth=smooth)
        if net is not self._net_src:
            self._net_src, self._net = net, lite(net)
            job.net = self._net
        if bad is not self._bad:
            self._bad = bad
            job.bad = set(bad)
        if links is not None and links is not self._links:
            self._links = links
            job.links = links
        if ref is not self._ref:
            self._ref = ref
            job.ref_files = tuple(getattr(ref, "files", ()) or ()) if ref is not None else ()
        if plans is not self._plans:
            if self._plans is None:
                job.plans = [(uid, self._item(uid, p)) for uid, p in plans.items()]
            else:
                before = self._plans
                new = [(uid, p) for uid, p in plans.items() if before.get(uid) is not p]
                # (a few are sent themselves: the helper need not read the day's file again for them)
                job.changed = [(uid, self._item(uid, p)) for uid, p in new] if len(new) > SENT_MOST else new
                job.dropped = [uid for uid in before if uid not in plans]
            self._plans = plans
        return job

    def _start(self) -> bool:
        if self._pool is not None:
            return True
        if multiprocessing.parent_process() is not None:
            return False
        from concurrent.futures import ProcessPoolExecutor

        from rstools import isolate, pools
        try:
            self._pool = ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn"),
                                             initializer=isolate._below_normal)
        except Exception:      # noqa: BLE001 - placed in the window's process instead
            self.fails = FAILS_MOST
            return False
        pools.track(self._pool)                          # (closing the window ends it: pools.stop_all)
        return True

    def ready(self) -> bool:
        """The helper has done its first placing (one that failed is logged, and the helper started again at a
        warm_up RESTART_AFTER seconds later, up to FAILS_MOST failures)."""
        first = self._first
        if self.gave_up or self._closed or first is None or not first.done():
            return False
        try:
            error = first.exception()
        except BaseException as exc:     # noqa: BLE001 - (cancelled as the helper ended)
            error = exc
        if error is None:
            return True
        from rstools import errorlog
        errorlog.note_once("Live's helper process could not place the trains; they are placed in the app", error)
        self._failed()
        return False

    @property
    def warming(self) -> bool:
        """The helper has been started (warm_up) and is not known to have failed."""
        return self._warming

    def warm_up(self, job: Job) -> None:
        """The helper started with this Job, in a thread of its own (starting a process takes seconds; nothing
        waits for it: the trains are placed here meanwhile)."""
        if self.gave_up or self._warming or self._closed:
            return                                       # (closed: Live is off, or the window going)
        import time
        if self._failed_at is not None and time.monotonic() - self._failed_at < RESTART_AFTER:
            return                                       # (failed just now: placed here a while first)
        self._warming = True

        def start() -> None:
            if not self._start():
                self._warming = False
                return
            if self._closed:                             # (Live went off while it started)
                self.close()
                return
            try:
                self._first = self._pool.submit(step, job)
            except (RuntimeError, AttributeError):       # (closed meanwhile: the pool is gone)
                self._failed()
        import threading
        threading.Thread(target=start, name="tpt-live-placing-start", daemon=True).start()

    def place(self, job: Job) -> Placed:
        """The Job done in the helper (on a helper thread of the window: it waits). Raises OSError on a failure, and
        HelperClosed when the helper was ended on purpose (Live off, the window closing) before or while it ran."""
        pool = self._pool
        if self._closed or pool is None:
            raise HelperClosed("Live's helper process has ended")
        try:
            return pool.submit(step, job).result(timeout=TIMEOUT)
        except BaseException as exc:     # noqa: BLE001 - any failure: what the helper was told is not known now,
            if self._closed:             # so a new one is told everything (a closed one stays closed)
                raise HelperClosed("Live's helper process has ended") from exc
            self._failed()
            raise OSError(f"Live's trains could not be placed in their helper process: {exc!r}") from exc

    def _failed(self) -> None:
        """The helper failed: it is ended (not closed for good, so a later warm_up starts a new one)."""
        import time
        self.fails += 1
        self._failed_at = time.monotonic()
        self._end_pool()
        self._first = None
        self._warming = False
        self.session = next(_SESSIONS)                   # (a new helper is told everything again)
        self._net_src = self._bad = self._ref = self._plans = None

    def close(self) -> None:
        """The helper ended (Live off; for good: Live on again makes a new Apart). A start under way ends too."""
        self._closed = True
        self._end_pool()

    def _end_pool(self) -> None:
        pool, self._pool = self._pool, None
        if pool is not None:
            from rstools import pools
            pools.stop_now(pool)


class HelperClosed(OSError):
    """The helper was ended on purpose (Apart.close) while a placing waited for it: not a failure to log (4.37.21:
    it went in error.log each time Live was switched off mid-placing)."""


def rebuilt(placed: Placed, trains: list, plans: Dict[str, Any]) -> list:
    """The window's LiveSpots from a helper's answer (each train its timetable as run, as onmap.placed gives)."""
    from rstools.livefeed import onmap
    for i, uid in placed.uids:                           # (matched by headcode there, as Placing.matched_up
        if i < len(trains) and trains[i].uid != uid and (not trains[i].uid or trains[i].uid not in plans):
            trains[i].uid = uid                          # does here: a UID the timetables do not have is replaced)
    out = []
    for i, x, y, planned, heading, speed in placed.spots:
        if i >= len(trains):
            continue
        tr = trains[i]
        plan = onmap.as_run(plans.get(tr.uid), tr) if plans and tr.uid else None
        out.append(onmap.LiveSpot(x, y, tr, planned, heading, plan, speed))
    return out


__all__ = ["Apart", "Job", "NetLite", "Placed", "Placing", "lite", "rebuilt", "step"]
