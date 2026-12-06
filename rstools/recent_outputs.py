"""The outputs the app has saved lately, whichever tool saved them (the Recent outputs menu, and the jump list on the
app's taskbar button). Newest first, each once, at most KEEP. No window code."""
from __future__ import annotations

import os
from typing import Callable, List, Sequence, Tuple

KEEP = 12


def add(paths: Sequence[str], saved: Sequence[str], keep: int = KEEP) -> List[str]:
    """`saved` with `paths` (one run's outputs) put first, each file once (whatever its letter case), at most
    `keep`."""
    out: List[str] = []
    seen = set()
    for p in [str(p) for p in paths if p] + [str(p) for p in saved if p]:
        key = os.path.normcase(os.path.abspath(p))
        if key not in seen:
            seen.add(key)
            out.append(os.path.abspath(p))
    return out[:keep]


def entries(saved: Sequence[str], exists: Callable[[str], bool] = os.path.exists) -> List[Tuple[str, str, bool]]:
    """(label, path, still there) for each output: its file name, with its folder's name after it where two outputs
    share a name."""
    names = [os.path.basename(p) for p in saved]
    out = []
    for p, name in zip(saved, names):
        label = name
        if names.count(name) > 1:
            label += f" ({os.path.basename(os.path.dirname(p)) or os.path.dirname(p)})"
        out.append((label, p, bool(exists(p))))
    return out
