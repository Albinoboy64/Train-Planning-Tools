"""Stopping a long run from the window (Stop button or Esc).

Every task reports its progress and log lines to the window through a queue. StopQueue is that queue: once
stop() has been called, the next progress or log message a worker thread sends raises Cancelled there, so the
run ends between two steps. Outputs are written to a temporary file and only renamed when complete, so a
stopped run leaves nothing half-written: just before a finished output takes its name (rstools.fsutil), a run
stopped meanwhile ends there (before_save), and each output that did take its name is noted (saved). The window
then receives ('stopped',), or ('stopped', [the outputs saved before the stop]) when the run had saved some."""
from __future__ import annotations

import queue
import threading
from contextlib import contextmanager
from typing import Iterator

REPORTS = ("log", "prog", "progress", "status", "phase", "step")     # messages a worker sends while it works
MOST_NOTED = 500                    # outputs a queue remembers as saved since its run started (the last ones)
_run = threading.local()            # the StopQueue a worker thread reports to (known from its first message)


class Cancelled(SystemExit):
    """The run was stopped by the user. A SystemExit, so the workers' 'except Exception' error handlers let it
    through and the thread ends quietly."""

    def __init__(self):
        super().__init__("Stopped: nothing was saved.")


class StopQueue(queue.Queue):
    def __init__(self):
        super().__init__()
        self._stop = threading.Event()
        self.saved: list = []        # the outputs this run has saved (each path, as it took its name)

    def stop(self):
        """Ask the running task to stop at its next step."""
        self._stop.set()

    def reset(self):
        """A new run starts: forget an earlier stop and what the run before saved."""
        self._stop.clear()
        self.saved = []

    @property
    def stopping(self) -> bool:
        return self._stop.is_set()

    def put(self, item, block=True, timeout=None):
        if threading.current_thread() is not threading.main_thread():
            _run.queue = self
            if (self._stop.is_set() and isinstance(item, tuple) and item and item[0] in REPORTS
                    and not getattr(_run, "finishing", 0)):
                self._say_stopped()
        super().put(item, block, timeout)

    def put_anyway(self, item):
        """Put a message even while stopping (a run that says itself what it kept, such as a batch), still telling
        whoever waits for messages (ring)."""
        try:
            queue.Queue.put(self, item)
        finally:
            self.ring()

    def ring(self):
        """Tell whoever reads the queue that a message is in it (a window's queue rings its bell; here nothing)."""

    def _say_stopped(self):
        if not getattr(_run, "held", 0):             # (held: whoever holds it says so, once it has tidied up)
            self.put_anyway(("stopped", list(self.saved)) if self.saved else ("stopped",))
        raise Cancelled()


def reports_to(q: "StopQueue") -> None:
    """The worker thread this is called on reports to `q`, known from its start: a Stop that came before its first
    message is said too (the Timetables page was left at Stopping...)."""
    _run.queue = q


CHECK_EVERY = 2000                  # rows an output writer writes between two looks at Stop (check)


def check():
    """A long piece of work with no report to send (an output being written): a run stopped meanwhile ends here."""
    before_save()


def before_save():
    """Just before a finished output takes its name: a run stopped meanwhile ends here, so nothing is saved (as
    the window will say)."""
    q = getattr(_run, "queue", None)
    if (q is not None and q.stopping and not getattr(_run, "finishing", 0)
            and threading.current_thread() is not threading.main_thread()):
        q._say_stopped()


def stopping() -> bool:
    """Whether the run on this thread has been asked to stop (for a loop that ends itself, tidying up)."""
    q = getattr(_run, "queue", None)
    return bool(q is not None and q.stopping and threading.current_thread() is not threading.main_thread())


@contextmanager
def held() -> Iterator[None]:
    """A Stop inside still ends the work there (Cancelled), but the window is not told: the caller catches it, tidies
    up or writes down what was done, and then says so itself (check(), or its own result)."""
    before = getattr(_run, "held", 0)
    _run.held = before + 1
    try:
        yield
    finally:
        _run.held = before


@contextmanager
def finishing() -> Iterator[None]:
    """Work that must finish once it has begun (a CWN's change report, once the CWN is saved): a Stop meanwhile does
    not end it on this thread, and the run goes on to say what it made."""
    before = getattr(_run, "finishing", 0)
    _run.finishing = before + 1
    try:
        yield
    finally:
        _run.finishing = before


def saved(path: str):
    """An output has taken its name: a stop from now on says it was saved. Outputs only: never a settings or data
    file, which the planner did not ask for and Open must not open."""
    q = getattr(_run, "queue", None)
    if q is not None and threading.current_thread() is not threading.main_thread():
        q.saved = (q.saved + [path])[-MOST_NOTED:]
