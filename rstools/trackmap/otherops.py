"""Other operators' trains on the track map: read from their own Attune XML, VPT, Network Rail CIF or F3 print the
way the station book and berthing chart read them (rstools.others.load, stationbook.plan_of), and made into the
track map's routes (route.Route), each marked with its operator code. They have no unit diagrams the map can draw,
so the window shows them only while they run over the page and while they stand at a stop."""
from __future__ import annotations

import os
from typing import Callable, Collection, List, Optional, Sequence, Tuple

from rstools.plainerror import because
from .route import Point, Route, from_plan_train, is_junction

DRAWN = (".xml", ".vpt", ".cif", ".mca", ".txt", ".pdf", ".docx", ".docm")   # the other operators' files the map
#                                                  draws: Attune XML, VPT, CIF, F3 prints (text, PDF or Word)


def drawn_files(shared: Sequence[str], exists: Callable[[str], bool] = os.path.isfile) -> List[str]:
    """The other operators' files the map draws, out of the list every tool shares (Options.other_files): those of
    a kind it reads that are there now, in the list's order."""
    return [p for p in shared if isinstance(p, str) and p.lower().endswith(DRAWN) and exists(p)]


def shared_after(shared: Sequence[str], drawn: Sequence[str], now: Sequence[str]) -> List[str]:
    """The shared list after the map's own files went from `drawn` to `now`: a file the map removed goes from it,
    one it added goes on the end, and the files it does not draw (another tool's, or one not found now) stay."""
    gone = set(drawn) - set(now)
    kept = [p for p in shared if p not in gone]
    return list(dict.fromkeys(kept + [p for p in now if p not in kept]))


def routes_on(paths: Sequence[str], day: int) -> List[Route]:
    """Every train of the other operators' files running on `day` (0 = Monday; the STP over the LTP version, as
    rstools.others.runs_on), in time order. A train the main XML also has keeps its own ID: the two are drawn
    apart by their operator. Raises rstools.others.OthersError for a file that cannot be read."""
    from rstools import others
    return _on_day(others.load(paths, lambda _m: None), day)


def _on_day(plans: Sequence, day: int) -> List[Route]:
    from rstools import others
    out: List[Route] = []
    for plan in plans:
        for t in others.runs_on(plan, day):
            r = from_plan_train(t, plan.locations, others.operator(plan, t))
            if len(r.points) >= 2:
                out.append(r)
    return sorted(out, key=lambda r: (r.start, r.operator, r.headcode))


def routes_each(paths: Sequence[str], day: int) -> Tuple[List[Route], List[str]]:
    """routes_on, file by file: a file that cannot be read is left out with its problem, and the rest are still
    drawn (one bad file in the list hid every other operator's trains). The day before's trains still running after
    midnight are among them, on this day's clock (route.carried_over)."""
    from rstools import others
    from .route import carried_over
    out: List[Route] = []
    problems: List[str] = []
    for p in paths:
        try:
            plans = others.load([p], lambda _m: None)
            out.extend(carried_over(_on_day(plans, (day - 1) % 7), day) + _on_day(plans, day))
        except others.OthersError as exc:
            problems.append(str(exc))
    return sorted(out, key=lambda r: (r.start, r.operator, r.headcode)), problems


OWN_OPERATORS = frozenset({"SN", "TL", "GX", "GN"})   # GTR's own ATOC codes: its trains come from the planner's files
NATIONAL_PLAN = "Network Rail's timetable"


def national_plans(day: int, folder: Optional[str] = None, now: Optional[float] = None) -> Tuple[Optional[list], str]:
    """Network Rail's timetable as Live keeps it (today's and the day before's, rstools.livefeed.schedule) for the
    map's day (0 = Monday): (its trains, '') - or (None, why not, in words for the status line). It is a real day's
    timetable, so it is used only for a map day of the same weekday."""
    import datetime as dt
    from rstools.livefeed import schedule
    names = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
    today = schedule.today(now)
    kept = [d for d in (today, today - dt.timedelta(days=1)) if os.path.isfile(schedule.day_path(d, folder))]
    if not kept:
        return None, ("Network Rail's timetable has not been fetched today. Turn on Live trains once to fetch it "
                      "(it needs a Network Rail open data account in Settings > Accounts and keys).")
    same = [d for d in kept if d.weekday() == day]
    if not same:
        return None, (f"Network Rail's timetable is kept for {names[kept[0].weekday()]} only. Choose that day "
                      "to see other operators' trains from it.")
    plans = schedule.load_day(same[0], folder)
    if not plans:
        return None, "Network Rail's timetable could not be read. Turn on Live trains to fetch it again."
    return plans, ""


