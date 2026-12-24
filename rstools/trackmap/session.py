"""The track map's work off the window's thread (no window code): reading the XML's places and trains for a day,
and building the page to show for a place. Both windows run these on a helper thread and show what comes back."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

from rstools.clock import DAY_SECONDS
from rstools.days import DAY_NAMES
from rstools.naming import agree, plural


def day_of(xml: str, day: str, chosen: bool = True) -> int:
    """The day chosen. One the user has not picked (today, at the start) moves on to the next day the XML has unit
    diagrams for, if it has none that day."""
    from .engine import day_to_show
    wanted = DAY_NAMES.index(day) if day in DAY_NAMES else 0
    return wanted if chosen else day_to_show(xml, wanted)


def read_places(xml: str, day: str, chosen: bool, vpt: str):
    """(places, trains, day, trains matched to the VPT or None, the VPT's note, the day before's trains still running
    after midnight, the weekdays with trains): the places units stand at in the XML (busiest first), and the day's
    trains (on their booked running lines when a VPT is given). Raises TrackMapError for an XML that cannot be read."""
    from rstools import progress

    from .engine import places_in
    from .otherops import with_vpt_lines
    from .route import RouteError, carried_over, days_run, trains_on
    with progress.part(0.0, 0.35):                       # (the shares of the time each part takes, for a progress
        d = day_of(xml, day, chosen)                     # bar: the unit diagrams read, then the trains, then the VPT)
        found = places_in(xml, d)
    try:
        with progress.part(0.35, 0.85):
            trains, run_days = trains_on(xml, d), days_run(xml)
            before = [r for r in trains_on(xml, (d - 1) % 7) if r.end > DAY_SECONDS]
    except RouteError:
        trains, run_days, before = [], [], []
    with progress.part(0.85, 1.0):
        matched, note = with_vpt_lines(trains, vpt, d)
    if matched is not None:
        trains = matched[0]
    if before:
        lined, _said = with_vpt_lines(before, vpt, (d - 1) % 7)
        before = lined[0] if lined is not None else before
    return found, trains, d, (matched[1] if matched else None), note, carried_over(before, d), run_days


def network_text(running: int, t: int, routes: Sequence, hidden: int = 0, lost: int = 0, day: str = "") -> str:
    """The network's status line: how many trains are running at t and, when none is, when trains do run. `routes`:
    the day's trains that can be drawn; `hidden`: how many more belong to operators unticked in the key; `lost`: how
    many call at no place on the map; `day`: the day's name."""
    from .engine import clock_day
    text = f"Network: {plural(running, 'train')} running at {clock_day(t)}."
    if running:
        return f"{text} Right-click a location to open its track diagram."
    if not routes:
        if hidden:
            return "Network: every train is hidden. Tick an operator under the map to see its trains."
        if lost:
            return "Network: no trains can be drawn. None of the plan's locations are on the map."
        return f"Network: the plan has no trains on {day}. Choose another day."
    before = [int(r.end) for r in routes if r.end < t]
    after = [int(r.start) for r in routes if r.start > t]
    if before and after:
        return f"{text} The last train finished at {clock_day(max(before))} and the next starts at " \
               f"{clock_day(min(after))}."
    if after:
        return f"{text} The first train starts at {clock_day(min(after))}."
    return f"{text} The last train finished at {clock_day(max(before))}." if before else text


def sample_time(routes: Sequence, t: int) -> int:
    """The time to open the sample plan at: t while a train is running then, else the middle of the time the most of
    its trains run together (its few trains run at night, and the map opens at 08:00)."""
    from .playclock import clamp
    if not routes or any(r.start <= t <= r.end for r in routes):
        return t
    edges = sorted({r.start for r in routes} | {r.end for r in routes})
    most = max(((sum(1 for r in routes if r.start <= a and b <= r.end), -a, b) for a, b in zip(edges, edges[1:])
                if a >= 0), default=None)
    return t if most is None else clamp((most[2] - most[1]) // 2)


def show_cannot(plan: bool, lines: bool, contrast: bool) -> Dict[str, str]:
    """Show's ticks that would draw nothing now: key -> why. plan: there is a timetable to draw; lines: 'The plan's
    lines' is ticked; contrast: the map is in high contrast."""
    out = {}
    if contrast:
        out["background"] = "Not drawn in high contrast."
    for key in ("tph", "seats"):                         # (they colour the plan's lines)
        if not plan:
            out[key] = CHOOSE_XML
        elif not lines:
            out[key] = "Tick The plan's lines first."
    from rstools.crowding import expected_loads
    if not expected_loads():
        out["crowding"] = "Run Check crowding and performance first."
    if not plan:
        out["crowding"] = out["stabling"] = CHOOSE_XML
    return out


CHOOSE_XML = "Choose the Attune XML first."


def not_found_text(path: str) -> str:
    """A file typed in a box of the map that is not there."""
    import os
    path = path.strip().strip('"')
    return (f"{os.path.basename(path) or path} could not be found. Check it has not been moved or renamed, then choose "
            "it again.")


def build_view(xml: str, place: str, day: str, night: bool, page: Optional[Tuple[str, int]] = None,
               extra: Optional[Dict[str, str]] = None, extra_keys: Sequence[Tuple[str, str]] = (),
               only: bool = False, ghost_xml: str = ""):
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
        pages = best_pages(ALL_MAPS, place, xml, d, night, extra, extra_keys)
        if not pages:
            raise TrackMapError(f"No page of the track maps kept names {place}. Add the route's track diagram PDF "
                                "(drop it on this window).")
        target = (pages[0].map_name, pages[0].page.index)
    view = build(target[0], target[1], xml, place, d, night, extra, extra_keys)
    graph_of(view.page)                     # the page's track network made here, off the window (and kept: graph_of)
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


def fix_notes(most: int = 3) -> List[str]:
    """The line shown under the map list when rows of the user's map_fixes.csv were skipped (IMP-39)."""
    from .fixes import problems, user_path
    bad = problems()
    if not bad:
        return []
    more = f"; and {len(bad) - most} more" if len(bad) > most else ""
    return [f"{plural(len(bad), 'row')} of your track map fixes ({user_path()}) "
            f"{agree(len(bad), 'was', 'were')} left out: " + "; ".join(bad[:most]) + more]
