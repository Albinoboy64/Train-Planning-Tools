"""Live's signalling shared by every copy of the app: what the bits of the train describer's signalling mean, and
where the signalling tables' track sections are, as learned on the owner's PC and by the project's weekly GitHub job.

Two copies are read, and the newer wins where both say something of a bit:

- built in (`BUILT_IN`): made from a Live data folder with `python -m rstools.livefeed.shared FOLDER`, which adds
  that folder's learned meanings, placed track sections and signalling tables to the file already shipped;
- the weekly file (`WEEKLY_URL`, the signalling-weekly release, made by packaging/signalling_weekly.py after hours
  of listening on GitHub), fetched by Live and kept in the Live data folder (`fetch_weekly`).

What a planner's own PC learns, and the tables they add, win over both (sclass.Signalling.known). The file holds
each bit's meaning ([kind, berth, level, fits, changes, sure]), each track section's berths ([[berth, fits, times
occupied, sure], ...]), each table's identity ('S(TW)103') and each area's berth steps ('0101>0103', the order
of its berths): no train describer message, no train, nothing of the planner's. Network Rail's signalling data
is used under its data feeds licence; the tables come from the Open Rail Data wiki under CC BY-SA 4.0 (both
credited in the notices)."""
from __future__ import annotations

import gzip
import json
import os
import time
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple

from rstools.plainerror import because
from rstools.livefeed.sclass import MOST_LINKS, BitKey, Learner, Meaning, _bit_key, table_meaning

HERE = os.path.dirname(os.path.abspath(__file__))
BUILT_IN = os.path.join(HERE, "signalling_shared.json.gz")
KEPT = "signalling-shared.json.gz"           # the weekly file, as fetched, in the Live data folder
WEEKLY_URL = ("https://github.com/Albinoboy64/Train-Planning-Tools/releases/download/signalling-weekly/"
              "signalling.json.gz")
WEEKLY_EVERY = 6 * 3600                      # seconds: the weekly file is looked for again after this
FILE_VERSION = 1
KINDS = ("signal", "track")

Section = Tuple[str, int, int, float]        # (berth, times a train was in it, times occupied, how sure)

# Table lines found wrong against the recorded feed, dropped whenever a shared file is read (the weekly file and
# copies already fetched still carry them), so Live learns those bits as it does any bit no table names. Victoria
# (VC), as the Open Rail Data wiki gives it: these eleven bits change with the trains, but never as the signal
# named does, nor as any signal near it (checked on the 10-11 Dec 2026 recordings, 5.0.18).
WITHDRAWN: Set[BitKey] = {("VC", 0xC3, b) for b in (0, 1, 4, 5, 6, 7)} | {("VC", 0xC4, b) for b in (5, 6, 7)} \
    | {("VC", 0xC5, b) for b in (5, 6)}


@dataclass
class Shared:
    made: str = ""                                                   # the day it was made (yyyy-mm-dd)
    meanings: Dict[BitKey, Meaning] = field(default_factory=dict)    # learned (signal or track of a berth)
    sections: Dict[BitKey, List[Section]] = field(default_factory=dict)
    tables: Dict[BitKey, Meaning] = field(default_factory=dict)      # (sclass.table_meaning of each identity)
    links: Dict[str, Set[Tuple[str, str]]] = field(default_factory=dict)    # area -> berth steps (from, to)

    def __bool__(self) -> bool:
        return bool(self.meanings or self.sections or self.tables or self.links)


def _name(key: BitKey) -> str:
    return f"{key[0]}:{key[1]:02X}:{key[2]}"


def _key(name: str) -> Optional[BitKey]:
    key = _bit_key(str(name))
    return key if key is not None and len(key[0]) == 2 and key[0].isalnum() else None


# ------------------------------------------------------------------------------------------- made and merged
def from_learned(learner: Learner, table: Dict[BitKey, Meaning], made: str = "") -> Shared:
    """What a Live data folder knows: its learned meanings (sclass.Learner.known), its tables' track sections placed
    (Learner.section_berths) and its tables."""
    out = Shared(made or time.strftime("%Y-%m-%d"))
    for key, m in learner.known().items():
        if m.kind in KINDS and key not in table:
            out.meanings[key] = Meaning(m.kind, m.berth, m.level, m.fits, m.changes, m.confidence)
    out.tables.update(table)
    out.sections = learner.section_places(table)
    out.links = {area: set(steps) for area, steps in learner.links.items() if steps}
    return out


