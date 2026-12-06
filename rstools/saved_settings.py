"""Saved settings: each tab's settings saved by name (no window code), the same rules in the Tk and the Qt windows.

They are stored in Options.saved as {key: {"tab": index, "name": name, "state": {...}}}, the key "<tab>:<name>", so
each tab has its own names; a name is at most 60 characters, its spaces run together, and two names that differ only
in letter case are the same name."""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

NAME_LIMIT = 60


def clean_name(name: Optional[str]) -> str:
    """A name as typed, tidied: spaces run together and cut to NAME_LIMIT characters ('' when nothing was typed)."""
    return " ".join((name or "").split())[:NAME_LIMIT]


def key_for(tab: int, name: str) -> str:
    return f"{tab}:{name}"


def listed(saved: Dict[str, dict], tab: int) -> List[Tuple[str, str]]:
    """(key, name) of the settings saved for a tab, by name (A-Z, letter case ignored)."""
    out = []
    for key, entry in saved.items():
        if isinstance(entry, dict) and entry.get("tab", 0) == tab and isinstance(entry.get("state"), dict):
            out.append((key, entry.get("name") or key))
    return sorted(out, key=lambda kn: kn[1].casefold())


def clash(saved: Dict[str, dict], tab: int, name: str, leaving_out: str = "") -> str:
    """The key of another of the tab's saved settings with this name (letter case ignored), or ''."""
    return next((k for k, n in listed(saved, tab) if n.casefold() == name.casefold() and k != leaving_out), "")


def store(saved: Dict[str, dict], tab: int, name: str, state: dict) -> str:
    """Save state under name for the tab (replacing what had that key); its key."""
    key = key_for(tab, name)
    saved[key] = {"tab": tab, "name": name, "state": state}
    return key


def rename(saved: Dict[str, dict], key: str, new: str) -> str:
    """The saved settings at key renamed (the caller has checked clash()); the new key."""
    entry = saved.pop(key)
    new_key = key_for(entry.get("tab", 0), new)
    saved[new_key] = dict(entry, name=new)
    return new_key


def entry(saved: Dict[str, dict], key: str, tabs: int) -> Optional[Tuple[int, dict, str]]:
    """(tab, state, name) of the saved settings at key, or None when the entry is damaged or names no tab."""
    e = saved.get(key)
    if not isinstance(e, dict) or not isinstance(e.get("state"), dict):
        return None
    tab = e.get("tab", 0)
    if not isinstance(tab, int) or not 0 <= tab < tabs:
        return None
    return tab, e["state"], e.get("name") or key


def name_of(saved: Dict[str, dict], key: str) -> str:
    return (saved.get(key) or {}).get("name") or key
