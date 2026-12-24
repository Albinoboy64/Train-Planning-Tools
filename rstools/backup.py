"""Daily backups of what the app has learned and been told (Settings > General > Backups): once a day while the app
is open, one zip in a folder the planner picks (for example in OneDrive), the last KEEP kept:

- the settings (settings.json and the other choices and lists in the data folder, the changes sheet's review
  notes, the berthing chart's notes and sets, the track maps' names and fixes, the rules);
- the signalling Live trains has learned, and the signalling tables added;
- the two-year running record (rstools/livefeed/runrecord.py) and what waits to join it;
- Side by side's saved progress.

Never copied: passwords, keys, tokens and passphrases (every value kept protected for the Windows login, and every
field named as one, is taken out of the copy), the file exchange's own set-up (it belongs to one PC), Live's raw
train movements and recordings (large, and kept only for days), files fetched again on their own (HSP's answers,
timetables, CORPUS, the weekly files), copies of input files, and the error log.

*Restore from a backup...* brings back all or chosen parts, on this PC or the other one; what it replaces is kept
beside it as NAME.before-restore first; the app is then closed and opened again, so it reads what was restored.
*Undo the last restore...* puts those files back (UNDO, in the data folder, lists what the last restore did)."""
from __future__ import annotations

import fnmatch
import json
import os
import re
import time
import zipfile
import zlib
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

KEEP = 7                            # backups kept in the folder
STEM = "Train Planning Tools backup"
NAME = re.compile(r"^Train Planning Tools backup (\d{4}-\d{2}-\d{2})\.zip$")
# the fields that hold a secret (rstools.livefeed.account, the exchange, settings.json); any value kept protected
# for the Windows login ("dpapi:...") is taken out too, whatever its field is called
SECRET_FIELDS = frozenset({"password", "passphrase", "token", "github_token", "learn_token", "hsp_key",
                           "incidents_key", "stations_key", "status_key"})
PARTS: Dict[str, Tuple[str, ...]] = {   # the parts, as Restore offers them, and the paths each holds (globs)
    "Settings and lists": ("*.json", "*.csv", "*.json.gz", "rules/*.json", "rules/*.json.gz",
                           "trackmaps/*.json", "trackmaps/*.json.gz", "live_progress/*.json"),
    "Learned signalling": ("livefeed/signalling-learned.json", "livefeed/signalling-tables/*.txt",
                           "livefeed/signalling-tables/*.csv"),
    "Running record": ("hsp-cache/running-*.json.gz", "hsp-cache/cancelled-*.jsonl"),
}
_PROTECTED = re.compile(rb"dpapi:[^\"']*")
UNDO = "last-restore.json"          # what the last restore replaced and added, for undoing it
KEPT = ".before-restore"            # the end of the name a replaced file is kept under
LEFT_OUT = ("exchange.json", "installed.txt", UNDO, "*.old", "*" + KEPT, "*.tmp*")


class BackupError(Exception):
    pass


learning_restored = False           # set once Learned signalling is restored: Live trains keeps its own no more


def _part_of(rel: str) -> str:
    """The part a path in the data folder belongs to ('' when it is not backed up)."""
    name = rel.rsplit("/", 1)[-1]
    if any(fnmatch.fnmatch(name, p) for p in LEFT_OUT):
        return ""
    for part, globs in PARTS.items():
        for g in globs:
            if fnmatch.fnmatch(rel, g) and ("/" in g or "/" not in rel):
                return part
    return ""


def files(data_dir: str) -> List[Tuple[str, str]]:
    """(path in the backup, file on this PC) of everything backed up from the data folder."""
    out: List[Tuple[str, str]] = []
    for root, dirs, names in os.walk(data_dir):
        dirs.sort()
        for name in sorted(names):
            full = os.path.join(root, name)
            rel = os.path.relpath(full, data_dir).replace(os.sep, "/")
            if _part_of(rel):
                out.append((rel, full))
    return out


def _secret(key: object, value: object) -> bool:
    return (isinstance(value, str) and value.startswith("dpapi:")) or str(key).lower() in SECRET_FIELDS


def without_secrets(data):
    """A JSON value with every protected value, and every password, passphrase, token or key field, taken out."""
    if isinstance(data, dict):
        return {k: without_secrets(v) for k, v in data.items() if not _secret(k, v)}
    if isinstance(data, list):
        return [without_secrets(v) for v in data]
    return data


