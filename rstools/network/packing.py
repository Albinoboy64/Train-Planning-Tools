"""Smaller shipped network data: whole-metre numbers stored as steps from the one before (a line's points, a
stretch's distances), which pack about a third smaller in the zip. A file says it is stored so with "packed": 1;
one without it is read as it is."""
from __future__ import annotations

import math
from itertools import accumulate
from typing import List, Sequence

PACKED = 1


def steps(values: Sequence[float], stride: int = 1) -> List[int]:
    """Each value after the first `stride` as its step from the one `stride` before (stride 2: a flat list of
    east, north pairs), in whole numbers."""
    whole = [round(v) for v in values]
    return whole[:stride] + [whole[i] - whole[i - stride] for i in range(stride, len(whole))]


def unsteps(values: Sequence[int], stride: int = 1) -> List[int]:
    """The values `steps` stored."""
    if stride == 1:
        return list(accumulate(values))
    out = list(values)
    for k in range(stride):
        out[k::stride] = accumulate(values[k::stride])
    return out


_NUMBER_TYPES = {int, float}


def numbers(values: object) -> bool:
    """Whether a stored list holds only finite numbers (checked a list at a time: the files hold millions)."""
    if not isinstance(values, list) or not {type(v) for v in values} <= _NUMBER_TYPES:
        return False
    try:
        return math.isfinite(sum(values))           # (an infinity or NaN anywhere makes the sum one)
    except OverflowError:
        return False


def whole(values: object) -> bool:
    """Whether a stored list holds only whole numbers."""
    return isinstance(values, list) and {type(v) for v in values} <= {int}


def packed(data: object) -> bool:
    """Whether a shipped file's data is stored in steps."""
    return isinstance(data, dict) and data.get("packed") == PACKED
