"""The main window's menus and shortcuts as plain data: each item's text, shortcut, what it does and whether it is
greyed or ticked. shell.py turns them into Qt menus and actions; the tests read them as they are (a real menu is
never opened from a test), and the Shortcuts window lists the same shortcuts."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Sequence, Tuple

from rstools.palette import MODES, TEXT_SIZES

TAB_NAMES = ("Stock Tools", "Stats Pack", "Timing Tools", "Side by side")      # Saved settings' tabs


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
              ("Berthing notes...", "Berthing notes"), ("Track map names...", "Track map names"),
              ("Section 4 rules...", "Section 4 rules"), ("Crew rules...", "Crew rules"))


def settings_menu(theme: str, text_size: str) -> List[Item]:
    themes = [Item(label, "theme", key, checked=key == theme) for key, label in MODES.items()]
    sizes = [Item(label, "text_size", key, checked=key == text_size) for key, (label, _s) in TEXT_SIZES.items()]
    sizes += [sep(), Item("Larger", "text_step", 1, "Ctrl++"), Item("Smaller", "text_step", -1, "Ctrl+-"),
              Item("Back to normal", "text_step", 0, "Ctrl+0")]
    items = [Item("Settings...", "settings", "General", "Ctrl+,"), sep(),
             Item("Theme", children=themes), Item("Text size", children=sizes), sep()]
    items += [Item(label, "settings", page) for label, page in LIST_ITEMS]
    items += [sep(), Item("Open settings folder", "settings_folder"),
              Item("Clear remembered inputs...", "clear_remembered")]
    return items


def saved_menu(saved: dict, tab: Optional[int], ready: Sequence[int] = (0,)) -> List[Item]:
    """Saved settings: the current tool's at the top (Load, Load and run, Replace, Rename..., Delete each), the other
    tools' below; `ready`: the tools whose page is open (the others' settings can be renamed or deleted, not loaded).
    tab None: a tool with no saved settings of its own (the track map), so every tool's are listed below."""
    from rstools import saved_settings as ss

    def one(key: str, name: str, ready: bool) -> Item:
        return Item(name, children=[Item("Load", "saved_load", key, enabled=ready),
                                    Item("Load and run", "saved_run", key, enabled=ready),
                                    Item("Replace with the current settings...", "saved_replace", key,
                                         enabled=ready),
                                    Item("Rename...", "saved_rename", key), sep(),
                                    Item("Delete...", "saved_delete", key)])
    items: List[Item] = []
    if tab is None:
        items.append(Item("This tool has no saved settings", enabled=False))
    else:
        here_ready = tab in ready
        items += [Item(f"Save {TAB_NAMES[tab]} settings as...", "saved_save", tab, enabled=here_ready), sep(),
                  Item(f"{TAB_NAMES[tab]} (shown now)", enabled=False)]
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
    send = Item("Send to my other PC...", "exchange_send")          # (the file exchange: rstools/exchange.py)
    if not rows:
        return [Item("No outputs yet", enabled=False), sep(), send]
    items = [Item(label if there else f"{label} (moved or deleted)", "open_output", path, enabled=there)
             for label, path, there in rows]
    newest = rows[0][1]
    items += [sep(), Item("Open the newest output's folder", "open_folder", os.path.dirname(newest),
                          enabled=os.path.isdir(os.path.dirname(newest))),
              Item("Clear list", "clear_outputs"), sep(), send]
    return items


def help_menu(new_data: bool = False, new_errors: int = 0) -> List[Item]:
    """The Help menu; `new_data` marks Data updates when a newer reference list is waiting, `new_errors` the error
    log's entries since it was last looked at."""
    from rstools.branding import APP_NAME
    return [Item("User guide...", "guide", key="F1"), Item("Shortcuts and drag and drop...", "shortcuts"),
            Item("Project page on GitHub", "project_page"), sep(),
            Item("Check for updates...", "updates"),
            Item("Data updates (newer data available)..." if new_data else "Data updates...", "data_updates"),
            Item(f"Error log ({new_errors} new)..." if new_errors else "Error log...", "error_log"),
            Item("Check this PC...", "check_pc"),
            sep(),
            Item("Third-party software and licences...", "licences"), Item(f"About {APP_NAME}", "about")]


