"""Python's garbage collector held off while large shipped data is read, so a map stays smooth.

Reading the network's data makes hundreds of thousands of objects. Each time enough have been made, Python's
collector looks through every object there is, holding every thread meanwhile: 50 to 100 ms at a time while the
line speeds load, a visible jerk of the map drawn on the window's thread. held() turns the collector off for the
read; when the last read ends it is turned on again with what was read moved out of its sight (gc.freeze), so
later collections do not look through the shipped data either. Objects still free themselves as they always do
when nothing refers to them; only reference cycles made meanwhile wait, kept until the app ends.

A workbook read to be changed and saved is not kept: held(keep=False) only waits, and nothing is moved out of the
collector's sight while such a read is among those under way (its cells and sheets refer to each other, so they
would never be freed).

fewer() is for a tool's run: the collector looks less often while it goes (FEWER in place of Python's 2,000 new
objects), as a run makes millions of objects that are all still in use, and looking through them again and again
took a seventh of a CWN comparison (5.0.74: 31 s to 27 s on a full week, the files the same)."""
from __future__ import annotations

import gc
import threading
from contextlib import contextmanager
from typing import Iterator

_LOCK = threading.Lock()
_HELD = [0, False, False]           # reads under way; whether the collector was on before the first; whether what
#                                     was read is kept (every one of them shipped data)


@contextmanager
def held(keep: bool = True) -> Iterator[None]:
    """No collection while the block runs (several threads may be in one at once: the collector is turned on again
    when the last ends, if it was on before the first). keep=False: what is made is let go of later, as usual."""
    with _LOCK:
        if _HELD[0] == 0:
            _HELD[1:] = [gc.isenabled(), True]
            gc.disable()
        _HELD[2] = _HELD[2] and keep
        _HELD[0] += 1
    try:
        yield
    finally:
        with _LOCK:
            _HELD[0] -= 1
            if _HELD[0] == 0 and _HELD[1]:
                if _HELD[2]:
                    gc.freeze()
                gc.enable()


FEWER = (50_000, 20, 20)
_FEWER: list = [0, None]            # runs under way; the thresholds before the first


@contextmanager
def fewer() -> Iterator[None]:
    """The collector looks less often while the block runs (several runs may go at once: Python's own thresholds
    are put back when the last ends)."""
    with _LOCK:
        if _FEWER[0] == 0:
            _FEWER[1] = gc.get_threshold()
            gc.set_threshold(*FEWER)
        _FEWER[0] += 1
    try:
        yield
    finally:
        with _LOCK:
            _FEWER[0] -= 1
            if _FEWER[0] == 0:
                gc.set_threshold(*_FEWER[1])


__all__ = ["fewer", "held"]