def merged(old: Shared, new: Shared) -> Shared:
    """`old` with `new` laid over it: each table line as `new` has it, and each bit and section as `new` has it
    unless `old`'s answer rests on more (a few hours' listening must not undo what days of it found)."""
    out = Shared(max(old.made, new.made), dict(old.meanings), dict(old.sections), dict(old.tables),
                 {area: set(steps) for area, steps in old.links.items()})
    for key, m in new.meanings.items():
        was = out.meanings.get(key)
        if was is None or m.fits >= was.fits:
            out.meanings[key] = m
    for key, placed in new.sections.items():
        had = out.sections.get(key)
        if not had or placed[0][2] >= had[0][2]:
            out.sections[key] = placed
    out.tables.update(new.tables)
    for area, steps in new.links.items():
        here = out.links[area] = set(out.links.get(area, set()))
        for step in sorted(steps):
            if len(here) >= MOST_LINKS:
                break
            here.add(step)
    for key in new.tables:                   # (a bit a table now names is not a learned guess any more)
        out.meanings.pop(key, None)
    return out


# ------------------------------------------------------------------------------------------- the file
def as_data(got: Shared) -> dict:
    return {"version": FILE_VERSION, "made": got.made,
            "meanings": {_name(k): [m.kind, m.berth, m.level, m.fits, m.changes, m.confidence]
                         for k, m in sorted(got.meanings.items())},
            "sections": {_name(k): [list(s) for s in v] for k, v in sorted(got.sections.items())},
            "tables": {_name(k): m.name for k, m in sorted(got.tables.items())},
            "links": {area: sorted(f"{a}>{b}" for a, b in steps) for area, steps in sorted(got.links.items())}}


def from_data(data) -> Shared:
    """A shared file's contents, each line checked (one that is not as it should be is left out)."""
    out = Shared()
    if not isinstance(data, dict) or data.get("version") != FILE_VERSION:
        return out
    out.made = str(data.get("made", ""))[:10]
    for name, row in _items(data.get("meanings")):
        key = _key(name)
        if key is None or not isinstance(row, list) or len(row) != 6:
            continue
        kind, berth, level, fits, changes, sure = row
        if kind in KINDS and isinstance(berth, str) and berth and level in (0, 1) and isinstance(fits, int) and \
                isinstance(changes, int) and isinstance(sure, (int, float)) and 0 <= sure <= 1:
            out.meanings[key] = Meaning(kind, berth, level, fits, changes, float(sure))
    for name, rows in _items(data.get("sections")):
        key = _key(name)
        placed = [(r[0], r[1], r[2], float(r[3])) for r in rows if isinstance(r, list) and len(r) == 4
                  and isinstance(r[0], str) and r[0] and isinstance(r[1], int) and isinstance(r[2], int)
                  and isinstance(r[3], (int, float)) and 0 <= r[3] <= 1] if isinstance(rows, list) else []
        if key is not None and placed:
            out.sections[key] = placed[:2]
    for area, steps in _items(data.get("links")):
        if not (isinstance(area, str) and len(area) == 2 and area.isalnum() and isinstance(steps, list)):
            continue
        here = out.links.setdefault(area, set())
        for step in steps[:MOST_LINKS]:
            a, sep, b = str(step).partition(">")
            if sep and a and b and len(a) <= 8 and len(b) <= 8:
                here.add((a, b))
    for name, identity in _items(data.get("tables")):
        key = _key(name)
        if key is not None and key not in WITHDRAWN and isinstance(identity, str) and identity.strip():
            out.tables[key] = table_meaning(identity[:40])
    return out


def _items(got) -> list:
    return list(got.items()) if isinstance(got, dict) else []