def _most() -> int:
    """The largest backup (unpacked) made or restored: BACKUP_MAX_BYTES (rstools.limits)."""
    from rstools import limits
    return limits.get("BACKUP_MAX_BYTES")


def _bytes_of(rel: str, full: str) -> bytes:
    from rstools.fsutil import loads_json, read_most
    with open(full, "rb") as fh:
        raw = read_most(fh, _most())
    if rel.endswith(".json"):
        try:
            data = loads_json(raw.decode("utf-8-sig"))     # (a BOM, as Notepad may save one: else it went in whole)
        except (ValueError, UnicodeDecodeError):           # damaged, or in another encoding: kept as it is, less any
            return _PROTECTED.sub(b"", raw.replace(b"\0", b""))         # value protected for the Windows login
        return json.dumps(without_secrets(data), indent=1, ensure_ascii=False).encode("utf-8")
    return raw


def backups(folder: str) -> List[Tuple[str, str]]:
    """(day, path) of the backups in `folder`, newest first."""
    if not folder or not os.path.isdir(folder):
        return []
    got = [(m.group(1), os.path.join(folder, n)) for n in os.listdir(folder) if (m := NAME.match(n))]
    return sorted(got, reverse=True)


def shown_day(day: str) -> str:
    """'2026-12-23' (a backup's name) as the window shows a date: '23/12/2026'."""
    return "/".join(reversed(day.split("-")))


def last_text(folder: str) -> str:
    """'Last backup: 23/12/2026 at 14:05.' ('' when the folder holds none; no time when the file is of another
    day, as a copied one can be)."""
    got = backups(folder)
    if not got:
        return ""
    day, path = got[0]
    try:
        made = time.localtime(os.path.getmtime(path))
    except (OSError, ValueError, OverflowError):
        return f"Last backup: {shown_day(day)}."
    at = f" at {time.strftime('%H:%M', made)}" if time.strftime("%Y-%m-%d", made) == day else ""
    return f"Last backup: {shown_day(day)}{at}."


def due(folder: str, today: str = "") -> bool:
    today = today or time.strftime("%Y-%m-%d")
    return bool(folder) and not any(day == today for day, _p in backups(folder))


def make(folder: str, data_dir: str = "", today: str = "") -> str:
    """Today's backup made in `folder`, in place of one made earlier today (and those past the last KEEP removed): its
    path. Raises BackupError in plain words."""
    from rstools.branding import settings_dir
    from rstools.fsutil import atomic_path, is_network_path
    data_dir = data_dir or settings_dir()
    today = today or time.strftime("%Y-%m-%d")
    if not folder:
        raise BackupError("Choose a folder for the backups in Settings > General.")
    if not os.path.isdir(folder):
        raise BackupError(f"The backup folder {folder} could not be found: choose it again in Settings > General.")
    if is_network_path(folder):
        raise BackupError("Backups are not kept on a network drive: choose a folder on this PC (a OneDrive folder "
                          "is fine).")
    target = os.path.join(folder, f"{STEM} {today}.zip")
    total = 0
    try:
        with atomic_path(target) as tmp:
            with zipfile.ZipFile(tmp, "x", zipfile.ZIP_DEFLATED) as zf:
                for rel, full in files(data_dir):
                    data = _bytes_of(rel, full)
                    total += len(data)
                    if total > _most():
                        raise BackupError(f"The backup would be larger than {_most() // 1_000_000} MB, so it was "
                                          "not made.")
                    info = zipfile.ZipInfo(rel, time.localtime(os.path.getmtime(full))[:6])
                    info.compress_type = zipfile.ZIP_DEFLATED
                    zf.writestr(info, data)
    except OSError as exc:
        raise BackupError(f"The backup could not be saved in {folder} ({exc.strerror or exc}).") from None
    for _day, old in backups(folder)[KEEP:]:
        try:
            os.remove(old)
        except OSError:
            pass
    return target


# ------------------------------------------------------------------------------------------------- restoring
@dataclass
class Contents:
    path: str
    day: str
    parts: Dict[str, List[str]]          # part -> paths in the backup


