"""The train describer's messages kept on this PC while Live is on (or `live-learn` runs), so the signalling can be
worked out again from them at any time (rstools.livefeed.solve) without the feed.

One file a day (UTC), gzipped, one line a message, tab-separated:
    time_ms  area  CA|CB|CC  from  to  headcode      (a berth step, cancel or interpose)
    time_ms  area  SF|SG|SH  address  data           (signalling)
Lines are added a minute's worth at a time, each as a gzip member of its own (a file of several members reads as one).
Files older than RECORD_DAYS are removed, and no more than LIVE_RECORDING_MAX_BYTES is kept a day."""
from __future__ import annotations

import gzip
import os
import re
import time
from typing import Dict, Iterable, Iterator, List, Optional, Tuple

from rstools import limits

RECORD_DAYS = 56                    # days of recordings kept (8 weeks, about 2.7 GB: the owner's choice, stage 8)
PREFIX, TAIL = "td-", ".txt.gz"
C_KINDS = ("CA", "CB", "CC")
S_KINDS = ("SF", "SG", "SH")
_PLAIN = re.compile(r"[^0-9A-Za-z*#]")      # (a field keeps letters and figures only: never a tab or line end)


def folder() -> str:
    from rstools.livefeed.model import store_dir
    return os.path.join(store_dir(), "td-recordings")


def _field(value) -> str:
    return _PLAIN.sub("", str(value or ""))[:12]


def line_of(kind: str, m: dict, when_ms: int) -> str:
    """A TD message as a recording's line ('' for one that is not recorded)."""
    area = _field(m.get("area_id")).upper()
    if not area:
        return ""
    if kind in C_KINDS:
        return f"{when_ms}\t{area}\t{kind}\t{_field(m.get('from'))}\t{_field(m.get('to'))}\t" \
               f"{_field(m.get('descr')).upper()}"
    if kind in S_KINDS:
        return f"{when_ms}\t{area}\t{kind}\t{_field(m.get('address')).upper()}\t{_field(m.get('data')).upper()}"
    return ""


_MUTEXES: Dict[str, int] = {}                   # a folder this process records in -> its Windows mutex


def _ours(where: str) -> bool:
    """Whether this process is the one that records in the folder: the first to ask, until it lets go (let_go, when
    Live is turned off) or ends. Two copies of
    the app with Live on hear the same messages, and each kept them (audit 5: the recording was doubled)."""
    import sys
    if sys.platform != "win32":
        return True
    key = os.path.normcase(os.path.abspath(where))
    if key in _MUTEXES:
        return True
    import ctypes
    import hashlib
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateMutexW.restype = ctypes.c_void_p
    k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    name = "Local\\TrainPlanningTools-td-" + hashlib.sha256(key.encode("utf-8", "replace")).hexdigest()[:24]
    handle = k32.CreateMutexW(None, 0, name)
    if not handle:
        return True                                     # (not known: recorded, as before)
    if ctypes.get_last_error() == 183:                  # ERROR_ALREADY_EXISTS: another copy has it
        k32.CloseHandle(handle)
        return False
    _MUTEXES[key] = handle                              # (held until let_go, or this process ends)
    return True


def let_go(where: Optional[str] = None) -> None:
    """Live is off here: another copy of the app may record in the folder from now on."""
    import sys
    handle = _MUTEXES.pop(os.path.normcase(os.path.abspath(where or folder())), None)
    if handle is not None and sys.platform == "win32":
        import ctypes
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        k32.CloseHandle(handle)


def append(lines: Iterable[str], where: Optional[str] = None, keep_days: int = RECORD_DAYS,
           now: Optional[float] = None) -> int:
    """Add lines to their days' files (by each line's time), and remove days older than `keep_days`; the number
    added."""
    where = where or folder()
    os.makedirs(where, exist_ok=True)
    if not _ours(where):
        return 0
    now = now if now is not None else time.time()
    cut = time.strftime("%Y-%m-%d", time.gmtime(max(0.0, now - keep_days * 86400.0)))
    by_day: Dict[str, List[str]] = {}
    for line in lines:
        ms = line.split("\t", 1)[0]
        if not ms.isdecimal():
            continue
        day = time.strftime("%Y-%m-%d", time.gmtime(int(ms) / 1000))
        if day >= cut:                                   # (a day already past keeping is not started again)
            by_day.setdefault(day, []).append(line)
    most = limits.get("LIVE_RECORDING_MAX_BYTES")
    added = 0
    for day, rows in sorted(by_day.items()):
        path = os.path.join(where, f"{PREFIX}{day}{TAIL}")
        if os.path.isfile(path) and os.path.getsize(path) >= most:
            continue
        with gzip.open(path, "ab", compresslevel=6) as fh:
            fh.write(("\n".join(rows) + "\n").encode("ascii", "replace"))
        added += len(rows)
    for name in os.listdir(where):
        if name.startswith(PREFIX) and name.endswith(TAIL) and name[len(PREFIX):len(PREFIX) + 10] < cut:
            try:
                os.remove(os.path.join(where, name))
            except OSError:
                pass
    return added