def save(got: Shared, path: str = BUILT_IN) -> str:
    """Written gzipped with no time in it, so the same contents give the same file."""
    from rstools.fsutil import atomic_path
    text = json.dumps(as_data(got), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    with atomic_path(path) as tmp:
        with open(tmp, "wb") as raw, gzip.GzipFile("", "wb", fileobj=raw, mtime=0) as fh:
            fh.write(text.encode("ascii"))
    return path


def read(path: str) -> Shared:
    """A shared file (empty when there is none, or it cannot be read)."""
    if not os.path.isfile(path):
        return Shared()
    from rstools import limits
    import zlib
    from rstools.fsutil import loads_json, read_most
    most = limits.get("LIVE_SIGNALLING_MAX_BYTES")
    try:
        with gzip.open(path, "rb") as fh:
            body = read_most(fh, most)
        if len(body) > most:
            return Shared()
        return from_data(loads_json(body.decode("utf-8")))
    except (OSError, ValueError, EOFError, zlib.error):     # (audit 5: a damaged deflate block is a zlib.error)
        return Shared()


def kept_path() -> str:
    from rstools.livefeed.model import store_dir
    return os.path.join(store_dir(), KEPT)


def load() -> Shared:
    """The built-in file with the weekly one (as last fetched) over it where it is as new or newer."""
    built, weekly = read(BUILT_IN), read(kept_path())
    if not weekly:
        return built
    return merged(built, weekly) if weekly.made >= built.made else merged(weekly, built)


# ------------------------------------------------------------------------------------------- the weekly file
def fetch_weekly(url: str = WEEKLY_URL, where: str = "", now: Optional[float] = None) -> bool:
    """The weekly file fetched and kept in the Live data folder (`where`), unless it was fetched in the last
    WEEKLY_EVERY seconds; True when a new copy was kept. False when there is none yet (the job has not run: 404).
    Raises OSError when it cannot be fetched or is not a shared file. Nothing of the planner's is sent: a plain
    request for a public file."""
    import http.client
    import urllib.error
    import urllib.request              # (web code, loaded only when Live looks for the weekly file)
    from rstools import limits
    from rstools.fsutil import atomic_path, loads_json
    where = where or kept_path()
    now = time.time() if now is None else now
    if os.path.isfile(where) and now - os.path.getmtime(where) < WEEKLY_EVERY:
        return False
    most = limits.get("LIVE_SIGNALLING_MAX_BYTES")
    req = urllib.request.Request(url, headers={"User-Agent": "TrainPlanningTools-live"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            body = resp.read(most + 1)
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        if code == 404:
            return False
        raise OSError(f"the shared signalling could not be fetched (HTTP {code})") from None
    except (urllib.error.URLError, ValueError) as exc:
        raise OSError(f"the shared signalling could not be fetched ({because(exc)})") from None
    except http.client.HTTPException:            # (an answer cut off part way: IncompleteRead, not an OSError)
        raise OSError("the shared signalling could not be fetched (the answer was cut short)") from None
    if len(body) > most:
        raise OSError(f"the shared signalling file is {limits.over('LIVE_SIGNALLING_MAX_BYTES')}")
    import zlib
    try:
        unpack = zlib.decompressobj(16 + zlib.MAX_WBITS)         # never more than the limit, however far it unpacks
        unpacked = unpack.decompress(body, most + 1)
        if len(unpacked) > most or unpack.unconsumed_tail or not unpack.eof:
            raise ValueError
        if not from_data(loads_json(unpacked.decode("utf-8"))):
            raise ValueError
    except (OSError, ValueError, EOFError, zlib.error):
        raise OSError("the shared signalling file could not be read") from None
    os.makedirs(os.path.dirname(where), exist_ok=True)
    with atomic_path(where) as tmp, open(tmp, "xb") as fh:
        fh.write(body)
    return True


# ------------------------------------------------------------------------------------------- the maintenance command
def from_folder(folder: str) -> Shared:
    """A Live data folder's learned signalling, placed sections and tables. Where the folder has counted no track
    sections yet, they are counted from its recordings, as Live does when it starts (the recordings only read)."""
    from rstools.livefeed import learn, sclass
    learner = sclass.load(os.path.join(folder, "signalling-learned.json"))
    table = sclass.load_tables(os.path.join(folder, "signalling-tables"))
    counted = learn.sections_at_start(learner, table, folder=os.path.join(folder, "td-recordings"))
    if counted is not None:
        learner.occupied, learner.inside = counted.occupied, counted.inside
        learner.area_occupied, learner.area_inside = counted.area_occupied, counted.area_inside
    return from_learned(learner, table)


def add_folder(folder: str, out: str = BUILT_IN) -> Tuple[Shared, Shared]:
    """A Live data folder's learned signalling added to the built-in file: (what the folder gave, the file as
    written)."""
    given = from_folder(folder)
    written = merged(read(out), given)
    save(written, out)
    return given, written


def main(argv: Optional[List[str]] = None) -> int:
    import argparse
    ap = argparse.ArgumentParser(prog="python -m rstools.livefeed.shared",
                                 description="Add a Live trains data folder's learned signalling to the built-in file.")
    ap.add_argument("folder", help="a Live trains data folder (TrainPlanningTools-data/livefeed)")
    args = ap.parse_args(argv)
    if not os.path.isdir(args.folder):
        print(f"{args.folder} is not a folder.")
        return 2
    given, written = add_folder(args.folder)
    print(f"From the folder: {len(given.meanings)} learned bits, {len(given.sections)} track sections placed, "
          f"{len(given.tables)} table lines. The built-in file now has {len(written.meanings)}, "
          f"{len(written.sections)} and {len(written.tables)}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