def read(path: str) -> Contents:
    """What a backup holds, by part. Raises BackupError when it is not one of ours or is damaged."""
    from rstools.fsutil import UnsafeFileError, check_zip
    m = NAME.match(os.path.basename(path))
    try:
        with zipfile.ZipFile(path) as zf:
            check_zip(zf, most_bytes=_most(), what="backup")
            names = [i.filename for i in zf.infolist() if not i.is_dir()]
    except UnsafeFileError as exc:
        raise BackupError(str(exc)) from None
    except OSError as exc:
        raise BackupError(f"The backup could not be opened: {exc.strerror or 'it could not be read'}.") from None
    except (zipfile.BadZipFile, ValueError, NotImplementedError):     # (audit 5: a zip of a newer kind)
        raise BackupError("This file is not a backup that can be read. Choose a file named "
                          f"{STEM} [date].zip.") from None
    parts: Dict[str, List[str]] = {}
    for name in names:
        part = _part_of(name) if _safe(name) else ""
        if part:
            parts.setdefault(part, []).append(name)
    if not parts:
        raise BackupError("This file holds nothing a backup of Train Planning Tools holds.")
    return Contents(path, m.group(1) if m else "", parts)


def _safe(name: str) -> bool:
    """A path inside the data folder: no drive, no root, no '..'."""
    return not (name.startswith(("/", "\\")) or ":" in name or ".." in name.replace("\\", "/").split("/"))


def restore(got: Contents, parts: Sequence[str], data_dir: str = "",
            say: Callable[[str], None] = lambda t: None) -> int:
    """The chosen parts written back into the data folder (each file it replaces kept beside it as
    NAME.before-restore); how many files. Secrets stay as they are on this PC: a JSON file's protected values and
    secret fields are kept from this PC's own copy. A part of the backup that cannot be read (damaged) raises
    BackupError; what was already put back stays. What was done is noted for undo_restore, a part of it included."""
    from rstools.branding import settings_dir
    data_dir = data_dir or settings_dir()
    done = Restored(time.strftime("%Y-%m-%d"), [], [])
    try:
        _restore_parts(got, parts, data_dir, done)
    finally:
        if done.replaced or done.added:
            _note_restore(data_dir, done)
    count = len(done.replaced) + len(done.added)
    from rstools.naming import plural
    say(f"Restored {plural(count, 'file')}.")
    return count


def _restore_parts(got: Contents, parts: Sequence[str], data_dir: str, done: "Restored") -> None:
    """Each file of the parts put in place, noted in `done` as it goes."""
    global learning_restored
    from rstools.fsutil import atomic_path
    with zipfile.ZipFile(got.path) as zf:
        for part in parts:
            for name in got.parts.get(part, []):
                try:
                    data = zf.read(name)
                except (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError):     # (audit 5: method 99)
                    raise BackupError("Part of the backup is damaged, so it could not all be restored. Choose an "
                                      "earlier backup.") from None
                dest = os.path.join(data_dir, *name.split("/"))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                there = os.path.isfile(dest)
                if there:
                    data = _keep_secrets(name, data, dest)
                    os.replace(dest, dest + KEPT)
                    done.replaced.append(name)
                with atomic_path(dest) as tmp, open(tmp, "xb") as fh:
                    fh.write(data)
                if not there:
                    done.added.append(name)
                if part == "Learned signalling":
                    learning_restored = True
            if part == "Settings and lists":
                _forget_seen(got.parts.get(part, []), data_dir, done)


def _forget_seen(names: Sequence[str], data_dir: str, done: "Restored") -> None:
    """A list from a backup an earlier version made has no note of the built-in rows it was given (NAME_seen.json):
    this PC's own is taken out of use with it, so the rows added since are added to that list too."""
    from rstools.seenrows import ENDING
    for name in names:
        seen = name[:-len(".csv")] + ENDING
        here = os.path.join(data_dir, seen)
        if name.endswith(".csv") and "/" not in name and seen not in names and os.path.isfile(here):
            os.replace(here, here + KEPT)
            done.replaced.append(seen)


# ------------------------------------------------------------------------------------------------- undoing a restore
@dataclass
class Restored:
    on: str                              # the day of the restore (YYYY-MM-DD)
    replaced: List[str]                  # paths in the data folder whose own file is kept beside them (KEPT)
    added: List[str]                     # paths that had no file before


