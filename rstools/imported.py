"""A copy of every file brought into the app, kept in the data folder's 'Imported files' folder.

Each file dropped on the window or chosen with a Browse button is copied there (in the background), so the app's
remembered files and its track maps keep working when the original is moved, renamed or deleted: the app goes on
reading the original while it is there, and the kept copy once it is not (find). A file is copied again when the
original changes, over its earlier copy; a file already in the data folder, and one over IMPORT_KEEP_MAX_BYTES, is
not copied. The user may delete the folder (or any file in it) at any time: nothing else depends on it.

IMP-38: a copy not used for KEEP_DAYS (neither brought in again nor read in place of its original) is removed, and
the copies together are kept under IMPORT_TOTAL_MAX_BYTES, the least recently used removed first. Settings >
General can turn the copying off (ENABLED); copies already kept are still found.

The data folder is never on a network share (branding.settings_dir), so the copies stay on this PC."""
from __future__ import annotations

import os
import queue
import re
import shutil
import threading
from typing import Dict, Iterable, List, Optional, Tuple
from rstools.clock import DAY_SECONDS as DAY

FOLDER = "Imported files"
INDEX = "imported.json"          # original (full path, as Windows compares it) -> [copy's name, size, mtime_ns,
                                 # last used (seconds; missing in an index from 3.42.95 or before: when copied)]
FOLDER_FILES = 500               # files kept from one folder that was dropped or chosen (only those directly in it)
KEEP_DAYS = 180                  # a copy not used for this long is removed
ENABLED = True                   # Settings > General: keep a copy of each file brought in (set by the window)
READS = frozenset((".xlsx", ".xlsm", ".xltx", ".xltm", ".xlsb", ".xls", ".csv", ".xml", ".vpt", ".cif", ".mca",
                   ".txt", ".pdf", ".docx", ".docm", ".json"))   # a folder's files kept: only the kinds the app reads

_lock = threading.RLock()        # one copying at a time (the index is read and written under it)
_qlock = threading.Lock()        # the job queue and its worker: never held while copying, so the window never waits
_jobs: "queue.Queue[Tuple[List[str], str]]" = queue.Queue()
_worker: Optional[threading.Thread] = None


def folder() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), FOLDER)


def _key(path: str) -> str:
    return os.path.normcase(os.path.abspath(path))


def _inside(path: str, base: str) -> bool:
    try:
        return os.path.commonpath([_key(path), _key(base)]) == _key(base)
    except ValueError:                   # another drive
        return False


def _files(paths: Iterable[str]) -> List[str]:
    """The files among `paths`, a folder giving the files directly in it that the app could read (READS: a dropped
    Downloads folder does not copy its videos and installers)."""
    out: List[str] = []
    for p in paths:
        p = (p or "").strip().strip('"')
        if not p:
            continue
        if os.path.isdir(p):
            try:
                names = sorted(os.listdir(p))
            except OSError:
                continue
            out += [f for f in (os.path.join(p, n) for n in names)
                    if os.path.splitext(f)[1].lower() in READS and os.path.isfile(f)][:FOLDER_FILES]
        elif os.path.isfile(p):
            out.append(p)
    return out


def _read_index(where: str) -> Dict[str, List]:
    from rstools.fsutil import read_json
    try:
        data = read_json(os.path.join(where, INDEX))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict):
        return {}
    return {k: v[:4] for k, v in data.items() if isinstance(k, str) and isinstance(v, list) and len(v) in (3, 4)
            and isinstance(v[0], str) and os.path.basename(v[0]) == v[0] and v[0]}


def _used(where: str, entry: List) -> float:
    """When a copy was last used: its index entry's, else (an older index) when it was copied."""
    if len(entry) > 3 and isinstance(entry[3], (int, float)):
        return float(entry[3])
    try:
        return os.path.getmtime(os.path.join(where, entry[0]))
    except OSError:
        return 0.0


def _prune(where: str, index: Dict[str, List], keep: Iterable[str] = (), now: Optional[float] = None) -> bool:
    """Remove copies not used for KEEP_DAYS, then the least recently used until the copies fit under
    IMPORT_TOTAL_MAX_BYTES (never those in `keep`, just copied). Entries whose copy is gone are dropped. True when
    the index changed."""
    import time
    from rstools import limits
    now = time.time() if now is None else now
    keep = set(keep)
    changed = False
    sizes: Dict[str, int] = {}
    for key, entry in list(index.items()):
        try:
            sizes[key] = os.path.getsize(os.path.join(where, entry[0]))
        except OSError:
            del index[key]                                    # removed by the user: forgotten
            changed = True
    for key in sorted(index, key=lambda k: _used(where, index[k])):
        old = now - _used(where, index[key]) > KEEP_DAYS * DAY
        if key in keep or not (old or sum(sizes.values()) > limits.get("IMPORT_TOTAL_MAX_BYTES")):
            continue
        try:
            os.remove(os.path.join(where, index[key][0]))
        except OSError:
            continue                                          # (open elsewhere: tried again next time)
        del index[key]
        sizes.pop(key, None)
        changed = True
    return changed


def _stamp(path: str) -> Tuple[int, int]:
    st = os.stat(path)
    return st.st_size, st.st_mtime_ns


