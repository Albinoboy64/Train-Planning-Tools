"""Settings' search (no window code): the pages whose name, or whose settings, hold the words typed. Settings
(tpt_qt.settings_window) lists what find() gives."""
from __future__ import annotations

import functools
import re
from typing import List

from rstools.run_texts import SETTINGS_PAGES

# the settings on each page as it names them, and words a planner may use instead (the lists' columns and the file
# limits are read from their own modules). tests/test_overhaul_look.py checks each page's labels against these.
WORDS = {
    "General": "Appearance Theme Follow Windows Light Dark High contrast colours Text size Small Normal Large Extra "
               "large font Outputs Save outputs to folder Downloads When a run finishes Open outputs when finished "
               "Show a notification when a run finishes in the background Files brought in Show full paths in the "
               "file boxes' lists Keep a copy of each file brought in (Imported files), so remembered files still "
               "open after the original is moved Clear remembered inputs recent files Backups Back up daily to Back "
               "up now Restore from a backup Undo the last restore Opening the app Add a "
               "desktop shortcut Start menu pin",
    "Updates": "Automatic checks Check for updates when the app starts Check for data updates when the app starts "
               "(about once a day) Check for updates now Data updates new version GitHub access token Save token",
    "Accounts and keys": "Network Rail open data account Email Password login Test the connection Sign up Keep real "
                         "times for days Running record Signalling tables Add tables Remove all tables Live trains "
                         "HSP key Rail Data Marketplace Knowledgebase keys Incidents Stations Service status address "
                         "File exchange with your other PC Repository This PC is Home Work GitHub key Passphrase My "
                         "employer's rules allow work files on the exchange Check now Delete fetched files Share "
                         "what Live trains learns, once a day Forget the account",
    "File limits": "Common limits More limits Show every limit Show fewer limits largest size MB too large refused",
    "Fleet data": "units classes seats",
    "Depots": "",
    "Stabling locations": "sidings yards",
    "Corridors": "routes service groups capacity",
    "Berthing locations": "Chart for SNGX TLGN Make from XML Open in Excel berth list Insert row Paste "
                          "rows Undo paste Move up Move down",
    "Berthing notes": "Chart for SNGX TLGN Timetable Location Text beside the name Notes, one per line Copy from "
                      "previous timetable Remove notes",
    "Track map names": "labels sidings roads",
    "Section 4 rules": "Built into the app Section 4 rule sets Add Section 4 rule set Use this set Remove Latest "
                       "rules Network Rail's operational rules page Timetable Planning Rules Engineering Access "
                       "Statement EAS TPR headways margins",
    "Crew rules": "Lists Read compendiums Read crew prints Open in Excel Open folder crew diagram compendium TRENT "
                  "relief points walking times taxi",
}


def _plain(text: str) -> str:
    """Words in small letters with no punctuation between them ('(depots...)' is found as 'depots')."""
    return " ".join(re.findall(r"\w+", text.casefold()))


@functools.lru_cache(maxsize=None)
def words(page: str) -> str:
    """Everything a page is found by."""
    from rstools import limits, list_pages
    own = [page, WORDS[page]]
    if page == "File limits":
        own += [limits.label(name) for name in limits.DEFAULTS]
    elif page == "Berthing locations":
        from rstools.berthing.sets import FIELDS
        own += FIELDS
    elif page in list_pages.LIST_PAGES:
        from rstools.table_rows import header, shown_heading
        spec = list_pages.page(page)
        own += ["Add row Paste rows Undo paste Remove rows Back to built-in Open in Excel", spec.text]
        own += [shown_heading(name) for name in header(spec.default)]
    return _plain(" ".join(own))


def find(text: str) -> List[str]:
    """The Settings pages every word typed is on: those with all of them in their name first, else in Settings'
    order. Nothing typed gives every page."""
    typed = _plain(text).split()
    if text.strip() and not typed:
        return []
    found = [page for page in SETTINGS_PAGES if all(word in words(page) for word in typed)]
    return sorted(found, key=lambda page: not all(word in page.casefold() for word in typed))
