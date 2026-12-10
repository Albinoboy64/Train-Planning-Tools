"""Python's garbage collector held off while large shipped data is read, so a map stays smooth.

Reading the network's data makes hundreds of thousands of objects. Each time enough have been made, Python's
collector looks through every object there is, holding every thread meanwhile: 50 to 100 ms at a time while the
line speeds load, a visible jerk of the map drawn on the window's thread. held() turns the collector off for the
read; when the last read ends it is turned on again with what was read moved out of its sight (gc.freeze), so
later collections do not look through the shipped data either. Objects still free themselves as they always do
when nothing refers to them; only reference cycles made meanwhile wait, kept until the app ends."""
from __future__ import annotations

import gc
import threading
from contextlib import contextmanager
from typing import Iterator

_LOCK = threading.Lock()
_HELD = [0, False]                  # reads under way; whether the collector was on before the first


@contextmanager
def held() -> Iterator[None]:
    """No collection while the block runs (several threads may be in one at once: the collector is turned on again
    when the last ends, if it was on before the first)."""
    with _LOCK:
        if _HELD[0] == 0:
            _HELD[1] = gc.isenabled()
            gc.disable()
        _HELD[0] += 1
    try:
        yield
    finally:
        with _LOCK:
            _HELD[0] -= 1
            if _HELD[0] == 0 and _HELD[1]:
                gc.freeze()
                gc.enable()


__all__ = ["held"]
