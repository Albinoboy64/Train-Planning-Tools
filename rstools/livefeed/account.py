"""The planner's own Network Rail open data account, kept for Live: the email in plain text and the password protected
by Windows (DPAPI, CryptProtectData: only this Windows user on this PC can read it back), in livefeed.json in the
settings folder. Never written in plain text, put in an address, or logged. Also kept there: how many days of real
train times to keep (Settings > Live data)."""
from __future__ import annotations

import json
import os
from typing import Optional, Tuple

FILE = "livefeed.json"
KEEP_DAYS = 90                      # days of real train times kept, unless Settings says otherwise
SIGN_UP = "https://publicdatafeeds.networkrail.co.uk/"


def _protect(password: str) -> str:
    """The password as Windows keeps it for this user (rstools.updater's protection, the GitHub token's too)."""
    from rstools import updater
    kept = updater.protect(password)
    if kept and not kept.startswith("dpapi:"):
        raise OSError("The account can only be kept protected on Windows.")
    return kept


def path() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), FILE)


def _read(where: Optional[str] = None) -> dict:
    try:
        with open(where or path(), encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(email: str, password: Optional[str], keep_days: Optional[int] = None, where: Optional[str] = None) -> None:
    """Keep the account (`password` None keeps the one already saved) and the days of times to keep."""
    from rstools.fsutil import write_json
    data = _read(where)
    data["email"] = (email or "").strip()
    if password is not None:
        data["password"] = _protect(password)
    if keep_days is not None:
        data["keep_days"] = max(1, int(keep_days))
    write_json(where or path(), data)


def load(where: Optional[str] = None) -> Tuple[str, str]:
    """(email, password) as saved; ('', '') when none is (or the password cannot be read on this PC)."""
    data = _read(where)
    email, secret = str(data.get("email", "")), str(data.get("password", ""))
    if not email or not secret:
        return email, ""
    from rstools import updater
    return email, updater.unprotect(secret) if secret.startswith("dpapi:") else ""


def keep_days(where: Optional[str] = None) -> int:
    try:
        return max(1, int(_read(where).get("keep_days", KEEP_DAYS)))
    except (TypeError, ValueError):
        return KEEP_DAYS


def files(where: Optional[str] = None) -> Tuple[str, str]:
    """The SMART and CORPUS reference files chosen in Settings > Live data ('' for none)."""
    data = _read(where)
    return str(data.get("smart", "")), str(data.get("corpus", ""))


def set_files(smart: str, corpus: str, where: Optional[str] = None) -> None:
    from rstools.fsutil import write_json
    data = _read(where)
    data["smart"], data["corpus"] = (smart or "").strip(), (corpus or "").strip()
    write_json(where or path(), data)


def forget(where: Optional[str] = None) -> None:
    """Remove the saved account (the days to keep stay)."""
    from rstools.fsutil import write_json
    data = _read(where)
    data.pop("email", None)
    data.pop("password", None)
    write_json(where or path(), data)
