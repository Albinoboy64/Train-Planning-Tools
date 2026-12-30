"""Saving a changed copy of an Attune VPT export: only the fields asked for are changed, in place.

Every other byte stays as Attune wrote it: the records, their order, their widths and the line ends. The planner's own
file is only read; the copy is a new file, never over another."""
from __future__ import annotations

import os
from typing import Dict, Mapping

from .vpt import HEADER


class VptWriteError(Exception):
    """A copy that could not be made, in words for the planner."""


def save_trains(src: str, dst: str, edits: Mapping[int, Mapping[int, str]]) -> int:
    """Copy the VPT at `src` to the new file `dst` with `edits` made: {n: {field: text}}, the n-th train as
    vpt._records counts them (from 1). A text is padded with spaces to its field's width; one too long for it, or
    holding a comma, a line end or a letter Latin-1 lacks, is refused. Returns the number of trains changed."""
    from rstools import limits
    from rstools.fsutil import atomic_new_path, long_path
    name = os.path.basename(src)
    limits.check_size(long_path(src), "VPT_MAX_BYTES", "VPT export")
    with open(long_path(src), "rb") as fh:
        lines = fh.read().split(b"\n")
    if not lines[0].startswith(b"00," + HEADER.encode("ascii")):
        raise VptWriteError(f"'{name}' is not an Attune Voyager plan train export (.vpt).")
    left: Dict[int, Mapping[int, str]] = {n: fields for n, fields in edits.items() if fields}
    n = changed = 0
    for at, line in enumerate(lines):
        if not line.startswith(b"01,") or line.count(b",") < 47:        # (the trains vpt._records reads)
            continue
        n += 1
        fields = left.pop(n, None)
        if not fields:
            continue
        end = b"\r" if line.endswith(b"\r") else b""
        cells = line.removesuffix(b"\r").split(b",")
        for i, text in fields.items():
            cells[i] = _field(text, len(cells[i]), cells[1].decode("latin-1").strip())
        new = b",".join(cells) + end
        changed += new != line
        lines[at] = new
    if left:
        raise VptWriteError(f"'{name}' has changed since it was read, so no copy was saved. Run it again.")
    with atomic_new_path(dst) as tmp, open(tmp, "wb") as fh:
        fh.write(b"\n".join(lines))
    return changed


def _field(text: str, width: int, train: str) -> bytes:
    try:
        raw = text.encode("latin-1")
    except UnicodeEncodeError:
        raw = b","
    if len(raw) > width or any(c in raw for c in b",\r\n"):
        raise VptWriteError(f"'{text}' does not fit its field for train {train}, so no copy was saved.")
    return raw.ljust(width)
