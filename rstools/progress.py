"""How far a long read has gone, for a progress bar: the window's helper thread listens (listen), the work it calls
splits its time into parts (part), and the readers say what share of their file they have read (reading). Nothing
is told, and nothing costs anything, on a thread no one listens on: the command line and every other reader run as
they always did."""
from __future__ import annotations

import os
import threading
from contextlib import contextmanager
from typing import Any, Callable, Iterator, List, Optional

STEP = 0.01                         # the least change told (a bar a pixel or two wider)
_here = threading.local()           # this thread's listener: [tell, part's start, part's end, last told]


def _now() -> Optional[List[Any]]:
    return getattr(_here, "now", None)


@contextmanager
def listen(tell: Callable[[float], None]) -> Iterator[None]:
    """tell(share done, 0 to 1) as the work in the block goes on (on this thread; at most every STEP)."""
    before = _now()
    _here.now = [tell, 0.0, 1.0, -1.0]
    try:
        yield
    finally:
        _here.now = before


def tell(done: float) -> None:
    """This much of the work (or of the part under way) is done."""
    now = _now()
    if now is None:
        return
    share = now[1] + (now[2] - now[1]) * min(max(done, 0.0), 1.0)
    if share - now[3] >= STEP or (share >= 1.0 > now[3]):
        now[3] = share
        now[0](share)


@contextmanager
def part(start: float, end: float) -> Iterator[None]:
    """The block is this share of the work under way (start to end, 0 to 1); its end is told when it ends."""
    now = _now()
    if now is None:
        yield
        return
    outer = now[1], now[2]
    span = outer[1] - outer[0]
    now[1], now[2] = outer[0] + span * start, outer[0] + span * end
    try:
        yield
    finally:
        tell(1.0)
        now[1], now[2] = outer


class _Counted:
    """A file read through, telling the share of it read so far."""

    def __init__(self, fh, size: int) -> None:
        self.fh, self.size, self.seen = fh, max(size, 1), 0

    def read(self, n: int = -1) -> bytes:
        got = self.fh.read(n)
        self.seen += len(got)
        tell(self.seen / self.size)
        return got


@contextmanager
def reading() -> Iterator[Callable[[str], Any]]:
    """counted(path): what to read a file from, the path itself, or (while someone listens on this thread) the
    file opened, telling the share of it read as it goes; the files opened are closed when the block ends."""
    opened: List[Any] = []

    def counted(path: str) -> Any:
        if _now() is None:
            return path
        fh = open(path, "rb")
        opened.append(fh)
        return _Counted(fh, os.fstat(fh.fileno()).st_size)
    try:
        yield counted
    finally:
        for fh in opened:
            fh.close()


__all__ = ["listen", "part", "reading", "tell"]
