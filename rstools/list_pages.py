"""The settings lists edited in Settings (no window code): for each page, what it says, the user's copy of the list
and the built-in one, which columns hold numbers and how wide each starts. The window's list editors
(tpt_qt.settings_window) read them from here."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Sequence

from rstools import table_rows
from rstools.table_rows import Column, Rows, header


@dataclass
class ListPage:
    text: str
    user_copy: Callable[[], str]               # makes (or upgrades) the user's copy, returns its path
    default: str                               # the built-in file
    numbers: Sequence[str] = ()
    widths: Dict[str, int] = field(default_factory=dict)
    keys: Sequence[str] = ()                   # what a row is for: never blank, and one row for each
    needed: Sequence[str] = ()                 # other columns a row is of no use without
    decimals: Sequence[str] = ()               # the number columns that may have decimals
    stays_empty: bool = False                  # saved with no rows it stays so (else the built-in list is used)


def page(name: str) -> ListPage:
    """One of 'Fleet data', 'Depots', 'Stabling locations', 'Track map names', 'Corridors'."""
    if name == "Fleet data":
        from rstools.statspack import fleet
        return ListPage("Each unit type: its operator, seats, units and length. Used by the stats pack, unit reports, "
                        "capacity reports, berthing charts and station working books. GTR Brand (Southern, Gatwick "
                        "Express, Thameslink or Great Northern) colours its trains on the track map and route pane.",
                        fleet.ensure_user_copy, fleet.DEFAULT_CSV,
                        [c for c in fleet.COLUMNS if c not in fleet.TEXT_COLUMNS], keys=["Class Name"],
                        decimals=["Unit Length (metres)"])
    if name == "Depots":
        from rstools.statspack import units
        return ListPage("The depots (TIPLOC, the depot each belongs to and its operator), for unit reports and charts. "
                        "The TIPLOC column holds the location as the XML gives it: a TIPLOC, or a name such as Hornsey "
                        "E.M.U.D. where the XML has no TIPLOC. Sidings, yards and stations where units stable are "
                        "under Stabling locations.", units.ensure_user_depots, units.DEFAULT_DEPOTS,
                        keys=["TIPLOC"])
    if name == "Stabling locations":
        from rstools.statspack import stabling
        return ListPage("Where units stable overnight that is not a depot: sidings, yards and stations. These never "
                        "count as a depot, even when the name says 'Shed'. The TIPLOC column holds the location as the "
                        "XML gives it: a TIPLOC, or a name where the XML has none. A place found in a run's XML or "
                        "TRENT print that is in neither list is added here automatically (with the file and date it "
                        "was found in); change or remove rows as you like.", stabling.ensure_user_stabling,
                        stabling.DEFAULT_STABLING, widths={"Found": 200, "Location": 200},
                        keys=["TIPLOC"])
    if name == "Track map names":
        from rstools.trackmap import mapnames
        return ListPage("What the track maps call a siding or road where the XML names it differently, such as "
                        "Streatham Hill Shed – UP SIDINGS. A row here replaces the app's own for the same location; "
                        "the user guide (F1) explains road numbers and how to put a road on a track.",
                        mapnames.ensure_user_names, mapnames.DEFAULT_NAMES,
                        widths={"XML location": 240, "Map label": 240, "Notes": 300},
                        keys=["XML location"], stays_empty=True)
    from rstools.statspack import seats
    return ListPage("The corridors and service groups of capacity reports: the stations on the route, the stations a "
                    "train must also call at or pass, and the fleets or headcodes it is limited to.",
                    seats.ensure_user_groups, seats.DEFAULT_GROUPS, ["Minimum route stations"],
                    {"Route stations": 300, "Name": 260}, keys=["Type", "Name"],
                    needed=["Route stations"], stays_empty=True)


LIST_PAGES = ("Fleet data", "Depots", "Stabling locations", "Corridors", "Track map names")


def columns_of(spec: ListPage, user_path: str) -> List[Column]:
    """A page's columns, with what each may hold."""
    out = columns(user_path, spec.default, spec.numbers, spec.widths)
    for c in out:
        c.whole = c.number and c.name not in spec.decimals
        c.needed = c.name in spec.keys or c.name in spec.needed
    return out


def problems(spec: ListPage, cols: Sequence[Column], rows: Rows) -> List[str]:
    """What stops a page's rows being saved (rstools.table_rows.problems)."""
    return table_rows.problems(cols, rows, spec.keys)


def empty_question(name: str) -> str:
    """Asked before a list with no rows left is saved, where the app then uses its built-in list."""
    return (f"There are no rows left in {name}, and the app uses its built-in list when yours is empty.\n\nPut the "
            "built-in list back?")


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
