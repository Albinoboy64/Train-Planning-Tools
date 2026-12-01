"""Run native-code readers (PDFium) in a helper process, so a damaged or hostile file that makes the native code
crash ends the helper, never the app. Inside a helper process already (several files read at once) the reader
runs there directly."""
from __future__ import annotations

import multiprocessing
from contextlib import contextmanager
from typing import Callable, Iterator

TIMEOUT = 900                       # seconds: a whole Section 4 book takes well under a minute


class ReaderCrashed(OSError):       # an OSError, so callers report it as an unreadable file
    pass


def run(fn: Callable, *args, name: str = "the file"):
    """fn(*args) in a helper process (fn must be a module-level function and its result picklable). The reader's
    own errors are raised here as they are; a crash or hang of the helper becomes ReaderCrashed. If no helper
    can be started at all, fn runs here."""
    with helper(name) as call:
        return call(fn, *args)


@contextmanager
def helper(name: str = "the file") -> Iterator[Callable]:
    """One helper process for several calls in a row (a book read a few pages at a time, so its progress can be
    shown, without starting a process for each part): `with helper(name) as call: call(fn, *args) ...`. Each call
    is as run() describes; the helper ends with the block (killed if a call failed)."""
    if multiprocessing.parent_process() is not None:
        yield lambda fn, *args: fn(*args)
        return
    from concurrent.futures import ProcessPoolExecutor
    from concurrent.futures.process import BrokenProcessPool
    try:
        pool = ProcessPoolExecutor(max_workers=1, mp_context=multiprocessing.get_context("spawn"))
    except Exception:
        yield lambda fn, *args: fn(*args)
        return
    from . import pools

    def call(fn: Callable, *args):
        try:
            future = pool.submit(fn, *args)
        except RuntimeError:                          # stopped (window closing) before the read was submitted
            raise ReaderCrashed(f"The read of {name} was stopped.") from None
        try:
            return future.result(timeout=TIMEOUT)
        except BrokenProcessPool:
            raise ReaderCrashed(f"{name} made the PDF reader stop unexpectedly, so it could not be read. It may "
                                "be damaged: try saving or printing it to a new PDF.") from None
        except TimeoutError:
            raise ReaderCrashed(f"{name} took too long to read, so it was stopped.") from None

    ok = False
    try:
        with pools.tracked(pool):                     # closing the window ends the helper (pools.stop_all)
            yield call
        ok = True
    finally:
        if not ok:
            for proc in list((getattr(pool, "_processes", None) or {}).values()):   # None once shut down
                try:
                    proc.kill()
                except Exception:
                    pass
        pool.shutdown(wait=ok, cancel_futures=True)
