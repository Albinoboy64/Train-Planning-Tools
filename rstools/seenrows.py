"""Which of a list's built-in rows the user's copy has been given (Settings > Fleet data and Depots): kept beside the
copy (fleet_seen.json beside fleet.csv), so that a row the user removes stays removed and a row a new version brings
is still added. A copy with no such file (one kept by an earlier version, or put back from its backup) is given every
row it lacks, once. The track map's names keep theirs the same way (rstools.trackmap.mapnames)."""
from __future__ import annotations

import os
from typing import Iterable, List, Set

ENDING = "_seen.json"


def path_of(copy: str) -> str:
    """The file beside the user's copy of a list."""
    return os.path.splitext(copy)[0] + ENDING


def read(copy: str) -> Set[str]:
    """The built-in rows (their keys) the copy has been given; none when it is not known."""
    from rstools.fsutil import read_json
    try:
        data = read_json(path_of(copy))
    except (OSError, ValueError):
        return set()
    rows = data.get("rows") if isinstance(data, dict) else None
    return {k for k in rows if isinstance(k, str)} if isinstance(rows, list) else set()


def note(copy: str, keys: Iterable[str]) -> None:
    """The copy has every built-in row in `keys`, or had it until the user removed it."""
    from rstools.fsutil import write_json
    want: List[str] = sorted(set(keys))
    if read(copy) != set(want):
        write_json(path_of(copy), {"version": 1, "rows": want})
