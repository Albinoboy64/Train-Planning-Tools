"""The planner's own Network Rail open data account, kept for Live: the email in plain text and the password protected
by Windows (DPAPI, CryptProtectData: only this Windows user on this PC can read it back), in livefeed.json in the
settings folder. Never written in plain text, put in an address, or logged. Also kept there: how many days of real
train times to keep (Settings > Accounts and keys)."""
from __future__ import annotations

import os
import re
from typing import Optional, Tuple

FILE = "livefeed.json"
KEEP_DAYS = 90                      # days of real train times kept, unless Settings says otherwise
SIGN_UP = "https://publicdatafeeds.networkrail.co.uk/"
MARKETPLACE = "https://raildata.org.uk/"      # the Rail Data Marketplace (HSP and the Knowledgebase feeds)


def email_problem(text: str) -> str:
    """Why this is not an email address ('' when it is one, or blank: no account)."""
    text = (text or "").strip()
    if not text or re.fullmatch(r"[^@\s]+@[^@\s.]+(\.[^@\s.]+)+", text):
        return ""
    return f"'{text}' is not an email address. Type the one your Network Rail open data account uses."


def address_problem(name: str, text: str) -> str:
    """Why a feed's address cannot be used ('' when it can, or is blank)."""
    text = (text or "").strip()
    if not text or re.fullmatch(r"https://[^/\s.]+(\.[^/\s.]+)+(/\S*)?", text, re.I):
        return ""
    return f"The address for {name} must be a web address starting with https://. Copy it from the product's page."


def saved_text(email: str, password: bool) -> str:
    """What Settings says once the page is saved: what Live trains still needs when only half the account is given
    (someone who keeps only an HSP key has none, and is asked for nothing)."""
    if email and not password:
        return "Saved. Live trains also needs the account's password."
    if password and not email:
        return "Saved. Live trains also needs the account's email."
    return "Saved."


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
    from rstools.fsutil import read_json
    try:
        data = read_json(where or path(), "SETTINGS_CSV_MAX_BYTES", "Live trains settings file")
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save(email: str, password: Optional[str], keep_days: Optional[int] = None, where: Optional[str] = None) -> None:
    """Keep the account (`password` None keeps the one already saved) and the days of times to keep; OSError when
    it cannot be kept."""
    data = _read(where)
    data["email"] = (email or "").strip()
    if password is not None:
        data["password"] = _protect(password)
    if keep_days is not None:
        data["keep_days"] = max(1, int(keep_days))
    _write(where or path(), data)


def _write(where: str, data: dict) -> None:
    """Keep the settings; OSError when the settings folder cannot be written (the old file is kept)."""
    from rstools.fsutil import write_json
    if not write_json(where, data):
        raise OSError("the settings folder could not be written. Check it is not read-only, then save again.")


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
    """The SMART and CORPUS reference files chosen in Help > Data updates ('' for none)."""
    data = _read(where)
    return str(data.get("smart", "")), str(data.get("corpus", ""))


def set_files(smart: str, corpus: str, where: Optional[str] = None) -> None:
    data = _read(where)
    data["smart"], data["corpus"] = (smart or "").strip(), (corpus or "").strip()
    _write(where or path(), data)


def service_codes_file(where: Optional[str] = None) -> str:
    """Network Rail's train service codes file chosen in Help > Data updates ('' for the built-in list)."""
    return str(_read(where).get("service_codes", ""))


def set_service_codes_file(chosen: str, where: Optional[str] = None) -> None:
    data = _read(where)
    data["service_codes"] = (chosen or "").strip()
    _write(where or path(), data)


def save_hsp_key(key: str, where: Optional[str] = None) -> None:
    """Keep the planner's Rail Data Marketplace key for HSP (protected by Windows; '' removes it). OSError when it
    cannot be kept."""
    data = _read(where)
    key = (key or "").strip()
    if key:
        data["hsp_key"] = _protect(key)
    else:
        data.pop("hsp_key", None)
    _write(where or path(), data)


def hsp_key(where: Optional[str] = None) -> str:
    """The HSP key as saved; '' when none is (or it cannot be read on this PC)."""
    secret = str(_read(where).get("hsp_key", ""))
    if not secret.startswith("dpapi:"):
        return ""
    from rstools import updater
    return updater.unprotect(secret)


def save_kb(product: str, url: str, key: str, where: Optional[str] = None) -> None:
    """Keep the address of a National Rail Knowledgebase feed on the Rail Data Marketplace ('incidents', 'stations'
    or 'status': rstools.mapdata.kb.PRODUCTS) and the planner's key for it (protected by Windows; a key of '' leaves
    the saved one). OSError when they cannot be kept."""
    data = _read(where)
    data[f"{product}_url"] = (url or "").strip()
    if (key or "").strip():
        data[f"{product}_key"] = _protect(key.strip())
    _write(where or path(), data)


def kb_url(product: str, where: Optional[str] = None) -> str:
    return str(_read(where).get(f"{product}_url", ""))


def kb_key(product: str, where: Optional[str] = None) -> str:
    """A Knowledgebase feed's key as saved; '' when none is (or it cannot be read on this PC)."""
    secret = str(_read(where).get(f"{product}_key", ""))
    if not secret.startswith("dpapi:"):
        return ""
    from rstools import updater
    return updater.unprotect(secret)


KB_KEYS = ("incidents_key", "stations_key", "status_key")


def forget(where: Optional[str] = None) -> None:
    """Remove the saved account, HSP key and Knowledgebase keys (the days to keep stay); OSError when the settings
    folder cannot be written."""
    data = _read(where)
    for key in ("email", "password", "hsp_key") + KB_KEYS:
        data.pop(key, None)
    _write(where or path(), data)


def tested_text(state: str) -> str:
    """What Settings > Accounts and keys says after Test the account: the feed client's state ('Connected', 'Account
    refused: ...', any other state as it is), or with '' (no answer in time) that Network Rail did not answer."""
    if not state:
        return "Network Rail did not answer. Check the internet connection and try again."
    if state.startswith("Account refused"):
        return "Network Rail refused the account. Check the email and password above."
    if state == "Connected":
        return "Connected: the account works."
    return state
