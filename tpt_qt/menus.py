"""The main window's menus as plain data: each item's text, shortcut, what it does and whether it is greyed or
ticked. shell.py turns them into Qt menus; the tests read them as they are (a real menu is never opened from a test).

The items and shortcuts are the Tk window's, with Ctrl+M for the track map added; items for parts not in this
preview yet are greyed with NOT_YET as their tip."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence

from rstools.palette import MODES, TEXT_SIZES

NOT_YET = "Not in this preview yet"
TAB_NAMES = ("Stock Tools", "Stats Pack", "Timing Tools", "Live View")      # Saved settings' tabs, as in the Tk app


@dataclass
class Item:
    label: str = ""
    action: str = ""                   # what the window does (shell.MainWindow.do); '' for a heading or submenu
    data: object = None
    key: str = ""                      # a shortcut shown beside it (Qt's own text, e.g. 'Ctrl+,')
    enabled: bool = True
    checked: Optional[bool] = None     # a tick or radio mark (None: neither)
    tip: str = ""
    children: List["Item"] = field(default_factory=list)
    separator: bool = False


def sep() -> Item:
    return Item(separator=True)


LIST_ITEMS = (("Fleet data...", "Fleet data"), ("Depots...", "Depots"), ("Stabling locations...", "Stabling locations"),
              ("Corridors...", "Corridors"), ("Berthing locations...", "Berthing locations"),
              ("Berthing notes...", "Berthing notes"), ("Track map names...", "Track map names"), ("Rules...", "Rules"))
PAGES_HERE = {"General", "Updates", "File limits", "Fleet data", "Depots", "Stabling locations", "Corridors",
              "Berthing locations", "Berthing notes", "Track map names", "Rules"}


def settings_menu(theme: str, text_size: str) -> List[Item]:
    themes = [Item(label, "theme", key, checked=key == theme) for key, label in MODES.items()]
    sizes = [Item(label, "text_size", key, checked=key == text_size) for key, (label, _s) in TEXT_SIZES.items()]
    sizes += [sep(), Item("Larger", "text_step", 1, "Ctrl++"), Item("Smaller", "text_step", -1, "Ctrl+-"),
              Item("Back to normal", "text_step", 0, "Ctrl+0")]
    items = [Item("Settings...", "settings", "General", "Ctrl+,"), sep(),
             Item("Theme", children=themes), Item("Text size", children=sizes), sep()]
    for label, page in LIST_ITEMS:
        here = page in PAGES_HERE
        items.append(Item(label, "settings", page, enabled=here, tip="" if here else NOT_YET))
    items += [sep(), Item("Open settings folder", "settings_folder"),
              Item("Clear remembered inputs...", "clear_remembered")]
    return items


def saved_menu(saved: dict, tab: int, ready: Sequence[int] = (0,)) -> List[Item]:
    """Saved settings: the current tab's at the top (Load, Load and run, Replace, Rename..., Delete each), the other
    tabs' below; `ready`: the tabs this window has (the others' settings can be renamed or deleted, not loaded)."""
    from rstools import saved_settings as ss

    def one(key: str, name: str, ready: bool) -> Item:
        return Item(name, children=[Item("Load", "saved_load", key, enabled=ready),
                                    Item("Load and run", "saved_run", key, enabled=ready),
                                    Item("Replace with the current settings", "saved_replace", key, enabled=ready),
                                    Item("Rename...", "saved_rename", key), sep(), Item("Delete", "saved_delete", key)])
    here_ready = tab in ready
    items = [Item(f"Save {TAB_NAMES[tab]} settings as...", "saved_save", tab, enabled=here_ready), sep(),
             Item(f"{TAB_NAMES[tab]} (this tab)", enabled=False)]
    here = ss.listed(saved, tab)
    items += [one(k, n, here_ready) for k, n in here] or [Item("No saved settings", enabled=False)]
    items.append(sep())
    for other, name in enumerate(TAB_NAMES):
        if other == tab:
            continue
        listed = ss.listed(saved, other)
        kids = [one(k, n, other in ready) for k, n in listed] or [Item("No saved settings", enabled=False)]
        items.append(Item(name if listed else f"{name} (none saved)", children=kids))
    return items


def outputs_menu(recent: Sequence[str], exists: Callable[[str], bool] = os.path.exists) -> List[Item]:
    """Recent outputs, newest first: one moved or deleted is greyed; then the newest's folder and Clear list."""
    from rstools.recent_outputs import entries
    rows = entries(recent, exists)
    if not rows:
        return [Item("No outputs yet", enabled=False)]
    items = [Item(label if there else f"{label} (moved or deleted)", "open_output", path, enabled=there)
             for label, path, there in rows]
    newest = rows[0][1]
    items += [sep(), Item("Open the newest output's folder", "open_folder", os.path.dirname(newest),
                          enabled=os.path.isdir(os.path.dirname(newest))),
              Item("Clear list", "clear_outputs")]
    return items


def help_menu() -> List[Item]:
    from rstools.branding import APP_NAME
    return [Item("User guide", "guide", key="F1"), Item("Project page on GitHub", "project_page"),
            Item("Shortcuts and drag and drop", "shortcuts"), sep(),
            Item("Check for updates...", "updates"), sep(),
            Item("Error log...", "error_log"),
            Item("Measure drawing speed...", "measure", enabled=False, tip=NOT_YET),
            Item("Third-party software and licences", "licences"), Item(f"About {APP_NAME}", "about")]


# the window's shortcuts that are not on a menu: (keys, action, data)
SHORTCUTS = (("F5", "run", None), ("Ctrl+Return", "run", None), ("Escape", "stop", None),
             ("Ctrl+1", "tool", "stock"), ("Ctrl+M", "tool", "trackmap"), ("Ctrl+Tab", "next_tool", 1),
             ("Ctrl+Shift+Tab", "next_tool", -1), ("Ctrl+=", "text_step", 1), ("Ctrl++", "text_step", 1),
             ("Ctrl+-", "text_step", -1), ("Ctrl+0", "text_step", 0), ("F1", "guide", None),
             ("Ctrl+,", "settings", "General"))
