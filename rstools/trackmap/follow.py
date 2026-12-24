"""The track map window's follow and compare decisions, without a window (IMP-30): which trains are shown, the
places their timing points add, where a train not on the page is, the trains drawn on their way, the original
version compared drawn as a ghost, and the words beside the map. rstools.trackmap.window draws what these give."""
from __future__ import annotations

from typing import Callable, Dict, List, Optional, Sequence, Tuple

from rstools.days import DAY_NAMES
from rstools.naming import plural

OTHER_LINGER = 300                  # seconds another operator's train is shown standing at its first and last points


def shown_routes(follow, cmp) -> list:
    """The trains followed or compared (route.Route), the compared ones' two versions first."""
    if cmp is not None:
        return [r for r in (cmp.a, cmp.b) if r is not None]
    return [follow] if follow is not None else []


def route_only(cmp) -> bool:
    """Two versions of a train compared from Side by side's own files (prints, VPTs, timetables): no XML."""
    return cmp is not None and not cmp.xml_a and not cmp.xml_b


def index_in(routes: Sequence, route) -> int:
    """Where a train is among the network's: the same one, else the one with its ID and start (the plan read again for
    another day, or the train read by itself, gives it afresh); -1 when it is not there."""
    same = next((i for i, r in enumerate(routes) if r is route), -1)
    return same if same >= 0 else next((i for i, r in enumerate(routes)
                                        if (r.train, r.start) == (route.train, route.start)), -1)


def extra(routes: Sequence) -> Tuple[Dict[str, str], List[Tuple[str, str]]]:
    """The timing points of the trains followed or compared: TIPLOC -> name, and their (TIPLOC, platform)s (to be
    found on the page as well as the units' own)."""
    names: Dict[str, str] = {}
    keys: List[Tuple[str, str]] = []
    for r in routes:
        for p in r.points:
            names.setdefault(p.loc, p.name)
            if p.plat:
                keys.append((p.loc, p.plat))
    return names, sorted(set(keys))


def elsewhere(choices: Sequence, here: Optional[Tuple[str, int]], key: Tuple[str, str]) -> Optional[int]:
    """The best other page (index in `choices`, engine's page choices) showing a platform or road not on the page
    shown: the platform itself, or for its front or rear part ('7F', '7R') platform 7. Only F / R are folded here,
    unlike scene._base_plat ('2A' is a platform of its own on the kept maps' lists)."""
    bare = (key[0], key[1].rstrip("FR")) if key[1][-1:] in ("F", "R") and key[1][:-1].isdecimal() else key
    return next((j for j, c in enumerate(choices)
                 if (c.map_name, c.page.index) != here and (key in c.found or bare in c.found)), None)


def lead(cmp, follow, xml: str, t: int):
    """The train to follow at t and its XML: while two versions are compared, the updated one while it runs, else
    the original (route.Comparison.lead); otherwise the train followed."""
    if cmp is not None:
        r, lead_xml = cmp.lead(t)
        if r is not None:
            return r, lead_xml
    return follow, xml


def _same_train(a, b) -> bool:
    """The same train on the same day (the day before's, still running after midnight, has the same ID)."""
    return b is not None and a.train == b.train and getattr(a, "start", 0) == getattr(b, "start", 0)


