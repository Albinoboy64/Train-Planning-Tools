"""Side by side checking progress: which trains have been ticked as confirmed, saved and loaded.

A confirmation is kept against the train's stable key together with a fingerprint of everything shown for it. If
a refresh changes what is shown (a file was corrected and saved), the tick is taken off and the train is marked
'changed since confirmed', so nothing confirmed can silently go out of date.

Progress is saved automatically (one file per comparison, in the app's data folder) and can also be saved to and
loaded from a file of the user's choosing, e.g. to hand a half-checked comparison to a colleague.
"""
from __future__ import annotations

import hashlib
import os
import time
from typing import Dict, Iterable, List, Optional, Set, Tuple

from rstools.timetable.reference import is_list

VERSION = 1
KEEP_DAYS = 365                     # a progress file saved automatically and untouched for this long is removed


def fingerprint(item) -> str:
    """A short fingerprint of the item's details (the cells of its table): it changes when a file is corrected,
    not when a view option is changed (checking header or timing differences, error checking on or off), which
    only changes how the same details are marked."""
    cells = tuple(tuple(r.cells) for r in item.rows)
    return "v2:" + hashlib.sha1(repr(cells).encode("utf-8", "replace"), usedforsecurity=False).hexdigest()[:16]


def comparison_id(mode: str, files: Dict[str, List[str]]) -> str:
    """The same comparison (mode and files, in any letter case) always gets the same id."""
    if mode == "print_tt" and is_list(files.get("a") or []):
        mode = "list_tt"                        # (a task of its own up to 5.0.47: its progress is found again)
    parts = [mode] + [f"{k}=" + "|".join(os.path.normcase(os.path.abspath(p)) for p in files[k])
                      for k in sorted(files)]
    return hashlib.sha1("\n".join(parts).encode("utf-8", "replace"), usedforsecurity=False).hexdigest()[:20]


def autosave_folder() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "live_progress")


def autosave_path(mode: str, files: Dict[str, List[str]]) -> str:
    return os.path.join(autosave_folder(), comparison_id(mode, files) + ".json")


def reconcile(confirmed: Dict[str, str], items: Iterable) -> Tuple[Dict[str, str], Set[str]]:
    """(confirmations still valid, keys whose item changed since it was confirmed). Items no longer in the
    comparison keep their confirmation (they may come back when a day or filter is changed)."""
    shown = {it.key: it for it in items}
    kept, changed = {}, set()
    for key, fp in confirmed.items():
        it = shown.get(key)
        if it is None:
            kept[key] = fp
            continue
        if fp == fingerprint(it):
            kept[key] = fp
        else:
            changed.add(key)
    return kept, changed


def save(path: str, mode: str, files: Dict[str, List[str]], confirmed: Dict[str, str], state: Optional[dict] = None,
         changed: Iterable[str] = ()) -> bool:
    """Write the progress file (atomically; the old file is kept if it cannot be written)."""
    from rstools.fsutil import write_json
    data = {"app": "Train Planning Tools", "kind": "live_progress", "version": VERSION,
            "saved": time.strftime("%Y-%m-%d %H:%M:%S"), "mode": mode, "files": files,
            "state": state or {}, "confirmed": dict(confirmed), "changed": sorted(changed)}
    return bool(write_json(path, data))


def saved_text(saved: str) -> str:
    """When a progress file was saved, as the window says it: '26/12/2026 at 14:03' (the file's own words when
    they are not the date and time this app writes)."""
    try:
        return time.strftime("%d/%m/%Y at %H:%M", time.strptime(saved, "%Y-%m-%d %H:%M:%S"))
    except (TypeError, ValueError):
        return str(saved)


def load(path: str) -> dict:
    """A progress file read back and checked: {'mode', 'files', 'state', 'confirmed', 'changed', 'saved'}.
    Raises ValueError for a file that is not Side by side progress."""
    from rstools import limits
    from rstools.fsutil import loads_json
    try:
        limits.check_size(path, "PROGRESS_MAX_BYTES", "progress file")
        with open(path, encoding="utf-8") as fh:
            data = loads_json(fh.read())         # (audit 5: JSON nested too deeply is a ValueError too)
    except limits.TooLargeError as exc:            # (its own words: how big, and the limit)
        raise ValueError(str(exc))
    except OSError as exc:                       # (in plain words: no Python wording in a message)
        raise ValueError(f"The progress file could not be read: {exc.strerror or 'it could not be opened'}.")
    except ValueError:
        raise ValueError("The progress file could not be read. Choose a progress file saved by Side by side.")
    if not isinstance(data, dict) or data.get("kind") != "live_progress":
        raise ValueError("This is not a Side by side progress file.")
    raw_files = data.get("files")
    files = ({str(k): [str(p) for p in v] for k, v in raw_files.items() if isinstance(v, list)}
             if isinstance(raw_files, dict) else {})
    raw_conf = data.get("confirmed")
    confirmed = {str(k): str(v) for k, v in raw_conf.items()} if isinstance(raw_conf, dict) else {}
    raw_changed = data.get("changed")
    changed = [k for k in raw_changed if isinstance(k, str)] if isinstance(raw_changed, list) else []
    state = data.get("state") if isinstance(data.get("state"), dict) else {}
    mode = data.get("mode")
    return {"mode": mode if isinstance(mode, str) else "", "files": files, "state": state, "confirmed": confirmed,
            "changed": changed, "saved": str(data.get("saved", ""))}


class Saver:
    """Writes progress files one at a time, in the order they were asked for, so an older save can never finish
    after (and win over) a newer one. close() waits for the saves still to be written."""

    def __init__(self):
        self._pool = None

    def save(self, *args, wait: bool = False):
        """save(*args) on the saver's own thread; wait: until it is written (returns save's result)."""
        from concurrent.futures import ThreadPoolExecutor
        if self._pool is None:
            self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="live-progress")
        job = self._pool.submit(save, *args)
        return job.result() if wait else job

    def close(self):
        if self._pool is not None:
            self._pool.shutdown(wait=True)
            self._pool = None


def load_auto(mode: str, files: Dict[str, List[str]]) -> Optional[dict]:
    """The progress saved automatically for this comparison, if any. Opening a comparison counts as using its file
    (it is touched), and progress files saved automatically for other comparisons that have gone unused for
    KEEP_DAYS are removed (`prune`); this comparison's file never is."""
    path = autosave_path(mode, files)
    prune(keep=path)
    if not os.path.exists(path):
        return None
    try:
        saved = load(path)
    except ValueError:
        return None
    try:
        os.utime(path)
    except OSError:
        pass
    return saved


def prune(keep: str = "", folder: Optional[str] = None, now: Optional[float] = None) -> int:
    """Remove the progress files saved automatically (one per comparison ever opened in Side by side) that have not
    been saved or opened for KEEP_DAYS; never `keep`, the comparison open now. The number removed."""
    folder = folder or autosave_folder()
    cut = (now if now is not None else time.time()) - KEEP_DAYS * 86400
    keep = os.path.normcase(os.path.abspath(keep)) if keep else ""
    removed = 0
    try:
        names = os.listdir(folder)
    except OSError:
        return 0
    for name in names:
        path = os.path.join(folder, name)
        if not name.lower().endswith(".json") or os.path.normcase(os.path.abspath(path)) == keep:
            continue
        try:
            if os.path.isfile(path) and os.path.getmtime(path) < cut:
                os.remove(path)
                removed += 1
        except OSError:
            continue
    return removed
