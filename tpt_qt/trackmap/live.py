"""Live trains for a map page: the feed's connection (rstools.livefeed.stomp, in its own thread) with the planner's
account, the trains it tells of (rstools.livefeed.model), and the real times kept day by day. The window hears of
the connection through a queue and is told to draw again every few seconds, only while Live is on."""
from __future__ import annotations

import time
from typing import Any, List, Optional

from PySide6.QtCore import QObject, QTimer, Signal

from tpt_qt import workers

REDRAW_MS = 2000                    # the trains drawn again this often while Live is on
KEEP_EVERY = 60.0                   # seconds between adding the real times to the day's file


class LiveFeed(QObject):
    """`changed()`: time to draw the live trains again; `stateChanged(text)`: the connection's state in words."""

    changed = Signal()
    stateChanged = Signal(str)

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.q = workers.SignalQueue()
        self.dispatcher = workers.Dispatcher(self.q, {"state": self._state_in, "ref": self._ref_in}, self)
        self.timer = QTimer(self)
        self.timer.setInterval(REDRAW_MS)
        self.timer.timeout.connect(self._tick)
        self.client: Any = None                          # rstools.livefeed.stomp.Client while Live is on
        self.live: Any = None                            # rstools.livefeed.model.LiveState
        self.state = ""
        self._kept_at = 0.0

    @property
    def on(self) -> bool:
        return self.client is not None

    def start(self) -> str:
        """Connect with the saved account; '' when started, else why not (in words)."""
        from rstools.livefeed import account, model, stomp
        if self.client is not None:
            return ""
        email, password = account.load()
        if not email or not password:
            return ("Live needs your own Network Rail open data account. Sign up free at "
                    f"{account.SIGN_UP}, then add it in Settings > Live data.")
        self.live = model.LiveState()
        smart, corpus = account.files()
        live = self.live

        def read_ref() -> None:
            try:
                self.q.put(("ref", model.Reference.read(smart, corpus), live, ""))
            except Exception as exc:          # noqa: BLE001 - shown, and in the error log
                from rstools import errorlog
                self.q.put(("ref", None, live, errorlog.describe(exc)))
        workers.start(read_ref)
        self.client = stomp.Client(email, password, stomp.topics_for(True, True), live.take,
                                   lambda text: self.q.put(("state", text)))
        self.client.start()
        self.state = "Connecting..."
        self.stateChanged.emit(self.state)
        self._kept_at = time.monotonic()
        self.timer.start()
        return ""

    def stop(self) -> None:
        self.timer.stop()
        client, self.client = self.client, None
        if client is not None:
            client.stop(wait=2.0)
        self._keep()
        self.state = ""

    def trains(self) -> list:
        return self.live.now() if self.live is not None else []

    def heard(self) -> int:
        return self.live.messages if self.live is not None else 0

    # ------------------------------------------------------------------------------------------- from the queue
    def _state_in(self, text: str) -> None:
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

    def _tick(self) -> None:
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
        if not rows:
            return

        def work() -> None:
            from rstools.livefeed import account, model
            try:
                model.keep(rows, days=account.keep_days())
            except OSError as exc:
                from rstools import errorlog
                errorlog.note_once("Live times could not be kept", exc)
        workers.start(work)


__all__ = ["LiveFeed"]
