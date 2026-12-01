"""Other operators' trains on the track map: read from their own Attune XML, VPT, Network Rail CIF or F3 print the
way the station book and berthing chart read them (rstools.others.load, stationbook.plan_of), and made into the
track map's routes (route.Route), each marked with its operator code. They have no unit diagrams the map can draw,
so the window shows them only while they run over the page and while they stand at a stop."""
from __future__ import annotations

import os
from typing import Callable, List, Optional, Sequence, Tuple

from .route import Route, from_plan_train


def routes_on(paths: Sequence[str], day: int, log: Callable[[str], None] = lambda _m: None) -> List[Route]:
    """Every train of the other operators' files running on `day` (0 = Monday; the STP over the LTP version, as
    rstools.others.runs_on), in time order. A train the main XML also has keeps its own ID: the two are drawn
    apart by their operator. Raises rstools.others.OthersError for a file that cannot be read."""
    from rstools import others
    out: List[Route] = []
    for plan in others.load(paths, log):
        for t in others.runs_on(plan, day):
            r = from_plan_train(t, plan.locations, others.operator(plan, t))
            if len(r.points) >= 2:
                out.append(r)
    return sorted(out, key=lambda r: (r.start, r.operator, r.headcode))


def with_vpt_lines(trains: List[Route], vpt: str, day: int) -> Tuple[Optional[Tuple[List[Route], int]], str]:
    """The XML's trains with the running lines of the VPT chosen (route.with_running_lines): ((trains, how many
    matched), '') - or (None, '') with no VPT, (None, why) when it cannot be found or read."""
    if not vpt:
        return None, ""
    if not os.path.isfile(vpt):
        return None, f"The running-line VPT could not be found: {vpt}"
    from rstools.others import OthersError
    from .route import with_running_lines
    try:
        return with_running_lines(trains, routes_on([vpt], day)), ""
    except OthersError as exc:
        return None, f"The running-line VPT could not be read: {exc}"


def operators_in(routes: Sequence[Route]) -> List[str]:
    """The operator codes of the routes, in the order first met (for the legend)."""
    return list(dict.fromkeys(r.operator for r in routes if r.operator))
