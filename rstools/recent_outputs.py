"""The outputs the app has saved lately, whichever tool saved them (the Recent outputs menu, and the jump list on the
app's taskbar button). Newest first, each once, at most KEEP. No window code."""
from __future__ import annotations

import os
from typing import Callable, List, Sequence, Tuple

KEEP = 12
PER_RUN = 6        # one run's outputs at most: a run saving many (20 station books) leaves other tools' outputs listed


def add(paths: Sequence[str], saved: Sequence[str], keep: int = KEEP, per_run: int = PER_RUN) -> List[str]:
    """`saved` with `paths` (one run's outputs, its first `per_run`) put first, each file once (whatever its letter
    case), at most `keep`."""
    out: List[str] = []
    seen = set()
    for group, most in (([str(p) for p in paths if p], per_run), ([str(p) for p in saved if p], keep)):
        taken = 0
        for p in group:
            key = os.path.normcase(os.path.abspath(p))
            if key not in seen and taken < most:
                seen.add(key)
                out.append(os.path.abspath(p))
                taken += 1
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