def keep_now(paths: Iterable[str], base: str = "") -> List[str]:
    """Copy these files (and the files directly in these folders) into the Imported files folder of the data folder
    `base` (default: the app's) now; the copies made or refreshed. A file that cannot be copied is left out (the
    app goes on with the original)."""
    import time
    from rstools import limits
    from rstools.branding import settings_dir
    from rstools.fsutil import unique_stem, write_json
    base = base or settings_dir()
    where = os.path.join(base, FOLDER)
    made: List[str] = []
    with _lock:
        todo = [p for p in _files(paths) if not _inside(p, base)]
        if not todo:
            return made
        try:
            os.makedirs(where, exist_ok=True)
        except OSError:
            return made
        from rstools.fsutil import remove_stale_temps
        remove_stale_temps(where)                    # half copies left by an app closed mid-copy, a day old
        index = _read_index(where)
        changed = False
        now = time.time()
        kept: List[str] = []
        for src in todo:
            try:
                size, mtime = _stamp(src)
                if size > limits.get("IMPORT_KEEP_MAX_BYTES"):
                    continue
                key = _key(src)
                had = index.get(key)
                if had and had[1:3] == [size, mtime] and os.path.isfile(os.path.join(where, had[0])):
                    kept.append(key)                            # unchanged since it was copied: used again
                    if now - _used(where, had) > DAY:
                        index[key] = had[:3] + [int(now)]
                        changed = True
                    continue
                if had:
                    name = had[0]                               # the earlier copy of this file is brought up to date
                else:
                    stem, ext = os.path.splitext(os.path.basename(src))
                    taken = {os.path.splitext(v[0])[0] for v in index.values()}
                    name = unique_stem(where, stem, (ext,), taken=taken) + ext
                dest = os.path.join(where, name)
                _copy(src, dest)
                index[key] = [name, size, mtime, int(now)]
                kept.append(key)
                made.append(dest)
                changed = True
            except OSError:
                continue
        changed = _prune(where, index, kept, now) or changed
        if changed:
            write_json(os.path.join(where, INDEX), index)
    return made


def _copy(src: str, dest: str) -> None:
    """Copy src to dest through a new, uniquely named file beside dest (removed if the copy fails; one left by an
    app closed mid-copy is removed a day later by keep_now)."""
    from rstools.fsutil import flush_to_disk, temp_path
    tmp = temp_path(dest)
    out = open(tmp, "xb")                           # a new file only (someone else's file there is never touched)
    try:
        with out, open(src, "rb") as fh:
            shutil.copyfileobj(fh, out, 1024 * 1024)
        flush_to_disk(tmp)                          # (whole on the disk before it takes the name)
        os.replace(tmp, dest)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def keep(paths: Iterable[str]) -> None:
    """Copy these files into the Imported files folder in the background (the window carries straight on)."""
    global _worker
    todo = [p for p in paths if isinstance(p, str) and p.strip()]
    if not todo or not ENABLED:
        return
    from rstools.branding import settings_dir
    base = settings_dir()                            # the data folder in use now, whenever the copy is made
    with _qlock:
        _jobs.put((todo, base))
        if _worker is None or not _worker.is_alive():
            _worker = threading.Thread(target=_work, name="keep-imported", daemon=True)
            _worker.start()


def _work() -> None:
    from rstools import errorlog
    while True:
        try:
            todo, base = _jobs.get(timeout=2)
        except queue.Empty:
            with _qlock:                             # (keep() puts a job and checks this thread under the lock)
                if _jobs.empty():
                    return
            continue
        try:
            keep_now(todo, base)
        except Exception as e:                      # never stops the app: the original is still used
            errorlog.write(f"Imported files: could not keep a copy ({e})")


def wait(timeout: float = 30) -> None:
    """Wait for the background copies to finish (tests, and before the app closes)."""
    worker = _worker
    if worker is not None:
        worker.join(timeout)


def find(path: str) -> str:
    """`path` while it exists, else its kept copy where there is one, else `path` unchanged."""
    if not path or os.path.exists(path):
        return path
    try:
        where = folder()
        had = _read_index(where).get(_key(path))         # (the index is replaced whole, never half written)
        if had:
            copy = os.path.join(where, had[0])
            if os.path.isfile(copy):
                _touch(where, _key(path))
                return copy
    except OSError:
        pass
    return path


def _touch(where: str, key: str) -> None:
    """A kept copy read in place of its original: used now (so it is not removed as unused)."""
    import time
    from rstools.fsutil import write_json
    with _lock:
        index = _read_index(where)
        had = index.get(key)
        if had and time.time() - _used(where, had) > DAY:
            index[key] = had[:3] + [int(time.time())]
            try:
                write_json(os.path.join(where, INDEX), index)
            except OSError:
                pass


_SEP = re.compile(r"(;\s*)")


def find_text(text: str) -> str:
    """find() for each file of a box's text ('a.pdf; b.pdf'), the separators kept."""
    if not text:
        return text
    parts = _SEP.split(text)
    return "".join(p if i % 2 else _requote(p) for i, p in enumerate(parts))


def _requote(part: str) -> str:
    bare = part.strip().strip('"')
    if not bare:
        return part
    got = find(bare)
    return part if got == bare else part.replace(bare, got)
