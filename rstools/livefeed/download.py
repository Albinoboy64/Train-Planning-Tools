"""Files fetched from Network Rail's open data platform with the planner's own account (authenticated HTTP GET):
the daily timetable (SCHEDULE) and the reference files (SMART, CORPUS). Written safely into the settings folder, the
size limited; the password goes only in the request's Authorization header to Network Rail, never in an address or a
log."""
from __future__ import annotations

import os
import time
import zlib
from typing import Callable, Optional

from rstools import limits

BASE = "https://publicdatafeeds.networkrail.co.uk/ntrod/"
SCHEDULE_URL = BASE + "CifFileAuthenticate?type=CIF_ALL_FULL_DAILY&day=toc-full"
REFERENCE_URL = BASE + "SupportingFileAuthenticate?type={kind}"
REFERENCE_KEPT = 7 * 86400          # seconds: SMART and CORPUS fetched again after a week
TIMEOUT = 120                       # seconds a read may wait (connecting takes at most hsp.CONNECT_TIMEOUT)
UNREACHABLE = "Network Rail could not be reached. Check this PC is online, then try again."


class GiveUp(OSError):
    """A failure every other fetch would meet too (Network Rail not reached, or the account refused), in plain
    words: the files still to fetch after it are not asked for."""


def store_dir() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "livefeed")


def in_words(exc: OSError) -> str:
    """A fetch that failed, in plain words: the fetch's own (a refusal, an answer cut short, too large), a file
    problem on this PC, else that Network Rail could not be reached (never '<urlopen error ...>')."""
    if exc.errno is None and str(exc) and not isinstance(exc, (TimeoutError, ConnectionError)):
        return str(exc)                         # (the app's own words: OSError("Network Rail refused..."))
    from rstools import errorlog
    return errorlog.file_problem(exc) or UNREACHABLE


def _open(req):
    """The answer to `req`, connecting within hsp.CONNECT_TIMEOUT (hsp's quick-connect opener), so a network that
    drops everything is found out, and Stop noticed, in seconds rather than minutes; then reading with TIMEOUT. A
    stand-in for urllib's urlopen (the tests') is used as it is."""
    import urllib.request
    opener = urllib.request.urlopen
    if getattr(opener, "__module__", "") == "urllib.request":
        from rstools.livefeed import hsp
        opener = hsp._quick_opener().open
    return opener(req, timeout=TIMEOUT)


def fetch(email: str, password: str, url: str, name: str, folder: Optional[str] = None, limit: str =
          "LIVE_SCHEDULE_MAX_BYTES", progress: Callable[[int], None] = lambda n: None,
          stop: Callable[[], bool] = lambda: False) -> str:
    """Download `url` with the account into `name` in the settings folder (written safely); the path. An OSError
    in plain words when it cannot be had (GiveUp when no other fetch would fare better)."""
    import base64
    import http.client
    import urllib.error
    import urllib.request              # (web code, loaded only when Live fetches a file)
    from rstools.fsutil import atomic_path
    folder = folder or store_dir()
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, name)
    token = base64.b64encode(f"{email}:{password}".encode("utf-8")).decode("ascii")
    req = urllib.request.Request(url, headers={"User-Agent": "TrainPlanningTools-live"})
    # (to Network Rail only: it answers with a redirect to the file's own store, which refuses a request that
    # carries a login as well as its own signed address, error 400)
    req.add_unredirected_header("Authorization", f"Basic {token}")
    most = limits.get(limit)
    try:
        opened = _open(req)
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        if code in (401, 403):
            raise GiveUp(f"Network Rail refused the download ({code}). Check the account in Settings > Accounts and "
                         "keys.") from None
        raise OSError(f"Network Rail did not answer (error {code}). Try again later.") from None
    except http.client.HTTPException:                   # (not an OSError: a garbled or missing answer)
        raise OSError("Network Rail's server did not answer properly. Try again later.") from None
    except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
        # (offline, no name lookup, refused or timed out connecting: '<urlopen error [Errno 11001] getaddrinfo
        # failed>' in urllib's words; the details go to the error log)
        from rstools import errorlog
        errorlog.note_once("Network Rail could not be reached", exc)
        raise GiveUp(UNREACHABLE) from None
    ends = _GzipEnds()
    with opened as resp:
        stated = _stated_length(resp)
        if stated is not None and stated > most:      # (refused at once, as the updater does: nothing downloaded)
            raise limits.TooLargeError(f"Network Rail's file is {limits.size_text(stated)}, larger than the File "
                                       f"limits allow ('{limits.label(limit)}' in Settings > File limits), so it "
                                       "was not downloaded.")
        with atomic_path(path) as tmp:
            got = _copy(resp, tmp, limit, ends, progress, stop)
            # (a connection closed early gives b"" with no error: a cut-short file must never take the real name,
            # or SMART and CORPUS would be kept, unreadable, for a week)
            if (stated is not None and got != stated) or not ends.whole():
                raise OSError(CUT_SHORT)
    return path