def national_day(day: int, near: Collection[str], names: Callable[[str], str] = lambda t: "",
                 folder: Optional[str] = None, now: Optional[float] = None) -> Tuple[List[Route], str]:
    """Other operators' trains from Network Rail's timetable for the map's day (national_plans, national_routes), and
    the day before's still running after midnight when that day's timetable is kept too (5.0.39; Live keeps today's
    and yesterday's, so a map of yesterday has none): (routes, why there are none)."""
    import datetime as dt
    from rstools.livefeed import schedule
    from .route import DAY, carried_over
    plans, why = national_plans(day, folder, now)
    if not plans:
        return [], why
    out = national_routes(plans, day, near, names)
    yesterday = schedule.today(now) - dt.timedelta(days=1)
    if schedule.today(now).weekday() == day and os.path.isfile(schedule.day_path(yesterday, folder)):
        late = [p for p in schedule.load_day(yesterday, folder) or [] if p.end > DAY]
        out += carried_over(national_routes(late, yesterday.weekday(), near, names), day)
    return sorted(out, key=lambda r: (r.start, r.operator, r.headcode)), why


def national_routes(plans: Sequence, day: int, near: Collection[str], names: Callable[[str], str] = lambda t: "",
                    own: Collection[str] = OWN_OPERATORS) -> List[Route]:
    """Other operators' trains from Network Rail's timetable (rstools.livefeed.schedule.Plan) as the track map's
    routes, as routes_on gives them from files: only those calling at or passing one of the `near` TIPLOCs (the
    planner's own trains' places), and none of the `own` operators (the planner's files have those). A pass is
    a point it does not stop at, with the same arrival and departure."""
    from rstools.fsutil import clean_cell
    out: List[Route] = []
    for plan in plans:
        op = clean_cell(plan.operator or "")
        if not op or op in own or not any(c.tiploc in near for c in plan.calls):
            continue
        pts: List[Point] = []
        last = len(plan.calls) - 1
        floor: Optional[int] = None
        for i, c in enumerate(plan.calls):
            arr, dep = (c.passes, c.passes) if c.passes is not None else (c.arr, c.dep)
            if arr is None and dep is None:
                continue
            if floor is not None:                       # never backwards (a time out of order)
                arr = None if arr is None else max(arr, floor)
                dep = None if dep is None else max(dep, floor)
            if arr is not None and dep is not None and dep < arr:
                dep = arr
            floor = dep if dep is not None else arr
            tip = clean_cell(c.tiploc)
            name = clean_cell(names(c.tiploc) or "") or tip
            stops = c.passes is None or i in (0, last)
            pts.append(Point(tip, name, arr, dep, clean_cell(c.platform or ""), stops, bool(c.public),
                             clean_cell(c.line or ""), clean_cell(c.path or ""), is_junction(name)))
        if len(pts) < 2:
            continue
        if pts[0].dep is not None:                      # it leaves its first point and arrives at its last
            pts[0].arr = None
        if pts[-1].arr is not None:
            pts[-1].dep = None
        out.append(Route(clean_cell(plan.headcode), "", NATIONAL_PLAN, {day}, pts, operator=op,
                         service=clean_cell(getattr(plan, "service", "") or "")))
    return sorted(out, key=lambda r: (r.start, r.operator, r.headcode))

def with_vpt_lines(trains: List[Route], vpt: str, day: int) -> Tuple[Optional[Tuple[List[Route], int]], str]:
    """The XML's trains with the running lines of the VPT chosen (route.with_running_lines): ((trains, how many
    matched), '') - or (None, '') with no VPT, (None, why) when it cannot be found or read."""
    if not vpt:
        return None, ""
    if not os.path.isfile(vpt):
        from rstools.fsutil import no_file
        return None, no_file(vpt)
    from rstools.others import OthersError
    from .route import with_running_lines
    try:
        return with_running_lines(trains, routes_on([vpt], day)), ""
    except OthersError as exc:
        return None, f"The running-line VPT could not be read: {because(exc)}"


def operators_in(routes: Sequence[Route]) -> List[str]:
    """The keys of the routes' operators (rstools.trackmap.operators.route_key: a freight company by its service
    code), in the order first met (for the key under the map)."""
    from .operators import route_key
    return list(dict.fromkeys(route_key(r) for r in routes if r.operator))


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

