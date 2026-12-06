"""The track map's work off the window's thread (no window code): reading the XML's places and trains for a day,
and building the page to show for a place. Both windows run these on a helper thread and show what comes back."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from rstools.days import DAY_NAMES


def day_of(xml: str, day: str, chosen: bool = True) -> int:
    """The day chosen. One the user has not picked (today, at the start) moves on to the next day the XML has unit
    diagrams for, if it has none that day."""
    from .engine import day_to_show
    wanted = DAY_NAMES.index(day) if day in DAY_NAMES else 0
    return wanted if chosen else day_to_show(xml, wanted)


def read_places(xml: str, day: str, chosen: bool, vpt: str):
    """(places, trains, day, trains matched to the VPT or None, the VPT's note): the places units stand at in the
    XML (busiest first), and the day's trains (on their booked running lines when a VPT is given). Raises
    TrackMapError for an XML that cannot be read."""
    from .engine import places_in
    from .otherops import with_vpt_lines
    from .route import RouteError, trains_on
    d = day_of(xml, day, chosen)
    found = places_in(xml, d)
    try:
        trains = trains_on(xml, d)
    except RouteError:
        trains = []
    matched, note = with_vpt_lines(trains, vpt, d)
    if matched is not None:
        trains = matched[0]
    return found, trains, d, (matched[1] if matched else None), note


def build_view(xml: str, place: str, day: str, night: bool, page: Optional[Tuple[str, int]] = None,
               extra: Optional[Dict[str, str]] = None, extra_keys: Sequence[Tuple[str, str]] = (),
               only: bool = False, ghost_xml: str = "", graphs: Optional[Dict[Any, Any]] = None):
    """(view, the pages that show the place best (None when a page was asked for), the original plan's view of the
    same page for a comparison or None). The page given, else the page showing most of the place's platforms and
    roads. Raises TrackMapError when no kept page names the place."""
    import os

    from .engine import ALL_MAPS, best_pages, build
    from .pdfmap import TrackMapError
    from .running import graph_of
    d = day_of(xml, day) if xml else (DAY_NAMES.index(day) if day in DAY_NAMES else 0)
    pages = None
    target = page
    if target is None:
        pages = best_pages(ALL_MAPS, place, xml, d, night, extra if only else None, extra_keys)
        if not pages:
            raise TrackMapError(f"No page of the track maps kept names {place}. Add the route's track diagram PDF "
                                "(drop it on this window).")
        target = (pages[0].map_name, pages[0].page.index)
    view = build(target[0], target[1], xml, place, d, night, extra if only else None, extra_keys)
    graph_of(view.page, graphs if graphs is not None else {})     # the page's track network made here, off the window
    ghost = None
    if ghost_xml and os.path.isfile(ghost_xml):
        try:
            ghost = build(target[0], target[1], ghost_xml, place, d, night)
        except TrackMapError:
            ghost = None
    return view, pages, ghost


def page_labels(pages: List[Any]) -> List[Tuple[Tuple[str, int], str]]:
    """The page box's entries: ((map, page index), 'Name: n of total here' with the book when several books show
    the place)."""
    several = len({c.book for c in pages}) > 1
    return [((c.map_name, c.page.index), f"{c.name}: {len(c.found)} of {c.total} here"
             + (f" ({short_book(c.book)})" if several else "")) for c in pages]


def short_book(book: str) -> str:
    """A book's name as the Page box gives it: 'Kent' for 'Kent Track Diagrams November 2024 VIC4 Update', so the
    page's own name and how many platforms it shows are not cut off."""
    import re
    short = re.split(r"(?i)\s+track\s+diagrams?(?![a-z])", book, maxsplit=1)[0].strip(" -")
    return short or book


def fit_size(want, area) -> str:
    """'WxH+X+Y': `want` (width, height) cut to the work area (left, top, right, bottom) less a margin for the
    window's frame, centred on it."""
    left, top, right, bottom = area
    w, h = min(want[0], right - left - 40), min(want[1], bottom - top - 80)
    return f"{w}x{h}+{left + max(0, (right - left - w) // 2)}+{top + max(0, (bottom - top - h) // 3)}"


def fix_notes(most: int = 3) -> List[str]:
    """The line shown under the map list when rows of the user's map_fixes.csv were skipped (IMP-39)."""
    from .fixes import problems, user_path
    bad = problems()
    if not bad:
        return []
    more = f"; and {len(bad) - most} more" if len(bad) > most else ""
    return [f"{len(bad)} row{'s' if len(bad) != 1 else ''} of your track map fixes ({user_path()}) "
            f"{'were' if len(bad) != 1 else 'was'} left out: " + "; ".join(bad[:most]) + more]