def _note_restore(data_dir: str, done: Restored) -> None:
    from rstools.fsutil import write_json
    write_json(os.path.join(data_dir, UNDO), {"on": done.on, "replaced": done.replaced, "added": done.added})


def last_restore(data_dir: str = "") -> Optional[Restored]:
    """What the last restore did and can still be undone; None when there is nothing to undo."""
    from rstools.branding import settings_dir
    from rstools.fsutil import read_json
    data_dir = data_dir or settings_dir()
    try:
        data = read_json(os.path.join(data_dir, UNDO), "SETTINGS_MAX_BYTES")
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict):
        return None

    def names(key: str, ending: str) -> List[str]:
        got = data.get(key)
        return [n for n in (got if isinstance(got, list) else []) if isinstance(n, str) and _safe(n) and _part_of(n)
                and os.path.isfile(os.path.join(data_dir, *n.split("/")) + ending)]
    on = str(data.get("on", ""))
    out = Restored(on if re.fullmatch(r"\d{4}-\d{2}-\d{2}", on) else "", names("replaced", KEPT), names("added", ""))
    return out if out.replaced or out.added else None


def undo_restore(data_dir: str = "") -> List[str]:
    """The last restore undone: each file it replaced put back, and each it added taken out of use; what was in their
    place is kept beside them as NAME.before-restore, so nothing is lost. The files changed. Raises BackupError in
    plain words when one cannot be moved; the rest can then be undone by asking again."""
    global learning_restored
    from rstools.branding import settings_dir
    from rstools.fsutil import temp_path
    data_dir = data_dir or settings_dir()
    left = last_restore(data_dir)
    done: List[str] = []
    try:
        for name in list(left.replaced) if left else []:
            dest = os.path.join(data_dir, *name.split("/"))
            aside = temp_path(dest)
            there = os.path.isfile(dest)
            if there:
                os.replace(dest, aside)
            try:
                os.replace(dest + KEPT, dest)
            except OSError:
                if there:
                    os.replace(aside, dest)
                raise
            if there:
                os.replace(aside, dest + KEPT)
            left.replaced.remove(name)                          # type: ignore[union-attr]
            done.append(name)
        for name in list(left.added) if left else []:
            dest = os.path.join(data_dir, *name.split("/"))
            os.replace(dest, dest + KEPT)
            left.added.remove(name)                             # type: ignore[union-attr]
            done.append(name)
    except OSError as exc:
        if left is not None:
            _note_restore(data_dir, left)
        raise BackupError(f"Not every file could be put back ({exc.strerror or 'a file could not be moved'}). Close "
                          "any program using the settings folder, then undo the restore again.") from None
    finally:
        if any(_part_of(name) == "Learned signalling" for name in done):
            learning_restored = True                            # (Live trains must not write over what came back)
    try:
        os.remove(os.path.join(data_dir, UNDO))
    except OSError:
        pass                                                    # (its files have gone: nothing left to undo)
    return done


def _keep_secrets(name: str, data: bytes, dest: str) -> bytes:
    """A restored JSON file with this PC's own protected values and secret fields put back in."""
    from rstools.fsutil import loads_json, read_json
    if not name.endswith(".json"):
        return data
    try:
        new = loads_json(data.decode("utf-8"))     # (nested too deeply: a ValueError, restored as it is)
        old = read_json(dest, "SETTINGS_MAX_BYTES")      # this PC's own file, under a limit
    except (OSError, ValueError, UnicodeDecodeError):
        return data
    if not (isinstance(new, dict) and isinstance(old, dict)):
        return data
    for k, v in old.items():
        if _secret(k, v):
            new[k] = v
            if k.endswith("_key"):                       # a key goes only to the address this PC has for it, never
                address = k[:-len("_key")] + "_url"      # to one a backup brings
                new.pop(address, None)
                if address in old:
                    new[address] = old[address]
    try:
        return json.dumps(new, indent=1, ensure_ascii=False).encode("utf-8")
    except (UnicodeEncodeError, RecursionError):     # (audit 5: text no real settings file holds, half a pair)
        raise BackupError("Part of the backup is damaged, so it could not all be restored. Choose an earlier "
                          "backup.") from None


def latest(folder: str) -> Optional[str]:
    got = backups(folder)
    return got[0][1] if got else None
