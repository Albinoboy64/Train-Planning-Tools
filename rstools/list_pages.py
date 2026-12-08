"""The settings lists edited in Settings (no window code): for each page, what it says, the user's copy of the list
and the built-in one, which columns hold numbers and how wide each starts. The window's list editors
(tpt_qt.settings_window) read them from here."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Sequence

from rstools.table_rows import Column, header


@dataclass
class ListPage:
    text: str
    user_copy: Callable[[], str]               # makes (or upgrades) the user's copy, returns its path
    default: str                               # the built-in file
    numbers: Sequence[str] = ()
    widths: Dict[str, int] = field(default_factory=dict)


def page(name: str) -> ListPage:
    """One of 'Fleet data', 'Depots', 'Stabling locations', 'Track map names', 'Corridors'."""
    if name == "Fleet data":
        from rstools.statspack import fleet
        return ListPage("Each unit type: its operator, seats, units and length. Used by the stats pack, unit reports, "
                        "capacity reports, berthing charts and station working books. GTR Brand (Southern, Gatwick "
                        "Express, Thameslink or Great Northern) colours its trains on the track map and route pane.",
                        fleet.ensure_user_copy, fleet.DEFAULT_CSV,
                        [c for c in fleet.COLUMNS if c not in fleet.TEXT_COLUMNS])
    if name == "Depots":
        from rstools.statspack import units
        return ListPage("The depots (TIPLOC, the depot each belongs to and its operator), for unit reports and charts. "
                        "The TIPLOC column holds the location as the XML gives it: a TIPLOC, or a name such as Hornsey "
                        "E.M.U.D. where the XML has no TIPLOC. Sidings, yards and stations where units stable are "
                        "under Stabling locations.", units.ensure_user_depots, units.DEFAULT_DEPOTS)
    if name == "Stabling locations":
        from rstools.statspack import stabling
        return ListPage("Where units stable overnight that is not a depot: sidings, yards and stations. These never "
                        "count as a depot, even when the name says 'Shed'. The TIPLOC column holds the location as the "
                        "XML gives it: a TIPLOC, or a name where the XML has none. A place found in a run's XML or "
                        "TRENT print that is in neither list is added here automatically (with the file and date it "
                        "was found in); change or remove rows as you like.", stabling.ensure_user_stabling,
                        stabling.DEFAULT_STABLING, widths={"Found": 200, "Location": 200})
    if name == "Track map names":
        from rstools.trackmap import mapnames
        return ListPage("What the track maps call a siding or road where the XML names it differently, such as "
                        "Streatham Hill Shed - UP SIDINGS. A row here replaces the app's own for the same location; "
                        "the user guide (F1) explains road numbers and how to put a road on a track.",
                        mapnames.ensure_user_names, mapnames.DEFAULT_NAMES,
                        widths={"XML location": 240, "Map label": 240, "Notes": 300})
    from rstools.statspack import seats
    return ListPage("The corridors and service groups of capacity reports: the stations on the route, the stations a "
                    "train must also call at or pass, and the fleets or headcodes it is limited to.",
                    seats.ensure_user_groups, seats.DEFAULT_GROUPS, ["Minimum route stations"],
                    {"Route stations": 300, "Name": 260})


LIST_PAGES = ("Fleet data", "Depots", "Stabling locations", "Corridors", "Track map names")


def columns(user_path: str, default_path: str, numbers: Sequence[str] = (),
            widths: Dict[str, int] | None = None) -> List[Column]:
    """The list's columns: the user's copy's, then any of the built-in file's it lacks. A copy whose headings share
    none of the built-in file's (a damaged file, read as text) gives the built-in file's alone."""
    built_in = header(default_path)
    names = header(user_path) or list(built_in)
    if built_in and not {n.casefold() for n in names} & {n.casefold() for n in built_in}:
        names = list(built_in)
    for n in built_in:
        if n not in names:
            names.append(n)
    return [Column(n, (widths or {}).get(n, max(80, min(260, 9 * len(n)))), n in numbers) for n in names]
