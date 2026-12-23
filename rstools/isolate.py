"""Run native-code readers (PDFium) in a helper process, so a damaged or hostile file that makes the native code
crash ends the helper, never the app. Inside a helper process already (several files read at once) the reader
runs there directly."""
from __future__ import annotations

import multiprocessing
import os
import sys
from contextlib import contextmanager
from typing import Callable, Iterator, List, Optional, Sequence

TIMEOUT = 900                       # seconds: a whole Section 4 book takes well under a minute


class ReaderCrashed(OSError):       # an OSError, so callers report it as an unreadable file
    pass


def run(fn: Callable, *args, name: str = "the file"):
    """fn(*args) in a helper process (fn must be a module-level function and its result picklable). The reader's
    own errors are raised here as they are; a crash or hang of the helper becomes ReaderCrashed. If no helper
    can be started at all, fn runs here."""
    with helper(name) as call:
        return call(fn, *args)


def end_with_app() -> None:
    """In each helper process, as it starts: a thread that waits for the app's process and ends the helper when the
    app has gone (killed, or crashed). A helper left behind kept the app's files open, and the updater said another
    copy was open (audit 5). Closing the app ends its helpers itself (rstools.pools)."""
    parent = multiprocessing.parent_process()
    if parent is None:
        return
    import threading
    from multiprocessing.connection import wait

    def watch() -> None:
        try:
            wait([parent.sentinel])
        except OSError:
            return
        os._exit(1)
    threading.Thread(target=watch, name="tpt-app-watch", daemon=True).start()


def _below_normal() -> None:
    """In each helper process: end with the app, and run below normal priority, so a long read in the background (a
    book read on several cores) never makes the PC slow to use."""
    end_with_app()
    try:
        if sys.platform == "win32":
            import ctypes
            k32 = ctypes.WinDLL("kernel32")
            k32.GetCurrentProcess.restype = ctypes.c_void_p
            k32.SetPriorityClass.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
            k32.SetPriorityClass(k32.GetCurrentProcess(), 0x4000)      # BELOW_NORMAL_PRIORITY_CLASS
        else:
            os.nice(5)
    except (OSError, AttributeError):
        pass


class Helper:
    """Calls into the helper processes of a `with helper(...)` block (see helper)."""

    def __init__(self, name: str, pool=None):
        self.name, self._pool = name, pool

    def __call__(self, fn: Callable, *args):
        if self._pool is None:
            return fn(*args)
        return self._result(self._submit(fn, args))

    def all(self, fn: Callable, calls: Sequence[tuple], done: Optional[Callable[[int, object], None]] = None) -> list:
        """fn(*args) for each args in `calls`, spread over the helper processes; the results in the order asked,
        done(i, result) told as each one finishes (on this thread)."""
        if self._pool is None:
            out = []
            for i, args in enumerate(calls):
                out.append(fn(*args))
                if done is not None:
                    done(i, out[-1])
            return out
        from concurrent.futures import FIRST_COMPLETED, wait
        futures = {self._submit(fn, args): i for i, args in enumerate(calls)}
        results: List[object] = [None] * len(calls)
        pending = set(futures)
        while pending:                                # stopped when no call has finished for TIMEOUT (audit 2:
            finished, pending = wait(pending, timeout=TIMEOUT, return_when=FIRST_COMPLETED)   # not TIMEOUT x calls)
            if not finished:
                raise ReaderCrashed(f"{self.name} took too long to read, so it was stopped.")
            for future in sorted(finished, key=futures.__getitem__):
                i = futures[future]
                results[i] = self._result(future)
                if done is not None:
                    done(i, results[i])
        return results

    def _submit(self, fn: Callable, args: tuple):
        try:
            return self._pool.submit(fn, *args)
        except RuntimeError:                          # stopped (window closing) before the read was submitted
            raise ReaderCrashed(f"The read of {self.name} was stopped.") from None

    def _result(self, future):
        from concurrent.futures.process import BrokenProcessPool
        try:
            return future.result(timeout=TIMEOUT)
        except BrokenProcessPool:
            raise ReaderCrashed(f"{self.name} made the PDF reader stop unexpectedly, so it could not be read. It "
                                "may be damaged: try saving or printing it to a new PDF.") from None
        except TimeoutError:
            raise ReaderCrashed(f"{self.name} took too long to read, so it was stopped.") from None


@contextmanager
def helper(name: str = "the file", workers: int = 1) -> Iterator[Helper]:
    """Helper processes for several calls in a row (a book read a few pages at a time, so its progress can be
    shown, without starting a process for each part): `with helper(name) as call: call(fn, *args) ...`, or
    call.all(fn, [args, ...]) to spread calls over `workers` processes. Each call is as run() describes; the
    helpers run below normal priority and end with the block (killed if a call failed)."""
    if multiprocessing.parent_process() is not None:
        yield Helper(name)
        return
    from concurrent.futures import ProcessPoolExecutor
    try:
        pool = ProcessPoolExecutor(max_workers=max(1, workers), mp_context=multiprocessing.get_context("spawn"),
                                   initializer=_below_normal)
    except Exception:
        yield Helper(name)
        return
    from . import pools

    ok = False
    try:
        with pools.tracked(pool):                     # closing the window ends the helper (pools.stop_all)
            yield Helper(name, pool)
        ok = True
    finally:
        if ok:
            pool.shutdown(wait=True, cancel_futures=True)
        else:
            pools.stop_now(pool)                      # (never wait for a stuck helper: ended at once)