def _copy(resp, tmp: str, limit: str, ends: "_GzipEnds",
          progress: Callable[[int], None], stop: Callable[[], bool]) -> int:
    """The answer's body written to `tmp` (at most the File limit `limit`, each piece fed to `ends`); its bytes."""
    import http.client
    got, most = 0, limits.get(limit)
    with open(tmp, "wb") as out:
        while True:
            if stop():
                raise OSError("Stopped.")
            try:
                chunk = resp.read(1 << 20)
            except (http.client.HTTPException, ConnectionError, TimeoutError):
                raise OSError(CUT_SHORT) from None      # (a chunked answer cut off, IncompleteRead, or dropped)
            if not chunk:
                break
            got += len(chunk)
            if got > most:
                raise limits.TooLargeError(f"Network Rail's file is {limits.over(limit)}, so it was not kept.")
            out.write(chunk)
            ends.feed(chunk)
            progress(got)
    return got


CUT_SHORT = "Network Rail's download was cut short. Try again later."


def _stated_length(resp) -> Optional[int]:
    """The answer's Content-Length, when it gives one (None otherwise)."""
    try:
        text = resp.headers.get("Content-Length")
        return int(text) if text is not None and int(text) >= 0 else None
    except (AttributeError, TypeError, ValueError):
        return None


class _GzipEnds:
    """Fed a file's bytes in pieces: whether a gzipped file runs to the end of its last member (a file that is not
    gzipped passes). The unpacked bytes are thrown away a piece at a time, so it needs little memory."""

    def __init__(self) -> None:
        self.head = b""
        self.gzipped: Optional[bool] = None
        self.inflate: Optional["zlib._Decompress"] = None
        self.damaged = False

    def feed(self, data: bytes) -> None:
        if self.damaged:
            return
        if self.gzipped is None:
            self.head += data
            if len(self.head) < 2:
                return
            self.gzipped = self.head[:2] == b"\x1f\x8b"
            data, self.head = self.head, b""
        if not self.gzipped:
            return
        try:
            while data:
                if self.inflate is None:
                    data = data.lstrip(b"\x00")       # (zero padding after a member, as gzip itself allows)
                    if not data:
                        break
                    self.inflate = zlib.decompressobj(16 + zlib.MAX_WBITS)
                self.inflate.decompress(data, 1 << 22)
                while self.inflate.unconsumed_tail:
                    self.inflate.decompress(self.inflate.unconsumed_tail, 1 << 22)
                if self.inflate.eof:
                    data = self.inflate.unused_data       # (the next member, if any)
                    self.inflate = None
                else:
                    data = b""
        except zlib.error:
            self.damaged = True

    def whole(self) -> bool:
        return not self.damaged and not (self.gzipped and self.inflate is not None)


def readable_to_end(path: str) -> bool:
    """Whether a kept file can be read to its end (a gzipped one unpacks to the end of its last member)."""
    ends = _GzipEnds()
    try:
        with open(path, "rb") as fh:
            while chunk := fh.read(1 << 20):
                ends.feed(chunk)
    except OSError:
        return False
    return ends.whole()


def reference(email: str, password: str, kind: str, folder: Optional[str] = None,
              now: Optional[float] = None, stop: Callable[[], bool] = lambda: False) -> str:
    """Network Rail's SMART or CORPUS file, fetched with the account when there is none from the last week (or the
    kept one cannot be read to its end); the path."""
    folder = folder or store_dir()
    path = os.path.join(folder, f"{kind.lower()}.json.gz")
    if (os.path.isfile(path) and (now if now is not None else time.time()) - os.path.getmtime(path) < REFERENCE_KEPT
            and readable_to_end(path)):
        return path
    return fetch(email, password, REFERENCE_URL.format(kind=kind), f"{kind.lower()}.json.gz", folder,
                 "LIVE_REFERENCE_MAX_BYTES", stop=stop)
