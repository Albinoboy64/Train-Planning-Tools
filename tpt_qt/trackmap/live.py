"""Live trains for a map page: the feed's connection (rstools.livefeed.stomp, in its own thread) with the planner's
account, the trains it tells of (rstools.livefeed.model), and the real times kept day by day. The window hears of
the connection through a queue and is told to draw again every few seconds, only while Live is on."""
from __future__ import annotations

import threading
import time
from typing import Any, Dict, List, Optional

from PySide6.QtCore import QObject, QTimer, Signal

from tpt_qt import workers

REDRAW_MS = 400                     # the trains moved and drawn again this often while Live is on (placing every
#                                     train in Great Britain takes ~35 ms in a helper thread, drawing them ~3 ms)
WARM_SECS = 0.015                   # ... finding a few more legs' ways along the rails each time ...
WARM_BUSY, BUSY_FROM = 0.05, 20     # ... or more while many are still wanted (just after Live is turned on, so the
#                                     trains are on their lines within a minute; this runs in the trains' thread,
#                                     sharing Python with the window: 0.1 s each time made the map judder)
KEEP_EVERY = 60.0                   # seconds between adding the real times to the day's file


class LiveFeed(QObject):
    """`changed()`: time to draw the live trains again; `stateChanged(text)`: the connection's state in words."""

    changed = Signal()
    stateChanged = Signal(str)
    restrictionsChanged = Signal()                       # a new batch of speed restrictions (TSR)
    timetableRead = Signal()                             # today's national timetable is read (and kept)
    punctualityChanged = Signal()                        # a new punctuality snapshot (RTPPM)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"state": self._state_in, "ref": self._ref_in,
                                                      "plans": self._plans_in, "vstp": self._vstp_in,
                                                      "tsr": self._tsr_in, "rtppm": self._rtppm_in,
                                                      "learned": self._learned_in,
                                                      "plates": lambda _v, _e: self.changed.emit()}, self)
        self.timer = QTimer(self)
        self.timer.setInterval(REDRAW_MS)
        self.timer.timeout.connect(self._tick)
        self.client: Any = None                          # rstools.livefeed.stomp.Client while Live is on
        self.live: Any = None                            # rstools.livefeed.model.LiveState
        self.state = ""
        self._kept_at = 0.0
        self.plans: Dict[str, Any] = {}                  # today's timetable by train UID (rstools.livefeed.schedule;
        #                                 replaced, never changed in place: the trains' helper thread reads it)
        self.plans_day: Any = None                       # the day it is for (datetime.date)
        self._carried: set = set()                       # ... its trains carried over from the day before, still
        #                                                  running after midnight (rstools.livefeed.onmap.carried_over)
        self._waiting: Dict[str, Any] = {}               # ... and the new day's timetables of their UIDs, waiting
        self.bad: set = set()                            # its timing points placed wrongly (national.doubtful)
        self._matches: Dict[str, str] = {}               # trains not activated while Live was on: their timetables
        self._index: Dict[str, list] = {}                # ... found by headcode (the index made once)
        self._index_for: Any = None
        self._index_size = 0
        self._stanox_of: Any = None
        self._pos_bad: Any = None
        self.positioner: Any = None                      # rstools.livefeed.position.Positioner for the network shown
        self._pos_net: Any = None
        self._placer: Any = None                         # ... its rstools.livefeed.position.Placer (TPS)
        self._berths: Any = None                         # ... and BerthPlaces (each berth's signal, from TPS)
        self._plates_for: Any = None                     # the Reference whose berth plates are being made
        self._halt = threading.Event()                   # stops the timetable's download when Live goes off
        from rstools.livefeed.tsr import Restrictions
        self.tsr = Restrictions()                        # temporary speed restrictions (kept on this PC)
        self.ppm: Any = None                             # the last punctuality snapshot (rstools.livefeed.rtppm)

    @property
    def on(self) -> bool:
        return self.client is not None

    def start(self) -> str:
        """Connect with the saved account; '' when started, else why not (in words)."""
        from rstools.livefeed import account, model, sclass, stomp
        if self.client is not None:
            return ""
        email, password = account.load()
        if not email or not password:
            return ("Live trains needs your own Network Rail open data account. Sign up free at "
                    f"{account.SIGN_UP}, then add it in Settings > Live data.")
        self.live = model.LiveState()
        self.live.signalling = sclass.Signalling()       # (the meanings kept from before are read in a moment)
        self.live.recording = []                         # (the TD messages kept, to work the signalling out again)
        smart, corpus = account.files()
        live = self.live
        workers.start(lambda: self.q.put(("learned", sclass.load(), sclass.load_tables(), live)))

        halt = threading.Event()                         # (each session its own: an old download never carries on)

        def read_ref() -> None:
            got = {"SMART": smart, "CORPUS": corpus}
            for kind, chosen in got.items():          # (not chosen in Settings: fetched with the account, weekly)
                if not chosen and not halt.is_set():
                    try:
                        from rstools.livefeed import download
                        self.q.put(("state", f"Fetching Network Rail's {kind} file...", live))
                        got[kind] = download.reference(email, password, kind, stop=halt.is_set)
                    except OSError as exc:
                        from rstools import errorlog
                        errorlog.note_once(f"Live's {kind} file could not be fetched", exc)
            try:
                self.q.put(("ref", model.Reference.read(got["SMART"], got["CORPUS"]), live, ""))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                self.q.put(("ref", None, live, errorlog.describe(exc)))
        workers.start(read_ref)
        self._halt = halt
        from rstools.livefeed import schedule
        self.plans, self._carried, self._waiting = {}, set(), {}
        self.plans_day = day = schedule.today()
        workers.start(lambda: self._timetable(email, password, live, day, halt))
        import os

        from rstools.livefeed import download
        self.tsr.load(os.path.join(download.store_dir(), "tsr.json"))
        if self.tsr.by_route:
            self.restrictionsChanged.emit()
        self.client = stomp.Client(email, password, stomp.topics_for(True, True, ["VSTP_ALL", "TSR_ALL_ROUTE",
                                                                                 "RTPPM_ALL"]),
                                   lambda topic, body: self._message(topic, body, live),
                                   lambda text: self.q.put(("state", text, live)))
        self.client.start()
        self.state = "Connecting..."
        self.stateChanged.emit(self.state)
        self._kept_at = time.monotonic()
        self.timer.start()
        return ""

    def stop(self) -> None:
        self.timer.stop()
        self._halt.set()
        client, self.client = self.client, None
        if client is not None:
            client.stop(wait=2.0)
        self._keep()
        self.state = ""

    def trains(self) -> list:
        return self.live.now() if self.live is not None else []

    def spots(self, net, t: float) -> list:
        """Every live train on the network `net` at time t (seconds from midnight): along its timetabled way where
        Network Rail's timetable is read, else where it was last reported (rstools.livefeed.onmap.placed)."""
        from rstools.livefeed import onmap
        plans = self.plans                               # (one timetable for the whole frame: the window's thread
        #                                                  puts a new one in place, never changes this one)
        self._position(net)
        backlog = len(self.positioner.wanted) + len(self.positioner.wanted_spots)
        self.positioner.warm(WARM_BUSY if backlog > BUSY_FROM else WARM_SECS)
        trains = self._matched_up(self.trains(), t, plans)
        berth_at = self.berth_places(net)
        berth_way = self._berths.between if berth_at is not None else None
        berth_time = self._berths.timing if berth_at is not None else None
        return onmap.placed(net, trains, t, plans, self.positioner, berth_at=berth_at, berth_way=berth_way,
                            berth_time=berth_time)

    def _matched_up(self, trains: list, t: float, plans: Optional[Dict[str, Any]] = None) -> list:
        """Each train its timetable's UID: from its activation, else matched by headcode and time (remembered for
        the train, so it is found once; rstools.livefeed.onmap.match_plan)."""
        from rstools.livefeed import onmap
        plans = self.plans if plans is None else plans
        if not plans:
            return trains
        if self._index_for is not plans:
            self._index, self._index_for, self._index_size = onmap.by_headcode(plans), plans, len(plans)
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

    def _position(self, net) -> None:
        from rstools.livefeed import position
        if self.positioner is None or self._pos_net is not net or self._pos_bad is not self.bad:
            placer = position.placer_for(net, self.bad)
            track, leg = (placer.track, placer.leg) if placer is not None else (None, None)
            self.positioner = position.Positioner(position.place_finder(net, self.bad), position.way_finder(net),
                                                  track, leg)
            self._pos_net, self._pos_bad, self._placer, self._berths = net, self.bad, placer, None

    def plates(self):
        """Each berth's signal plate (rstools.livefeed.position.berth_signals), for the track diagram pages: None
        until it is made, which the first ask starts in a helper thread (the trains are then drawn again)."""
        from rstools.livefeed import position
        ref = self.live.ref if self.live is not None else None
        if ref is None or not getattr(ref, "berths", None):
            return None
        made = position.berth_signals_made(ref)
        if made is None and self._plates_for is not ref:
            self._plates_for = ref
            q = self.q

            def work() -> None:
                try:
                    position.berth_signals(ref)
                finally:
                    q.put(("plates", None, ""))
            workers.start(work)
        return made

    def berth_places(self, net, build: bool = True):
        """Where each train describer berth's signal is on the network `net` (BerthPlaces.at), or None when TPS or
        Network Rail's SMART file is not read. Only the trains' helper thread (spots) builds it (`build`: reading
        TPS takes about half a second); the window's own thread asks with build=False and gets None until it is
        built."""
        from rstools.livefeed import position
        ref = self.live.ref if self.live is not None else None
        if not build:
            got = self._berths
            ready = got is not None and self._pos_net is net and got.ref is ref and got.ready()
            return got.at if ready else None
        self._position(net)
        if ref is None or not getattr(ref, "berths", None) or self._placer is None:
            return None
        if self._berths is None or self._berths.ref is not ref:
            self._berths = position.BerthPlaces(self._placer, ref)
        return self._berths.at

    def signalling(self) -> list:
        """The signalling bits whose meaning is learned, as they are now (rstools.livefeed.sclass.BitState)."""
        live = self.live
        return live.signalling.known() if live is not None and live.signalling is not None else []

    def reports_of(self, train_id: str) -> list:
        return self.live.reports_of(train_id) if self.live is not None else []

    # ------------------------------------------------------------------------------------------- the timetable
    def _message(self, topic: str, body: bytes, live) -> None:
        """A message from the feed (in its thread): short-notice trains to the window, the rest to the state."""
        if topic == "TSR_ALL_ROUTE":
            if self.tsr.take(body):
                self.q.put(("tsr", live))
            return
        if topic == "RTPPM_ALL":
            from rstools.livefeed import rtppm
            snap = rtppm.parse(body)
            if snap is not None:
                self.q.put(("rtppm", snap, live))
            return
        if topic != "VSTP_ALL":
            live.take(topic, body)
            return
        import json

        from rstools.livefeed import schedule
        try:
            plan = schedule.vstp_plan(json.loads(body.decode("utf-8", "replace")), schedule.today())
        except ValueError:
            return
        if plan is not None:
            self.q.put(("vstp", plan, live))

    def _timetable(self, email: str, password: str, live, day=None, halt: Optional[threading.Event] = None) -> None:
        """The day's timetable (in a helper thread): as kept, else fetched from Network Rail with the account and
        the day's trains picked out and kept; with the day before's as kept, if it is, for its trains still running
        after midnight."""
        import datetime as dt

        from rstools.livefeed import schedule
        day = day or schedule.today()
        halt = halt or self._halt
        try:
            plans = schedule.load_day(day)
            if plans is None:
                self.q.put(("state", "Fetching Network Rail's timetable for today (once a day)...", live))

                def said(n: int) -> None:
                    if n % (50 << 20) < (1 << 20):           # (every 50 MB or so)
                        self.q.put(("state", f"Fetching Network Rail's timetable: {n >> 20} MB...", live))
                path = schedule.fetch(email, password, progress=said, stop=halt.is_set)
                self.q.put(("state", "Reading today's trains from the timetable...", live))
                plans = schedule.day_plans(schedule.lines_of(path), day, halt.is_set)
                if halt.is_set():
                    return
                schedule.save_day(plans, day)
            from rstools.mapdata.national import doubtful, gb_place
            before = schedule.load_day(day - dt.timedelta(days=1)) or []
            self.q.put(("plans", {p.uid: p for p in plans}, live, "", doubtful(plans + before, gb_place), day,
                        {p.uid: p for p in before}))
        except Exception as exc:              # noqa: BLE001 - said, and in the error log
            from rstools import errorlog
            self.q.put(("plans", {}, live, errorlog.describe(exc), set(), day, {}))

    def _plans_in(self, plans: dict, live, error: str, bad: set, day=None, before: Optional[dict] = None) -> None:
        if live is not self.live or (day is not None and day != self.plans_day):
            return                                       # (Live was switched off and on, or the day has changed)
        from rstools.livefeed import onmap
        current, carried = self.plans, self._carried
        if before:                                       # (the day before's trains still running after midnight)
            more = onmap.carried_over(before, onmap.now_on_the_day()[0])
            current, carried = {**more, **current}, carried | set(more)
        self.plans, self._waiting = onmap.add_plans(current, carried, self._waiting, plans)
        self._carried = carried
        self._journeys()
        if bad:
            self.bad = set(bad)                          # (timing points placed wrongly: left out)
        if error:
            self.stateChanged.emit("Network Rail's timetable could not be fetched (trains are shown where they "
                                   "were last reported): " + (error.splitlines() or ["failed"])[0])
        else:
            from rstools.naming import plural
            self.stateChanged.emit(f"Timetable read: {plural(len(plans), 'train')} today across Great Britain.")
            self.timetableRead.emit()

    def _tsr_in(self, live) -> None:
        if live is not self.live:
            return
        import os

        from rstools.livefeed import download
        try:
            os.makedirs(download.store_dir(), exist_ok=True)
            self.tsr.save(os.path.join(download.store_dir(), "tsr.json"))
        except OSError as exc:
            from rstools import errorlog
            errorlog.note_once("Live's speed restrictions could not be kept", exc)
        self.restrictionsChanged.emit()

    def _rtppm_in(self, snap, live) -> None:
        if live is self.live:
            self.ppm = snap
            self.punctualityChanged.emit()

    def _vstp_in(self, plan, live) -> None:
        if live is self.live:
            from rstools.livefeed import onmap
            self.plans, self._waiting = onmap.add_plans(self.plans, self._carried, self._waiting, {plan.uid: plan})
            self._journeys()

    def _journeys(self) -> None:
        """The live trains told apart by the day's booked journeys as they now are (the plans change)."""
        if self.live is not None:
            from rstools.livefeed import model
            self.live.journeys = model.Journeys(self.plans.values())

    def _new_day(self) -> None:
        """Past midnight while Live is on: the day before's trains still running are kept (carried over, until
        each ends) and the new day's timetable is read (fetched once a day) in a helper thread."""
        from rstools.livefeed import onmap, schedule
        day, live = schedule.today(), self.live
        carried = onmap.carried_over(self.plans, onmap.now_on_the_day()[0])
        self.plans, self._carried, self._waiting, self.plans_day = carried, set(carried), {}, day
        self._journeys()

        halt = self._halt

        def read() -> None:
            from rstools.livefeed import account
            email, password = account.load()
            self._timetable(email, password, live, day, halt)
        workers.start(read)

    def heard(self) -> int:
        return self.live.messages if self.live is not None else 0

    # ------------------------------------------------------------------------------------------- from the queue
    def _state_in(self, text: str, live=None) -> None:
        if live is not None and live is not self.live:
            return                                       # (from a session switched off since)
        self.state = text
        self.stateChanged.emit(text)

    def _ref_in(self, ref, live, error: str) -> None:
        if live is not self.live:
            return                                       # (Live was switched off and on again since)
        if ref is not None:
            live.set_ref(ref)
        if error:
            self.stateChanged.emit("The SMART or CORPUS file could not be read: " +
                                   (error.splitlines() or ["failed"])[0])
        elif not ref.tiplocs:
            self.stateChanged.emit("Add Network Rail's SMART and CORPUS files in Settings > Live data, so trains "
                                   "can be placed from the train describer.")

    def _learned_in(self, learner, table, live) -> None:
        if live is self.live and live.signalling is not None:
            live.signalling.adopt(learner, table)

    def _tick(self) -> None:
        from rstools.livefeed import onmap, schedule
        if self.plans_day is not None and schedule.today() != self.plans_day:
            self._new_day()
        if self._carried:
            self.plans, self._carried, self._waiting = onmap.let_go(self.plans, self._carried, self._waiting,
                                                                    onmap.now_on_the_day()[0])
        if time.monotonic() - self._kept_at >= KEEP_EVERY:
            self._kept_at = time.monotonic()
            self._keep()
        self.changed.emit()

    def _keep(self) -> None:
        """The TRUST reports heard since last time, added to the day's file in a helper thread."""
        live = self.live
        if live is None:
            return
        rows: List = live.take_movements()
        signalling = live.signalling if live.signalling is not None and live.signalling.dirty else None
        heard = live.take_recording()
        if not rows and signalling is None and not heard:
            return

        def work() -> None:
            from rstools.livefeed import account, model
            try:
                if rows:
                    model.keep(rows, days=account.keep_days())
            except OSError as exc:
                from rstools import errorlog
                errorlog.note_once("Live times could not be kept", exc)
            if signalling is not None:
                signalling.keep()
            if heard:
                from rstools.livefeed import recording
                try:
                    recording.append(heard)
                except OSError as exc:
                    from rstools import errorlog
                    errorlog.note_once("The train describer recording could not be kept", exc)
        workers.start(work)


__all__ = ["LiveFeed"]
