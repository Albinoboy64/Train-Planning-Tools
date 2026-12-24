"""File limits as Settings shows and saves them (no window code): which limits are sizes in MB, how a typed value
is read, and limits.json written with only the limits that differ from the built-in ones. Settings
(tpt_qt.settings_window) reads them from here."""
from __future__ import annotations

import os
from typing import Dict, Optional


def _is_mb(name: str) -> bool:
    return name.endswith("_BYTES") or name in ("ZIP_PART_LIMIT", "ZIP_TOTAL_LIMIT", "ZIP_RATIO_FROM")


def _show(value: int, mb: bool) -> str:
    if not mb:
        return str(value)
    v = value / (1024 * 1024)
    return str(int(v)) if v == int(v) else f"{v:.1f}"


COMMON_LIMITS = ("XML_MAX_BYTES", "VPT_MAX_BYTES", "PDF_MAX_BYTES", "PDF_MAX_PAGES", "XLS_MAX_BYTES",
                 "CSV_MAX_BYTES", "CIF_MAX_BYTES", "OFFICE_MAX_BYTES")


# the least a limit may be, where 1 would refuse every file (sizes: 1 MB, or the built-in limit where that is less)
LEAST_COUNTS = {"PDF_MAX_PAGES": 100, "ZIP_RATIO_LIMIT": 50, "ZIP_MAX_ENTRIES": 1000, "BERTH_NOTE_CHARS": 50,
                "PASTE_MAX_ROWS": 100}


def least(name: str) -> int:
    """The least a limit may be set to: one smaller would refuse ordinary files."""
    from rstools import limits
    return min(limits.MB, limits.DEFAULTS[name]) if _is_mb(name) else LEAST_COUNTS.get(name, 1)


def shown(name: str, value: int) -> str:
    """A limit in words: '512 MB', '20000'."""
    return f"{_show(value, True)} MB" if _is_mb(name) else str(value)


def refusal(name: str, text: str, now: int) -> str:
    """Why a limit typed is not taken ('' when it is), and that the one in use (`now`) stays."""
    from rstools import limits
    got = parse_limit(name, text)
    stays = f"so the limit stays {shown(name, now)}."
    if got is None:
        return f"{_limit_label(name)}: '{text.strip()}' is not a positive number, {stays}"
    if got < least(name):
        lowest = limits.size_text(least(name)) if _is_mb(name) else str(least(name))
        return f"{_limit_label(name)}: {text.strip()} is too small (the least is {lowest}), {stays}"
    return ""


def is_changed(name: str, value: int) -> bool:
    """A limit that is not as built in: always in view in Settings."""
    from rstools import limits
    return value != limits.DEFAULTS[name]


def _limit_label(name: str) -> str:
    from rstools import limits
    return limits.label(name)


def parse_limit(name: str, text: str) -> Optional[int]:
    """A limit as typed (MB for sizes) -> the whole number kept in limits.json; None if it is not a number of at
    least 1 (byte or page): 'inf', 'nan', '1e400', 0, a negative or a tiny value are refused, not saved as the
    default without a word."""
    import math
    try:
        v = float(str(text).strip().replace(",", ""))
    except ValueError:
        return None
    if not math.isfinite(v) or v <= 0:
        return None
    n = int(round(v * 1024 * 1024)) if _is_mb(name) else int(round(v))
    return n if n >= 1 else None


def save_limits(values: Dict[str, int]) -> bool:
    """limits.json with the limits that differ from the defaults (removed when none do)."""
    from rstools import limits
    from rstools.branding import settings_dir
    from rstools.fsutil import write_json
    path = os.path.join(settings_dir(), limits.FILE_NAME)
    changed = {k: int(v) for k, v in values.items() if k in limits.DEFAULTS and int(v) > 0
               and int(v) != limits.DEFAULTS[k]}
    if not changed:
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        except OSError:
            return False
        return True
    return write_json(path, changed)