def runs(cmp, follow, only: bool, ghosts_drawn: bool, moving: bool, ops: bool,
         locate: Callable, on_page: Callable[[str], bool], unit: str, picked: str, others=(),
         op_colours: Optional[Dict[str, str]] = None, standing: Sequence = ()) -> List[tuple]:
    """The trains drawn on their way (or, with no XML, wherever they are): [(Running, style, label lines,
    colour, route)]; style 'ghost' for the original version compared, else 'run'; 'other' for the rest of the day's
    trains (`others`: those running over this page at the time shown) moving between stations or standing at a stop
    on the page whose units are not drawn there (any but the place chosen). Another operator's
    train (route.Route.operator set; it has no units drawn at the place) is drawn moving and while it stands at a
    stop (and OTHER_LINGER seconds at its first and last: what forms it is not known), in its operator's colour
    (`op_colours`, else grey). locate(route, linger): where a train is on the page at the time shown
    (running.Running) or None; on_page(train): its units are drawn at the place."""
    from .operators import OTHER_GREY, colour, route_key, route_operator
    out: List[tuple] = []
    if cmp is not None:
        for r, ghost, name in ((cmp.a, True, cmp.names[0]), (cmp.b, False, cmp.names[1])):
            if r is None:
                continue
            if not only and ((ghost and ghosts_drawn) or (not ghost and on_page(r.train))):
                continue                         # drawn by its units at the place shown
            run = locate(r, 600 if only else 0)
            if run is None or (run.moving and not moving):
                continue
            where = f"to {run.to}" if run.moving else f"at {run.frm}"
            col = colour(route_operator(r.fleets, r.units, r.headcode), unit) if ops else unit
            out.append((run, "ghost" if ghost else "run", [name, f"{r.headcode} {where}"], col, r))
    elif follow is not None and moving:
        r = follow
        if not on_page(r.train):
            run = locate(r, 0)
            if run is not None:
                where = f"to {run.to}" if run.moving else f"at {run.frm}"
                out.append((run, "run", [r.headcode, where], picked, r))
    if cmp is None:                              # every other train on its way between stations on this page
        for r in others:
            if getattr(r, "operator", ""):       # another operator's train: moving, or standing at a stop
                run = locate(r, OTHER_LINGER)
                if run is None:
                    continue
                col = (op_colours or {}).get(route_key(r), OTHER_GREY) if ops else OTHER_GREY
                where = f"to {run.to}" if run.moving else f"at {run.frm}"
                out.append((run, "other", [f"{r.operator} {r.headcode}", where], col, r))
                continue
            if not moving or _same_train(r, follow) or on_page(r.train):
                continue
            run = locate(r, 0)                   # (standing at a stop on this page too: its units are drawn only
            if run is None:                      # at the place chosen, so it would vanish at any other station)
                continue
            col = colour(route_operator(r.fleets, r.units, r.headcode), unit) if ops else unit
            out.append((run, "other", [r.headcode, f"to {run.to}" if run.moving else f"at {run.frm}"], col, r))
    from .spacing import separate
    return separate(out, standing=standing)      # (none drawn on top of another, or of units standing on the
    #                                              page (`standing`, their bodies): held back behind it)


def run_card(route, run, t: int, clock: Callable[[int], str], fleet=None) -> List[Tuple[str, str]]:
    """The hover card of a train drawn on its way (runs), as panel.card's (text, kind) rows: its headcode and where it
    goes, where it is now, its next stop and when, and its units and fleets where the XML gives them."""
    pts = route.points
    title = (f"{route.operator} " if route.operator else "") + route.headcode + (f" to {pts[-1].name}" if pts else "")
    rows: List[Tuple[str, str]] = [(title, "title")]
    if getattr(route, "service", ""):                  # (another operator's train from CIF or Network Rail's timetable)
        from rstools.livefeed.servicecodes import service_text
        rows.append((service_text(route.service), ""))
    rows.append(((f"On its way to {run.to}" if run.moving else f"At {run.frm}"), ""))
    nxt = next((p for p in pts if p.stops and p.first > t), None)
    if nxt is not None:
        rows.append((f"Next stop {nxt.name} at {clock(nxt.first)}" + (f", platform {nxt.plat}" if nxt.plat else ""),
                     ""))
    if pts:
        rows.append((f"From {pts[0].name} at {clock(pts[0].time)}", ""))
    if route.units:
        rows.append((("Unit " if len(route.units) == 1 else "Units ") + ", ".join(route.units), ""))
    if route.fleets:
        fleets = list(dict.fromkeys(route.fleets))
        rows.append((("Fleet " if len(fleets) == 1 else "Fleets ") + ", ".join(fleets), ""))
    if fleet is not None and route.fleets:              # (the fleet list's seats: rstools.mapdata.seats)
        from rstools.mapdata.seats import train_seats
        s = train_seats(route, fleet)
        if s.units:
            rows.append((f"{s.seats:,} seats, {s.standing:,} standing" + (" (some fleets not known)" if s.unknown
                                                                          else ""), ""))
    return rows

def ghost_trains(cmp, ghost_view, view, scene, t: int, show: Dict[str, bool]) -> List[tuple]:
    """The original version of the train compared, where it stands on this page at time t:
    [(path, a, b, label lines, same)]; no lines where it stands just where the updated version does (one label).
    show: the window's show flags."""
    if cmp is None or cmp.a is None or ghost_view is None or view is None or scene is None:
        return []
    if (ghost_view.map_name, ghost_view.page.index) != (view.map_name, view.page.index):
        return []
    from .engine import clock
    from .scene import train_text
    gsc = ghost_view.at(t)
    mine = [tr for tr in scene.trains if cmp.b is not None
            and any(cmp.b.train in (st.leaves_as, st.arrived_as) for st in tr.stands)]
    out = []
    labelled = False                             # one label for the original, however many parts it is in
    for tr in gsc.trains:
        if not any(cmp.a.train in (st.leaves_as, st.arrived_as) for st in tr.stands):
            continue
        same = any(m.key == tr.key for m in mine)
        flags = dict(show, diagrams=False, types=False, times=True, headcodes=True)
        lines = [] if same or labelled else [cmp.names[0]] + train_text(tr, flags, clock, False)
        labelled = labelled or bool(lines)
        out.append((tr.path or [tr.a, tr.b], tr.a, tr.b, lines, same))
    return out