def files(where: Optional[str] = None) -> List[str]:
    """The recordings kept, oldest day first."""
    where = where or folder()
    if not os.path.isdir(where):
        return []
    return [os.path.join(where, n) for n in sorted(os.listdir(where)) if n.startswith(PREFIX) and n.endswith(TAIL)]


Message = Tuple[int, str, str, str, str, str]     # (time ms, area, kind, from or address, to or data, headcode)


def read(paths: Iterable[str], areas: Optional[Iterable[str]] = None) -> Iterator[Message]:
    """Every message in the recordings (in the areas given, or all), file by file; a damaged line, a damaged minute
    (a gzip member cut short by a crash, with later minutes appended after it) or the damaged end of a file is passed
    over, and what comes after it is still read."""
    wanted = {a.upper() for a in areas} if areas else None
    for path in paths:
        limits.check_size(path, "LIVE_RECORDING_MAX_BYTES", "train describer recording")
        try:
            with open(path, "rb") as fh:
                rest = b""
                for piece in _unpacked(fh):
                    if piece is None:                   # (a damaged member: its unfinished line is let go)
                        rest = b""
                        continue
                    rows = (rest + piece).split(b"\n")
                    rest = rows.pop()
                    yield from _messages(rows, wanted)
                yield from _messages([rest], wanted)    # (a last line with no line end, the file ending cleanly)
        except OSError:                         # (a file that cannot be read: what was read is kept)
            continue


def _messages(rows: List[bytes], wanted: Optional[set]) -> Iterator[Message]:
    for row in rows:
        parts = row.decode("ascii", "replace").rstrip("\r").split("\t")
        if len(parts) < 5 or not parts[0].isdecimal():
            continue
        if wanted is not None and parts[1] not in wanted:
            continue
        yield (int(parts[0]), parts[1], parts[2], parts[3], parts[4], parts[5] if len(parts) > 5 else "")


_MEMBER = b"\x1f\x8b\x08"                       # the start of a gzip member (deflate)


MEMBER_HELD = 64 * 1024 * 1024                  # unpacked bytes of one member held until it is known to be whole


def _unpacked(fh) -> Iterator[Optional[bytes]]:
    """A gzipped file's unpacked bytes, member by member, each given once it has been read to its end (its checksum
    right). Where a member is damaged or cut short, None, and the next member after its start is read on: Live
    appends a member a minute, so a crash part way through one must not hide the rest of the day. (A damaged
    member's bytes are not given: read on into the next member, they unpack to lines that look real.)"""
    import zlib
    pos = 0
    while True:
        fh.seek(pos)
        inflate = zlib.decompressobj(16 + zlib.MAX_WBITS)
        used, whole = 0, False
        held: List[bytes] = []
        size = 0
        try:
            while not whole:
                chunk = fh.read(1 << 16)
                if not chunk:
                    break
                out = inflate.decompress(chunk, 1 << 20)
                while True:
                    held.append(out)
                    size += len(out)
                    if size > MEMBER_HELD:              # (far more than one of Live's minutes: given as it comes)
                        yield b"".join(held)
                        held, size = [], 0
                    if not inflate.unconsumed_tail:
                        break
                    out = inflate.decompress(inflate.unconsumed_tail, 1 << 20)
                if inflate.eof:
                    used += len(chunk) - len(inflate.unused_data)
                    whole = True
                else:
                    used += len(chunk)
        except zlib.error:
            pass
        if whole:
            yield b"".join(held)
            pos += used
            fh.seek(pos)
            while True:                                 # (zero padding after a member, as gzip itself allows)
                b = fh.read(1)
                if b != b"\x00":
                    break
                pos += 1
            if not b:
                return
            continue
        yield None
        nxt = _find(fh, pos + 1, _MEMBER)
        if nxt < 0:
            return
        pos = nxt


def _find(fh, start: int, what: bytes) -> int:
    """Where `what` next comes in the file at or after `start` (-1 when it does not)."""
    fh.seek(start)
    tail, base = b"", start
    while True:
        chunk = fh.read(1 << 20)
        if not chunk:
            return -1
        data = tail + chunk
        at = data.find(what)
        if at >= 0:
            return base - len(tail) + at
        tail = data[-(len(what) - 1):]
        base += len(chunk)
