"""Other operators' trains on the track map: read from their own Attune XML, VPT, Network Rail CIF or F3 print the
way the station book and berthing chart read them (rstools.others.load, stationbook.plan_of), and made into the
track map's routes (route.Route), each marked with its operator code. They have no unit diagrams the map can draw,
so the window shows them only while they run over the page and while they stand at a stop."""
from __future__ import annotations

import os
from typing import List, Optional, Sequence, Tuple

from .route import Route, from_plan_train


def routes_on(paths: Sequence[str], day: int) -> List[Route]:
    """Every train of the other operators' files running on `day` (0 = Monday; the STP over the LTP version, as
    rstools.others.runs_on), in time order. A train the main XML also has keeps its own ID: the two are drawn
    apart by their operator. Raises rstools.others.OthersError for a file that cannot be read."""
    from rstools import others
    out: List[Route] = []
    for plan in others.load(paths, lambda _m: None):
        for t in others.runs_on(plan, day):
            r = from_plan_train(t, plan.locations, others.operator(plan, t))
            if len(r.points) >= 2:
                out.append(r)
    return sorted(out, key=lambda r: (r.start, r.operator, r.headcode))


def routes_each(paths: Sequence[str], day: int) -> Tuple[List[Route], List[str]]:
    """routes_on, file by file: a file that cannot be read is left out with its problem, and the rest are still
    drawn (one bad file in the list hid every other operator's trains)."""
    from rstools.others import OthersError
    out: List[Route] = []
    problems: List[str] = []
    for p in paths:
        try:
            out.extend(routes_on([p], day))
        except OthersError as exc:
            problems.append(str(exc))
    return sorted(out, key=lambda r: (r.start, r.operator, r.headcode)), problems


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


def vpt_beside(xml_path: str) -> str:
    """The VPT kept in the same folder as the XML (the same timetable's running lines): the one with the XML's own
    name, else the only one there, else the newest; '' when there is none."""
    import os
    folder = os.path.dirname(os.path.abspath(xml_path or ""))
    try:
        found = [os.path.join(folder, f) for f in os.listdir(folder) if f.lower().endswith(".vpt")]
    except OSError:
        return ""
    found = [p for p in found if os.path.isfile(p)]
    if not found:
        return ""
    stem = os.path.splitext(os.path.basename(xml_path))[0].casefold()
    same = [p for p in found if os.path.splitext(os.path.basename(p))[0].casefold() == stem]
    if same:
        return same[0]
    if len(found) == 1:
        return found[0]

    def mtime(p: str) -> float:
        try:
            return os.path.getmtime(p)
        except OSError:
            return 0.0
    return max(sorted(found), key=mtime)

