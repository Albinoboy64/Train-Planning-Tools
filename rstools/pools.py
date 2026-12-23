"""Process pools that can be stopped at once.

A `with ProcessPoolExecutor()` block waits for every queued job when it ends, even when the run was stopped (Stop /
Esc) or the window is closing, so the helpers would carry on comparing and saving. `stop_now` cancels the queued
jobs and ends the helper processes; a helper ended part-way leaves only its own temporary file (outputs are saved
to a temporary file and renamed when complete), never a half-written output. Pools in use are kept in a list so
the window can stop them all when it closes (`stop_all`)."""
from __future__ import annotations

import threading
import weakref
from contextlib import contextmanager, nullcontext

_LIVE: "weakref.WeakSet" = weakref.WeakSet()
_LOCK = threading.Lock()
_CLOSING = threading.Event()                         # set once the window is closing: no new work is started


def closing() -> bool:
    """Whether the window is closing (stop_all ran): a helper ended then was ended on purpose, not by a fault."""
    return _CLOSING.is_set()


def stop_now(pool, folder: str = "") -> None:
    """Cancel the pool's queued jobs and end its helper processes, without waiting for them. With `folder` (where they
    save), they are waited for (a moment: they were ended) and the temporary files they left there are removed."""
    lock = getattr(pool, "_shutdown_lock", None)      # submit() starts helpers holding it: wait, or one is missed
    with lock if lock is not None else nullcontext():
        procs = list((getattr(pool, "_processes", None) or {}).values())
    try:
        pool.shutdown(wait=False, cancel_futures=True)
    except Exception:
        pass
    for p in procs:
        try:
            p.terminate()
        except Exception:
            pass
    if folder:
        from rstools.fsutil import remove_temps_of
        for p in procs:
            try:
                p.join(2.0)
            except Exception:
                pass
        remove_temps_of(folder, [p.pid for p in procs if p.pid])


@contextmanager
def stoppable(pool, folder: str = ""):
    """Use a pool like `with pool:`, but a stop (Cancelled), an error or the window closing ends it at once;
    finishing normally waits for the jobs as usual. `folder`: see stop_now."""
    with _LOCK:
        _LIVE.add(pool)
    try:
        yield pool
    except BaseException:
        stop_now(pool, folder)
        raise
    else:
        pool.shutdown(wait=True)
    finally:
        with _LOCK:
            _LIVE.discard(pool)


def track(pool) -> None:
    """List a pool kept for a while (Live's placing helper) so closing the window ends it; stop_now ends it
    sooner."""
    with _LOCK:
        _LIVE.add(pool)


@contextmanager
def tracked(pool):
    """Only list the pool so closing the window ends it (stop_all); the caller shuts it down itself."""
    with _LOCK:
        _LIVE.add(pool)
    try:
        yield pool
    finally:
        with _LOCK:
            _LIVE.discard(pool)


def stop_all() -> None:
    """End every pool still running (the window is closing)."""
    _CLOSING.set()
    with _LOCK:
        pools = list(_LIVE)
    for pool in pools:
        stop_now(pool)
