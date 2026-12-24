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
RETRY_AFTER = (300.0, 600.0, 1200.0, 3600.0)     # seconds before a timetable that could not be fetched is asked for
#                                                  again: longer each time, then every hour
CLOSING_WAIT = 5.0                  # seconds the app waits, as it closes, for the last minute's records
KEEP_EVERY = 60.0                   # seconds between adding the real times to the day's file


def fetch_problem(kind: str, exc: OSError) -> str:
    """A SMART or CORPUS file that could not be fetched, in words: the download's own (rstools.livefeed.download
    in_words: a refusal, an answer cut short, too large), else that Network Rail could not be reached."""
    from rstools.livefeed import download
    said = download.in_words(exc)
    return (f"Network Rail's {kind} file could not be fetched: {said} Switch Live trains off and on to fetch it "
            "again, or choose the file in Help > Data updates.")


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
                                                      "sections": self._sections_in,
                                                      "plates": lambda _v, _e: self.changed.emit()}, self)
        self.timer = QTimer(self)
        self.timer.setInterval(REDRAW_MS)
        self.timer.timeout.connect(self._tick)
        self.client: Any = None                          # rstools.livefeed.stomp.Client while Live is on
        self.live: Any = None                            # rstools.livefeed.model.LiveState
        self.state = ""
        self._kept_at = 0.0
        self._keeper: Optional[threading.Thread] = None   # the thread that last wrote records (_let_go waits for it)
        self.plans: Dict[str, Any] = {}                  # today's timetable by train UID (rstools.livefeed.schedule;
        #                                 replaced, never changed in place: the trains' helper thread reads it)
        self.plans_day: Any = None                       # the day it is for (datetime.date)
        self._carried: set = set()                       # ... its trains carried over from the day before, still
        #                                                  running after midnight (rstools.livefeed.onmap.carried_over)
        self._waiting: Dict[str, Any] = {}               # ... and the new day's timetables of their UIDs, waiting
        self._vstp: Dict[Any, Dict[str, Any]] = {}       # short-notice trains heard, by the day they run
        self._again_at = 0.0                             # when to fetch the timetable again (time.time(); 0: not)
        self._failed = 0                                 # ... after this many fetches that failed
        self.bad: set = set()                            # its timing points placed wrongly (national.doubtful)
        from rstools.livefeed.placing import Apart, Placing
        self.placing = Placing()                         # the trains placed in this process (until the helper's
        self.apart = Apart()                             # process is ready, or if it fails), and that helper
        self._plates_for: Any = None                     # the Reference whose berth plates are being made
        self._halt = threading.Event()                   # stops the timetable's download when Live goes off
        from rstools.livefeed.tsr import Restrictions
        self.tsr = Restrictions()                        # temporary speed restrictions (kept on this PC)
        self._weekly_at = 0.0                            # when the week's file was last looked for (monotonic)
        self.ppm: Any = None                             # the last punctuality snapshot (rstools.livefeed.rtppm)
        self.smooth = False                              # trains moved smoothly between reports (Show), or shown
        #                                                  only where each was last reported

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
                    f"{account.SIGN_UP}, then add it in Settings > Accounts and keys.")
        self.live = model.LiveState()
        self.live.signalling = sclass.Signalling()       # (the meanings kept from before are read in a moment)
        self.live.recording = []                         # (the TD messages kept, to work the signalling out again)
        smart, corpus = account.files()
        live = self.live
        halt = threading.Event()                         # (each session its own: an old download never carries on)

        def learned() -> None:
            from rstools.livefeed import learn, shared
            kept, table = sclass.load(), sclass.load_tables()
            self.q.put(("learned", kept, table, shared.load(), live))
            try:                                         # (every copy's shared signalling, fetched each week)
                if shared.fetch_weekly() and not halt.is_set():
                    self.q.put(("learned", sclass.Learner(), table, shared.load(), live))
            except OSError as exc:
                from rstools import errorlog
                errorlog.note_once("Live trains could not fetch the signalling every copy shares", exc)
            try:                                         # (the tables' track sections, the first time: from the
                counted = learn.sections_at_start(kept, table, halt.is_set)     # recordings, in this thread)
            except (OSError, ValueError) as exc:
                from rstools import errorlog
                errorlog.note_once("The track sections could not be counted from the recordings", exc)
                counted = None
            if counted is not None:
                self.q.put(("sections", counted, live))
        workers.start(learned)

        def recall() -> None:                            # (today's times from before Live was on: the panel's
            try:                                         # actual times, and how late trains already running are)
                live.recall(model.kept(since=time.time() - model.FORGET_AFTER, stop=halt.is_set))
            except OSError as exc:
                from rstools import errorlog
                errorlog.note_once("Live trains' times kept earlier could not be read", exc)

        workers.start(lambda: self._read_ref(email, password, smart, corpus, live, halt))
        workers.start(recall)
        self._halt = halt
        from rstools.livefeed import schedule
        self.plans, self._carried, self._waiting = {}, set(), {}
        self._vstp, self._again_at, self._failed = {}, 0.0, 0
        from rstools.livefeed.placing import Apart, Placing
        self.apart.close()
        self.placing, self.apart = Placing(), Apart()
        self.plans_day = day = schedule.today()
        workers.start(lambda: self._timetable(email, password, live, day, halt))
        import os

        from rstools.livefeed import download, tsr
        self.tsr.load(os.path.join(download.store_dir(), "tsr.json"))
        if self.tsr.by_route:
            self.restrictionsChanged.emit()
        if time.monotonic() - self._weekly_at >= tsr.WEEKLY_EVERY or not self._weekly_at:
            self._weekly_at = time.monotonic()           # (the week's file from GitHub, heard at 06:00 on Friday
            restrictions = self.tsr                      # whether or not this PC was on: looked for once a while)

            def weekly() -> None:
                try:
                    if tsr.fetch_weekly(restrictions):
                        self.q.put(("tsr", live))
                except OSError as exc:
                    from rstools import errorlog
                    errorlog.note_once("Live trains could not fetch the week's speed restrictions", exc)
            workers.start(weekly)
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

    def stop(self, closing: bool = False) -> None:
        """Live off. `closing`: the app is ending, so the last minute's records are waited for (a few seconds at
        most: the thread that keeps them would end with the app)."""
        self.timer.stop()
        self.apart.close()                               # (Live's helper process ends with it)
        self._halt.set()
        client, self.client = self.client, None
        if client is not None:
            client.stop(wait=2.0)
        keeping = self._keep()
        if closing and keeping is not None:
            keeping.join(CLOSING_WAIT)
        self.state = ""
        self._let_go(keeping)

    def _let_go(self, keeping: Optional[threading.Thread]) -> None:
        """Another copy of the app may record from now on, once the last records are kept (`keeping`, and any still
        being written from the minute before); not when Live has been turned on again here meanwhile."""
        writing = [t for t in (self._keeper, keeping) if t is not None and t.is_alive()]

        def done() -> None:
            for t in writing:
                t.join()
            if self.client is None:
                from rstools.livefeed import recording
                recording.let_go()
        if not writing:
            done()
        else:
            threading.Thread(target=done, name="tpt-live-let-go", daemon=True).start()

    def trains(self) -> list:
        return self.live.now() if self.live is not None else []

    def spots_and_marks(self, net, t: float, signalling: Optional[tuple] = None) -> tuple:
        """(spots, marks): every live train on the network `net` at time t (seconds from midnight), where it was
        last reported or, with `smooth`, moved on between reports (rstools.livefeed.placing.Placing), and
        (signalling: (signals, tracks) to show) the learned signalling's marks, worked out in Live's helper process
        once it is ready (rstools.livefeed.placing.Apart), here meanwhile or if it fails. On a helper thread of the
        window: it waits for the helper process."""
        from rstools.livefeed import placing
        trains, plans, bad = self.trains(), self.plans, self.bad
        ref = self.live.ref if self.live is not None else None
        states = self.signalling() if signalling is not None and any(signalling) else []
        sig = (states, signalling[0], signalling[1]) if signalling is not None else None
        links = self.steps() if states else None
        apart, smooth = self.apart, self.smooth
        mirrored = ref is None or bool(getattr(ref, "files", ()))   # (the helper reads the same files)
        if mirrored and not apart.gave_up:
            if apart.ready():                            # (what was placed here is kept: the signals' berth
                try:                                     # places are drawn from it, and it is the fallback)
                    placed = apart.place(apart.job(net, trains, t, plans, ref, bad, sig, smooth, links))
                    return placing.rebuilt(placed, trains, plans), placed.marks
                except placing.HelperClosed:             # (Live off or the window closing: placed here, unlogged)
                    pass
                except OSError as exc:
                    from rstools import errorlog
                    errorlog.note_once("Live trains' helper process stopped; the trains are placed in the app", exc)
            elif not apart.warming:
                apart.warm_up(apart.job(net, trains, t, plans, ref, bad, sig, smooth, links))
        spots = self.placing.spots(net, trains, t, plans, ref, bad, smooth=smooth)
        marks = (self.placing.marks(net, states, ref, bad, signalling[0], signalling[1], links=links)
                 if signalling is not None else None)
        return spots, marks

    def berth_places(self, net, build: bool = True):
        """Where each train describer berth's signal is on the network `net` (BerthPlaces.at), or None when TPS or
        Network Rail's SMART file is not read; build False gives None until it is built (by placing here)."""
        ref = self.live.ref if self.live is not None else None
        return self.placing.berth_places(net, ref, self.bad, build)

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

    def signalling(self) -> list:
        """The signalling bits whose meaning is learned, as they are now (rstools.livefeed.sclass.BitState)."""
        live = self.live
        return live.signalling.known() if live is not None and live.signalling is not None else []

    def steps(self) -> dict:
        """The berth steps trains make (rstools.livefeed.sclass.Signalling.berth_steps)."""
        live = self.live
        return live.signalling.berth_steps() if live is not None and live.signalling is not None else {}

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
        import datetime as dt

        from rstools.livefeed import schedule
        today = schedule.today()
        for day in (today, today + dt.timedelta(days=1)):
            plan = schedule.vstp_plan_from_bytes(body, day)
            if plan is not None:                         # (tomorrow's is kept until then)
                self.q.put(("vstp", plan, live, day))

    def _read_ref(self, email: str, password: str, smart: str, corpus: str, live, halt: threading.Event) -> None:
        """SMART and CORPUS read for Live (in a helper thread): each as chosen in Settings, else fetched with the
        account (weekly). A failure every fetch would meet (Network Rail not reached, the account refused) leaves
        the other unasked."""
        from rstools.livefeed import model
        got = {"SMART": smart, "CORPUS": corpus}
        missed: List[str] = []                    # (the fetches that failed, said once the files are read)
        gave_up = False                           # (Network Rail not reached or the account refused: the
        for kind, chosen in got.items():          # other file is not asked for; not chosen in Settings:
            if not chosen and not halt.is_set():  # fetched with the account, weekly)
                from rstools.livefeed import download
                if gave_up:
                    missed.append(f"Network Rail's {kind} file was not fetched either.")
                    continue
                try:
                    self.q.put(("state", f"Fetching Network Rail's {kind} file...", live))
                    got[kind] = download.reference(email, password, kind, stop=halt.is_set)
                except OSError as exc:
                    from rstools import errorlog
                    errorlog.note_once(f"Live trains' {kind} file could not be fetched", exc)
                    gave_up = isinstance(exc, download.GiveUp)
                    if not halt.is_set():
                        missed.append(fetch_problem(kind, exc))
        try:
            ref = model.Reference.read(got["SMART"], got["CORPUS"])
            ref.files = (got["SMART"], got["CORPUS"])     # (read again by Live's helper process)
            self.q.put(("ref", ref, live, "", " ".join(missed)))
        except Exception as exc:          # shown (a file check's own words), else logged
            self.q.put(("ref", None, live, workers.problem(exc, "Network Rail's reference files could not be "
                                                                "read")))

    def _timetable(self, email: str, password: str, live, day=None, halt: Optional[threading.Event] = None,
                   fresh: bool = False) -> None:
        """The day's timetable (in a helper thread): as kept (not when `fresh`), else fetched from Network Rail with
        the account and the day's trains picked out and kept; with the day before's as kept, if it is, for its
        trains still running after midnight."""
        import datetime as dt

        from rstools import quietgc
        from rstools.livefeed import onmap, schedule
        day = day or schedule.today()
        halt = halt or self._halt
        try:
            self.q.put(("state", "Reading today's timetable...", live))
            with quietgc.held():                         # (tens of thousands of trains: no collection meanwhile,
                plans = None                             # and none looking through them later; rstools.quietgc)
                if not fresh:
                    plans = schedule.load_day(day)
            if plans is None:
                self.q.put(("state", "Fetching Network Rail's timetable for today (once a day)...", live))

                def said(n: int) -> None:
                    if n % (50 << 20) < (1 << 20):           # (every 50 MB or so)
                        self.q.put(("state", f"Fetching Network Rail's timetable: {n >> 20} MB...", live))
                path = schedule.fetch(email, password, progress=said, stop=halt.is_set)
                self.q.put(("state", "Reading today's trains from the timetable...", live))
                with quietgc.held():
                    plans = schedule.day_plans(schedule.lines_of(path), day, halt.is_set)
                if halt.is_set():
                    return
                schedule.save_day(plans, day)
            from rstools.mapdata.national import doubtful, gb_place
            with quietgc.held():
                before = schedule.load_day(day - dt.timedelta(days=1)) or []
            import os
            bad = doubtful(plans + before, gb_place)
            before = onmap.past_midnight(before)         # (the rest are let go: a whole day is hundreds of MB)
            folder = os.path.dirname(schedule.day_path(day))   # (Live's helper process reads them there itself)
            self.apart.kept_day(day.isoformat(), plans, folder)
            self.q.put(("plans", {p.uid: p for p in plans}, live, "", bad, day, {p.uid: p for p in before}, fresh))
        except Exception as exc:              # said (the fetch's own words), else in the error log
            self.q.put(("plans", {}, live, workers.problem(exc), set(), day, {}, fresh))

    def _plans_in(self, plans: dict, live, error: str, bad: set, day=None, before: Optional[dict] = None,
                  fresh: bool = False) -> None:
        if live is not self.live or (day is not None and day != self.plans_day):
            return                                       # (Live was switched off and on, or the day has changed)
        from rstools.livefeed import onmap
        self._fetch_again(day, bool(error))
        if error and fresh and self.plans:
            return                                       # (what was read before is kept, and it is asked for again)
        current, carried = self.plans, self._carried
        if fresh:                                        # (in place of the one read before, not added to it)
            current = {uid: p for uid, p in current.items() if uid in carried}
            self._waiting = {}
        if before:                                       # (the day before's trains still running after midnight)
            more = onmap.carried_over(before, onmap.now_on_the_day()[0])
            current, carried = {**more, **current}, carried | set(more)
        self.plans, self._waiting = onmap.add_plans(      # (with the short-notice trains heard for the day)
            current, carried, self._waiting, {**plans, **self._vstp.get(self.plans_day, {})})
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

    def _fetch_again(self, day, failed: bool) -> None:
        """When to ask for the day's timetable again: a while after a fetch that failed (a laptop waking before its
        Wi-Fi), or once that morning's file is out if this one was fetched before it was."""
        from rstools.livefeed import schedule
        self._again_at = 0.0
        if failed:
            self._again_at = time.time() + RETRY_AFTER[min(self._failed, len(RETRY_AFTER) - 1)]
            self._failed += 1
            return
        self._failed = 0
        if day is not None and schedule.early(day):
            self._again_at = schedule.published(day).timestamp()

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
            errorlog.note_once("Live trains' speed restrictions could not be kept", exc)
        self.restrictionsChanged.emit()

    def _rtppm_in(self, snap, live) -> None:
        if live is self.live:
            self.ppm = snap
            self.punctualityChanged.emit()

    def _vstp_in(self, plan, live, day=None) -> None:
        if live is not self.live:
            return
        self._vstp.setdefault(day if day is not None else self.plans_day, {})[plan.uid] = plan
        if day is None or day == self.plans_day:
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
        self._vstp = {d: got for d, got in self._vstp.items() if d is not None and d >= day}
        self._failed = 0
        self._journeys()
        self._read_day(live, day)

    def _read_day(self, live, day, fresh: bool = False) -> None:
        self._again_at = 0.0
        halt = self._halt

        def read() -> None:
            from rstools.livefeed import account
            email, password = account.load()
            self._timetable(email, password, live, day, halt, fresh)
        workers.start(read)

    def heard(self) -> int:
        return self.live.messages if self.live is not None else 0

    # ------------------------------------------------------------------------------------------- from the queue
    def _state_in(self, text: str, live=None) -> None:
        if live is not None and live is not self.live:
            return                                       # (from a session switched off since)
        self.state = text
        self.stateChanged.emit(text)

    def _ref_in(self, ref, live, error: str, missed: str = "") -> None:
        if live is not self.live:
            return                                       # (Live was switched off and on again since)
        if ref is not None:
            live.set_ref(ref)
        if error:
            self.stateChanged.emit("The SMART or CORPUS file could not be read: " +
                                   (error.splitlines() or ["failed"])[0])
        elif missed:                                     # (a fetch failed: said, not left to look like no files)
            self.stateChanged.emit(missed)
        elif not ref.tiplocs:
            self.stateChanged.emit("Add Network Rail's SMART and CORPUS files in Help > Data updates, so trains can "
                                   "be placed from the train describer.")

    def _learned_in(self, learner, table, common, live) -> None:
        if live is self.live and live.signalling is not None:
            live.signalling.adopt(learner, table, common)

    def _sections_in(self, counted, live) -> None:
        if live is self.live and live.signalling is not None:
            live.signalling.take_sections(counted)

    def _tick(self) -> None:
        from rstools.livefeed import onmap, schedule
        if self.plans_day is not None and schedule.today() != self.plans_day:
            self._new_day()
        elif self._again_at and time.time() >= self._again_at:
            self._read_day(self.live, self.plans_day, fresh=True)
        if self._carried:
            self.plans, self._carried, self._waiting = onmap.let_go(self.plans, self._carried, self._waiting,
                                                                    onmap.now_on_the_day()[0])
        if time.monotonic() - self._kept_at >= KEEP_EVERY:
            self._kept_at = time.monotonic()
            self._keeper = self._keep() or self._keeper
        self.changed.emit()

    def _keep(self) -> Optional[threading.Thread]:
        """The TRUST reports heard since last time, added to the day's file in a helper thread (which is returned).
        What cannot be written is given back, to be tried again a minute later."""
        live = self.live
        if live is None:
            return None
        rows: List = live.take_movements()
        signalling = live.signalling if live.signalling is not None and live.signalling.dirty else None
        import sys
        restored = sys.modules.get("rstools.backup")
        if restored is not None and restored.learning_restored:  # (a backup's learning restored: not written over)
            signalling = None
        heard = live.take_recording()
        cancels = live.take_cancels()
        if not rows and signalling is None and not heard and not cancels:
            return None

        def work() -> None:
            from rstools.livefeed import account, model, recording, runrecord
            try:
                if rows:
                    model.keep(rows, days=account.keep_days())
            except OSError as exc:
                from rstools import errorlog
                errorlog.note_once("Live trains' times could not be kept", exc)
                live.give_back(rows, [], [])
            try:                                  # (before the two-year record, which can take seconds)
                if heard:
                    recording.append(heard)
            except OSError as exc:
                from rstools import errorlog
                errorlog.note_once("The train describer recording could not be kept", exc)
                live.give_back([], [], heard)
            try:                                  # (the two-year record: a day once it has ended)
                runrecord.add_cancels(cancels)
                runrecord.add_ended_days()
            except Exception as exc:              # audit 5: a damaged record must not stop the
                from rstools import errorlog      # signalling and the recording below from being kept
                errorlog.note_once("The two-year running record could not be added to", exc)
            if signalling is not None:
                signalling.keep()
        return workers.start(work)


__all__ = ["LiveFeed"]
