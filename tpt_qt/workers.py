"""Work on helper threads, its messages handed to the window without polling.

The backend's jobs (cwn_compare.stock_jobs and the rest) report through a queue: a StopQueue, whose stop() makes
the next progress message raise Cancelled in the worker. SignalQueue is one, and every put() also emits a queued
Qt signal, so the window reads the queue only when something is in it: an idle window uses no CPU (the Tk window
checks its queue every second while idle)."""
from __future__ import annotations

import queue
import threading
from typing import Callable, Dict, List

from PySide6.QtCore import QObject, Qt, Signal

from rstools.cancel import StopQueue


class _Bell(QObject):
    rang = Signal()


class SignalQueue(StopQueue):
    """A StopQueue that tells the window (on its own thread) each time a message arrives."""

    def __init__(self) -> None:
        super().__init__()
        self.bell = _Bell()

    def put(self, item, block=True, timeout=None):
        try:
            super().put(item, block, timeout)
        finally:
            try:
                self.bell.rang.emit()          # queued to the window's thread (the bell lives there)
            except RuntimeError:
                pass                           # the window has gone


class Dispatcher(QObject):
    """Reads a SignalQueue when it rings and calls each message's handler: handlers[item[0]](*item[1:])."""

    def __init__(self, q: SignalQueue, handlers: Dict[str, Callable], parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.q, self.handlers = q, handlers
        q.bell.rang.connect(self.drain, Qt.ConnectionType.QueuedConnection)

    def drain(self) -> None:
        while True:
            try:
                item = self.q.get_nowait()
            except queue.Empty:
                return
            handler = self.handlers.get(item[0])
            if handler is not None:
                handler(*item[1:])


_threads: List[threading.Thread] = []


def start(fn: Callable[[], None], name: str = "tpt-qt-worker") -> threading.Thread:
    """Run fn on a daemon thread (the backend's jobs catch their own errors and report them on the queue)."""
    t = threading.Thread(target=fn, name=name, daemon=True)
    _threads[:] = [x for x in _threads if x.is_alive()]
    _threads.append(t)
    t.start()
    return t


def busy() -> bool:
    return any(t.is_alive() for t in _threads)


def wait(timeout: float = 15.0) -> None:
    """Wait (at most `timeout` seconds in all) for the helper threads started here to end (the tests, between
    tests: one test's work never runs on into the next)."""
    import time
    end = time.monotonic() + timeout
    for t in list(_threads):
        t.join(max(0.0, end - time.monotonic()))
