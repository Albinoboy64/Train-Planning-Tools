"""Files fetched from Network Rail's open data platform with the planner's own account (authenticated HTTP GET):
the daily timetable (SCHEDULE) and the reference files (SMART, CORPUS). Written safely into the settings folder, the
size limited; the password goes only in the request's Authorization header to Network Rail, never in an address or a
log."""
from __future__ import annotations

import os
import time
from typing import Callable, Optional

from rstools import limits

BASE = "https://publicdatafeeds.networkrail.co.uk/ntrod/"
SCHEDULE_URL = BASE + "CifFileAuthenticate?type=CIF_ALL_FULL_DAILY&day=toc-full"
REFERENCE_URL = BASE + "SupportingFileAuthenticate?type={kind}"
REFERENCE_KEPT = 7 * 86400          # seconds: SMART and CORPUS fetched again after a week


def store_dir() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "livefeed")


def fetch(email: str, password: str, url: str, name: str, folder: Optional[str] = None, limit: str =
          "LIVE_SCHEDULE_MAX_BYTES", progress: Callable[[int], None] = lambda n: None,
          stop: Callable[[], bool] = lambda: False) -> str:
    """Download `url` with the account into `name` in the settings folder (written safely); the path."""
    import base64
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
        opened = urllib.request.urlopen(req, timeout=120)
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        raise OSError(f"Network Rail refused the download ({code}). Check the account in Settings > Live data.") \
            from None
    got = 0
    with opened as resp, atomic_path(path) as tmp:
        with open(tmp, "wb") as out:
            while True:
                if stop():
                    raise OSError("Stopped.")
                chunk = resp.read(1 << 20)
                if not chunk:
                    break
                got += len(chunk)
                if got > most:
                    raise OSError("The file is larger than the File limits allow.")
                out.write(chunk)
                progress(got)
    return path


def reference(email: str, password: str, kind: str, folder: Optional[str] = None,
              now: Optional[float] = None, stop: Callable[[], bool] = lambda: False) -> str:
    """Network Rail's SMART or CORPUS file, fetched with the account when there is none from the last week; the
    path."""
    folder = folder or store_dir()
    path = os.path.join(folder, f"{kind.lower()}.json.gz")
    if os.path.isfile(path) and (now if now is not None else time.time()) - os.path.getmtime(path) < REFERENCE_KEPT:
        return path
    return fetch(email, password, REFERENCE_URL.format(kind=kind), f"{kind.lower()}.json.gz", folder,
                 "LIVE_REFERENCE_MAX_BYTES", stop=stop)
