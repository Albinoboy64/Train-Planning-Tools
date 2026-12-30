"""Saving a changed copy of an Attune VPT export: only the fields asked for are changed, in place.

Every other byte stays as Attune wrote it: the records, their order, their widths and the line ends. The planner's own
file is only read; the copy is a new file, never over another."""
from __future__ import annotations

import os
from typing import Collection, Dict, List, Mapping, Optional, Tuple

from .vpt import HEADER


class VptWriteError(Exception):
    """A copy that could not be made, in words for the planner."""


# a record of the file: its kind, the path number it is under ('' for a train) and which it is there, from 1. The n-th
# train is ('01', '', n), and the k-th leg of the train on path 41 is ('04', '41', k), in the file's order
Key = Tuple[str, str, int]
LEAST = {"01": 48, "04": 27, "03": 10}          # the fewest fields of the records vpt's readers read
FREE = {"01": frozenset({13, 20, 22}), "04": frozenset({9, 10, 11, 12, 18, 22, 23, 24, 25})}    # numbers, any width


def save_records(src: str, dst: str, edits: Mapping[Key, Mapping[int, str]],
                 keep: Optional[Collection[int]] = None) -> int:
    """Copy the VPT at `src` to the new file `dst` with `edits` made: {record: {field: text}}. A text is padded with
    spaces to its field's width (Attune writes days, times and allowances as wide as they are); one too long for it,
    or holding a comma, a line end or a letter Latin-1 lacks, is refused. `keep`: only these trains (the n-th, from
    1) go in the copy, each with all its records. Returns the number of records changed."""
    from rstools import limits
    from rstools.fsutil import atomic_new_path, long_path
    name = os.path.basename(src)
    limits.check_size(long_path(src), "VPT_MAX_BYTES", "VPT export")
    with open(long_path(src), "rb") as fh:
        lines = fh.read().split(b"\n")
    if not lines[0].startswith(b"00," + HEADER.encode("ascii")):
        raise VptWriteError(f"'{name}' is not an Attune Voyager plan train export (.vpt).")
    left: Dict[Key, Mapping[int, str]] = {key: fields for key, fields in edits.items() if fields}
    seen: Dict[Tuple[str, str], int] = {}
    changed = 0
    for at, line in enumerate(lines):
        kind = line[:2].decode("latin-1")
        if kind not in LEAST or line[2:3] != b"," or line.count(b",") < LEAST[kind] - 1:
            continue
        under = "" if kind == "01" else line.split(b",", 2)[1].decode("latin-1")
        n = seen[(kind, under)] = seen.get((kind, under), 0) + 1
        fields = left.pop((kind, under, n), None)
        if not fields:
            continue
        end = b"\r" if line.endswith(b"\r") else b""
        cells = line.removesuffix(b"\r").split(b",")
        free = FREE.get(kind, frozenset())
        for i, text in fields.items():
            cells[i] = _field(text, 9 if i in free else len(cells[i]), 0 if i in free else len(cells[i]),
                              f"train {cells[1].decode('latin-1').strip()}" if kind == "01" else "a train's path")
        new = b",".join(cells) + end
        changed += new != line
        lines[at] = new
    if keep is not None:
        lines = _only(lines, keep)
    if left:
        raise VptWriteError(f"'{name}' has changed since it was read, so no copy was saved. Try again "
                            "with the file as it is now.")
    with atomic_new_path(dst) as tmp, open(tmp, "wb") as fh:
        fh.write(b"\n".join(lines))
    return changed


def _only(lines: List[bytes], keep: Collection[int]) -> List[bytes]:
    """The file's lines with the records of the trains not kept taken out: a train's own record, then all that follows
    it to the next, but for the path of a train kept."""
    def train(line: bytes) -> bool:
        return line.startswith(b"01,") and line.count(b",") >= LEAST["01"] - 1
    paths, n = set(), 0
    for line in lines:
        if train(line):
            n += 1
            if n in keep:
                paths.add(line.split(b",", 7)[6])
    out, n, here = [], 0, True
    for line in lines:
        if train(line):
            n += 1
            here = n in keep
        elif line.startswith((b"03,", b"04,")):
            if line.split(b",", 2)[1] not in paths:
                continue
            out.append(line)
            continue
        if here or not line.strip():                    # (the line end after the last record too)
            out.append(line)
    return out


def save_trains(src: str, dst: str, edits: Mapping[int, Mapping[int, str]]) -> int:
    """save_records for the trains alone: {n: {field: text}}, the n-th train as vpt._records counts them (from 1)."""
    return save_records(src, dst, {("01", "", n): fields for n, fields in edits.items()})


def _field(text: str, most: int, width: int, where: str) -> bytes:
    try:
        raw = text.encode("latin-1")
    except UnicodeEncodeError:
        raw = b","
    if len(raw) > most or any(c in raw for c in b",\r\n"):
        raise VptWriteError(f"'{text}' does not fit its field for {where}, so no copy was saved.")
    return raw.ljust(width)