# the window's shortcuts that are not on a menu: (keys, action, data, what it does, for the Shortcuts window)
SHORTCUTS: Tuple[Tuple[str, str, object, str], ...] = (
    ("F5", "run", None, "Run the task shown"),
    ("Ctrl+Return", "run", None, "Run the task shown"),
    ("Ctrl+Enter", "run", None, "Run the task shown"),       # (Enter on the number pad)
    ("Esc", "stop", None, "Stop the run"),
    ("Ctrl+O", "open_last", None, "Open the last output"),
    ("Ctrl+D", "details", None, "Show or hide the run's details"),
    ("Ctrl+T", "tool", "timetables", "Timetables"),
    ("Ctrl+1", "tool", "stock", "Stock Tools"),
    ("Ctrl+2", "tool", "stats", "Stats Pack"),
    ("Ctrl+3", "tool", "timing", "Timing Tools"),
    ("Ctrl+4", "tool", "live", "Side by side"),
    ("Ctrl+5", "tool", "trackmap", "Track map"),
    ("Ctrl+M", "tool", "trackmap", "Track map"),
    ("Ctrl+6", "tool", "editor", "Timetable editor"),
    ("Ctrl+Tab", "next_tool", 1, "Next tool"),
    ("Ctrl+Shift+Tab", "next_tool", -1, "Previous tool"),
    ("Ctrl+=", "text_step", 1, "Larger text"),
    ("Ctrl++", "text_step", 1, "Larger text"),
    ("Ctrl+-", "text_step", -1, "Smaller text"),
    ("Ctrl+0", "text_step", 0, "Text back to normal"),
    ("F1", "guide", None, "The user guide for the tool shown (in Settings, for the page shown)"),
    ("Ctrl+,", "settings", "General", "Settings"),
)


# the keys a tool's page sets up itself (only while it is shown), for the Shortcuts window; each page's own list of
# keys is checked against these (tests/test_qt_shell.py)
PAGE_SHORTCUTS: Tuple[Tuple[str, Tuple[Tuple[str, str], ...]], ...] = (
    ("Stock Tools, Stats Pack and Timing Tools", (("Alt+F", "The task's first file box"),
                                                  ("Alt+O", "The output folder"))),
    ("Side by side", (("F3 or Shift+F3", "The next or previous train"), ("Ctrl+F", "Find a train"),
                   ("Alt+F", "The task's first file box"), ("Space", "Confirm the train selected (in the list)"),
                   ("F11", "Full screen (pop-out window)"),
                   ("Ctrl+Shift+P", "Pop out the results, or bring them back"))),
    ("Track map", (("Space", "Play or pause"), ("Left or Right", "The previous or next time something happens"),
                   ("+ or -", "Zoom in or out"), ("Home", "Fit the location in view"),
                   ("Up, Down, Ctrl+Left, Ctrl+Right", "Move the map"), ("Ctrl+F", "Find a train or location"),
                   ("N", "Show or hide the network"), ("F9", "Show or hide the side panel"), ("F11", "Full screen"),
                   ("Esc", "Leave full screen, or stop picking a track"))),
    ("Timetable editor", (("Ctrl+F", "Find trains or diagrams"), ("Ctrl+Z", "Undo"), ("Ctrl+Y", "Redo"),
                          ("Ctrl+S", "Save a copy"),
                          ("Ctrl+C", "Copy the cells selected"), ("Ctrl+V", "Paste rows copied in Excel"),
                          ("Ctrl+D", "Fill the top cell down (in the table)"), ("Alt+F", "The file box"))),
    ("Settings lists", (("Ctrl+V", "Add rows copied in Excel"), ("Ctrl+Z", "Undo the paste"))),
)


def shortcut_rows() -> List[Tuple[str, str]]:
    """(keys, what they do) for the Shortcuts window: each action once, with every key that does it."""
    rows: List[Tuple[str, str]] = []
    for keys, _action, _data, what in SHORTCUTS:
        for i, (k, w) in enumerate(rows):
            if w == what:
                rows[i] = (f"{k} or {keys}", w)
                break
        else:
            rows.append((keys, what))
    return rows
