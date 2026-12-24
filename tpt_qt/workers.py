"""Work on helper threads, its messages handed to the window without polling.

The backend's jobs (cwn_compare.stock_jobs and the rest) report through a queue: a StopQueue, whose stop() makes
the next progress message raise Cancelled in the worker. SignalQueue is one, and every put() also emits a queued
Qt signal, so the window reads the queue only when something is in it: an idle window uses no CPU.

run_job runs a task that only logs its steps, so it gets the same Stop."""
from __future__ import annotations

import queue
import threading
from typing import Callable, Dict, List

from PySide6.QtCore import QObject, Qt, Signal

from rstools.cancel import Cancelled, StopQueue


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
            self.ring()

    def ring(self):
        try:
            self.bell.rang.emit()              # queued to the window's thread (the bell lives there)
        except RuntimeError:
            pass                               # the window has gone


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
            if handler is not None and _owner_alive(handler):
                handler(*item[1:])


def _owner_alive(handler: Callable) -> bool:
    """False for a method of a window or widget that has been deleted (a message that arrives after its window
    closed: asking a deleted window anything can corrupt memory rather than raise)."""
    from shiboken6 import isValid
    owner = getattr(handler, "__self__", None)
    return not isinstance(owner, QObject) or isValid(owner)


_threads: List[threading.Thread] = []


def start(fn: Callable[[], None], name: str = "tpt-qt-worker") -> threading.Thread:
    """Run fn on a daemon thread (the backend's jobs catch their own errors and report them on the queue; a task
    stopped by the user ends here, quietly, its ('stopped',) already sent)."""
    def run() -> None:
        try:
            fn()
        except Cancelled:
            pass
        except Exception as exc:        # nothing else would see it: written to error.log
            from rstools import errorlog
            errorlog.write(f"{name}: " + "".join(errorlog._format(exc)))
    t = threading.Thread(target=run, name=name, daemon=True)
    _threads[:] = [x for x in _threads if x.is_alive()]
    _threads.append(t)
    t.start()
    return t


def run_job(q: StopQueue, key: str, fn: Callable[[Callable[[str], None]], object]) -> threading.Thread:
    """Run fn(log) on a helper thread, for a task that reports only the lines it logs (Make from XML, Add Section 4
    rule set, Find berthing locations). Each line reaches the window as ('progress', text); after q.stop() the next
    one ends the task between two steps (the window gets ('stopped',)). The result comes as (key, result, ''), or
    (key, None, message) on an error."""
    q.reset()

    def work() -> None:
        try:
            result = fn(lambda line: q.put(("progress", str(line))))
        except Exception as exc:          # shown by the window (Cancelled, a SystemExit, ends quietly)
            q.put((key, None, problem(exc, "A file could not be read")))
        else:
            q.put((key, result, ""))
    return start(work)


def own_words() -> tuple:
    """The errors whose words are written for the user (rstools.errors.own_words: the one list, shared with the
    tools' own rules)."""
    from rstools.errors import own_words as listed
    return listed()


def _domain_words(exc: BaseException) -> bool:
    """Whether the error's words are written for the user. A list that cannot be loaded is noted in the error log and
    the error described as an unexpected one: raised here, on a helper thread, it left the window waiting for ever."""
    try:
        return isinstance(exc, own_words())
    except Exception as broken:
        from rstools import errorlog
        errorlog.note_once("The list of the app's own errors", broken)
        return False


def problem(exc: BaseException, failed: str = "", own: tuple = ()) -> str:
    """The words to show for an error a helper thread caught. A domain error (or one of `own`) keeps its own words;
    a file that could not be read says so (`failed`: 'The delay file could not be read') with Windows' reason, never
    '[Errno 2] ...'; anything else is a file problem in plain words (a file open in Excel) or, unexpected, goes to
    the error log (errorlog.describe)."""
    from rstools import errorlog
    from rstools.errors import file_and_web_words        # (first: the whole list takes far longer to load)
    if isinstance(exc, file_and_web_words() + tuple(own)) or _domain_words(exc):
        return str(exc)
    if type(exc) is OSError and exc.errno is None and str(exc):
        return str(exc)              # (the app's own words: OSError("Network Rail refused the download..."))
    if failed and isinstance(exc, OSError) and (isinstance(exc, FileNotFoundError) or not errorlog.file_problem(exc)):
        # (file_problem's own words for a locked file or a full disk; its missing file is an output's folder)
        where = f"\n\n{exc.filename}" if exc.filename else ""
        return f"{failed}: {exc.strerror}.{where}" if exc.strerror else f"{failed}.{where}"
    return errorlog.describe(exc)


def busy() -> bool:
    return any(t.is_alive() for t in _threads)


def wait(timeout: float = 15.0) -> None:
    """Wait (at most `timeout` seconds in all) for the helper threads started here to end (the tests, between
    tests: one test's work never runs on into the next)."""
    import time
    end = time.monotonic() + timeout
    for t in list(_threads):
        t.join(max(0.0, end - time.monotonic()))
