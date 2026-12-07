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