def follow_text(follow, cmp, t: int) -> str:
    """The line under the map saying what is followed or compared."""
    if follow is None:
        return ""
    if cmp is not None:
        return (f"Comparing {cmp.headcode}: {cmp.names[1]} drawn as usual, {cmp.names[0]} as a pale ghost "
                "(what changed is listed beside the map).")
    return f"Following {follow.label()}: {follow.describe(t)}"


def compare_rows(cmp, t: int, only: bool, ghost_missing: bool) -> List[Tuple[str, str]]:
    """The comparison's lines beside the map: (text, tag). ghost_missing: the original version is read from
    another XML and is not at this place on this page now."""
    if cmp is None:
        return []
    rows: List[Tuple[str, str]] = [(f"Comparing {cmp.headcode}\n", "head"),
                                   (f"{cmp.names[1]}: drawn as usual. {cmp.names[0]}: pale ghost.\n", "note")]
    if only:
        rows[1] = (f"{cmp.names[1]}: drawn in colour. {cmp.names[0]}: pale ghost.\n", "note")
    for name, words in cmp.describe(t):
        rows.append((f"{name}: {words}\n", "ghostline" if name == cmp.names[0] else ""))
    if only:
        rows.append(("From Side by side's own trains (no Attune XML): other trains are not shown.\n", "note"))
    elif ghost_missing:
        rows.append((f"{cmp.names[0]} is not at this location on this page now.\n", "note"))
    rows.append(("What changed\n", "head"))
    rows += [(f"• {c}\n", "") for c in cmp.changes[:15]]
    if len(cmp.changes) > 15:
        rows.append((f"... and {len(cmp.changes) - 15} more\n", "note"))
    if cmp.notes:
        rows.append(("In Side by side\n", "head"))
        rows += [(f"• {n}\n", "") for n in cmp.notes[:8]]
    rows.append(("\n", ""))
    return rows


def report_text(view, cmp, only: bool) -> str:
    """The status line for the page shown: what stands there and how much of it the page shows."""
    v = view
    placed = len({(s.loc, s.plat) for s in v.stands if (s.loc, s.plat) in v.roads})
    roads = len({(s.loc, s.plat) for s in v.stands})
    if only and cmp is not None:
        return (f"{DAY_NAMES[v.day]}: {cmp.headcode} at {v.place}, both versions from Side by side's own trains "
                "(no Attune XML, so other trains are not shown).")
    if v.night:
        head = f"Berthed overnight after {DAY_NAMES[v.day]}'s diagrams: {plural(len(v.stands), 'unit')} at {v.place}"
    else:
        head = f"{DAY_NAMES[v.day]}: {plural(len(v.stands), 'unit')} standing at {v.place}"
    shown = (f"; {placed} of {plural(roads, 'platform or road', 'platforms or roads')} on this page" if roads
             else "")
    return (f"{head}{shown}. " + " ".join(w if w.endswith((".", ":")) else w + "." for w in v.warnings)).strip()


def coverage_summary(rows: Sequence, path: str) -> Tuple[str, List[Tuple[str, str]]]:
    """The coverage report's status line and its lines beside the map (busiest first)."""
    full = sum(1 for r in rows if r.roads and r.placed == r.roads)
    some = sum(1 for r in rows if 0 < r.placed < r.roads)
    other = sum(getattr(r, "elsewhere", 0) for r in rows)
    text = (f"{full} of {plural(len(rows), 'location')} fully on the maps, {some} partly"
            + (f" ({plural(other, 'more platform or road', 'more platforms or roads')} on another page)" if other
               else "") + f". Saved: {path}")
    return text, ([("Coverage (busiest first)\n", "head")]
                  + [(f"{r.place}: {r.placed} of {r.roads}"
                      + (f" ({r.map_name}: {r.page})" if r.map_name else " (no page)") + "\n", "") for r in rows])
