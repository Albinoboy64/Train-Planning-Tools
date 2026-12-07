"""The planner's own Network Rail open data account, kept for Live: the email in plain text and the password protected
by Windows (DPAPI, CryptProtectData: only this Windows user on this PC can read it back), in livefeed.json in the
settings folder. Never written in plain text, put in an address, or logged. Also kept there: how many days of real
train times to keep (Settings > Live data)."""
from __future__ import annotations

import base64
import ctypes
import json
import os
import sys
from ctypes import wintypes
from typing import Optional, Tuple

FILE = "livefeed.json"
KEEP_DAYS = 90                      # days of real train times kept, unless Settings says otherwise
SIGN_UP = "https://publicdatafeeds.networkrail.co.uk/"


class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _crypt(data: bytes, protect: bool) -> bytes:
    if sys.platform != "win32":
        raise OSError("The account can only be kept protected on Windows.")
    crypt32, kernel32 = ctypes.WinDLL("crypt32"), ctypes.WinDLL("kernel32")
    buf = ctypes.create_string_buffer(data, len(data))
    src, out = _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), _Blob()
    fn = crypt32.CryptProtectData if protect else crypt32.CryptUnprotectData
    fn.argtypes = (ctypes.POINTER(_Blob), ctypes.c_wchar_p if protect else ctypes.c_void_p, ctypes.c_void_p,
                   ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(_Blob))
    fn.restype = wintypes.BOOL
    ok = fn(ctypes.byref(src), "Train Planning Tools" if protect else None, None, None, None, 1, ctypes.byref(out))
    if not ok:
        raise OSError("Windows could not " + ("protect" if protect else "read") + " the saved password.")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree.argtypes = (ctypes.c_void_p,)
        kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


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
        data["password"] = base64.b64encode(_crypt(password.encode("utf-8"), True)).decode("ascii") if password \
            else ""
    if keep_days is not None:
        data["keep_days"] = max(1, int(keep_days))
    write_json(where or path(), data)


def load(where: Optional[str] = None) -> Tuple[str, str]:
    """(email, password) as saved; ('', '') when none is (or the password cannot be read on this PC)."""
    data = _read(where)
    email, secret = str(data.get("email", "")), str(data.get("password", ""))
    if not email or not secret:
        return email, ""
    try:
        return email, _crypt(base64.b64decode(secret), False).decode("utf-8")
    except (OSError, ValueError):
        return email, ""


def keep_days(where: Optional[str] = None) -> int:
    try:
        return max(1, int(_read(where).get("keep_days", KEEP_DAYS)))
    except (TypeError, ValueError):
        return KEEP_DAYS


def forget(where: Optional[str] = None) -> None:
    """Remove the saved account (the days to keep stay)."""
    from rstools.fsutil import write_json
    data = _read(where)
    data.pop("email", None)
    data.pop("password", None)
    write_json(where or path(), data)
