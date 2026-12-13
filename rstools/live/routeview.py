"""Side by side's train route, right-click menu and own window: the rules the window (tpt_qt.live)
follows. Which Attune XML a route is read from, the route
table's rows, which rows the train has passed, the status line, the strip's layout (what is drawn where), stepping
between timing points, the list's right-click menu, and where the window of its own opens.

No window code: every function takes and returns plain values (the route itself is rstools.trackmap.route)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from rstools.trackmap.route import given_line

from .specs import FILES, TICK, _split

COLUMNS = (("loc", "Location", 240), ("arr", "Arr", 64), ("dep", "Dep / pass", 84), ("plat", "Plat", 52),
           ("line", "Line", 60), ("path", "Path", 60), ("note", "Notes", 200))
TRAIN = "#F08C00"
DONE = "#1E6EDC"
AHEAD = "#9AA5B8"                    # the part of the route still to run (DONE: already run)
JUNCTION = "#C0504D"
LIVE_MS = 1000                       # Real time: the time moved on once a second
LOOKUP_MS = 250                      # a train's route is read once the selection has rested this long
STRIP_HEIGHT = 58                    # the strip's height at 100% scaling and normal text size
PICK = "Select a train in the list to see its planned route."
NO_XML = "No Attune XML to read the route from: use Plan XML... (or open one in the track map)."
LIVE_TIP = ("Run the train through its journey at real speed (a second each second) from the time shown. Move the "
            "slider, click the strip or pick a timing point to choose the time; it carries on from there.")
FOLLOW_TIP = ("Open the track map at the place the train is, and move the map with it from place to place as "
              "the time moves (Play, or Real time there).")
XML_TIP = ("The Attune XML the route is read from: the comparison's own XML when the task has one, else the one "
           "chosen here, else the track map's.")


def hhmm(t: Optional[int]) -> str:
    from rstools.trackmap.route import clock
    return "" if t is None else clock(t)


# ------------------------------------------------------------------------------------------------------ which XML
def task_xml_files(mode: str, boxes: Dict[str, str]) -> Dict[str, str]:
    """The task's own Attune XMLs that are there: {'xa': the original's first, 'xb': the updated's first}."""
    got: Dict[str, str] = {}
    for key in ("xa", "xb"):
        if any(sp[0] == key for sp in FILES[mode]):
            paths = [p for p in _split(boxes.get(key, "")) if p.lower().endswith(".xml") and os.path.isfile(p)]
            if paths:
                got[key] = paths[0]
    return got


def task_xmls(mode: str, boxes: Dict[str, str]) -> Optional[Tuple[str, str]]:
    got = task_xml_files(mode, boxes)
    return (got["xa"], got["xb"]) if "xa" in got and "xb" in got else None


def route_xml(own: Dict[str, str], chosen: str, trackmap: str) -> str:
    """The XML to read a route from: the task's own (updated first), else the one chosen in the pane, else the track
    map view's."""
    for key in ("xb", "xa"):
        if own.get(key):
            return own[key]
    for path in (chosen, trackmap):
        if path and os.path.isfile(path):
            return path
    return ""


def map_xml(files: Dict[str, List[str]]) -> str:
    """The XML the track map view opens with from Side by side: the newer one compared, when there is one."""
    xmls = [p for k in ("xb", "xa") for p in files.get(k, []) if p.lower().endswith(".xml") and os.path.isfile(p)]
    return xmls[0] if xmls else ""


def lookup_problem(label: str, code: str, xml: str) -> str:
    """Why no route can be read for a row ('' when it can)."""
    if not code:
        return f"'{label}' is not a train (no headcode), so it has no route."
    if not xml:
        return NO_XML
    return ""


# ------------------------------------------------------------------------------------------------------ the table
def table_rows(route) -> List[Tuple[Tuple[str, ...], bool]]:
    """Each timing point's row (the COLUMNS' values) and whether it is a junction."""
    out: List[Tuple[Tuple[str, ...], bool]] = []
    last = len(route.points) - 1
    for i, p in enumerate(route.points):
        note = []
        if i == 0:
            note.append("Starts")
        elif i == last:
            note.append("Terminates")
        elif not p.stops:
            note.append("Junction (pass)" if p.junction else "Pass")
        elif not p.passenger:
            note.append("Operational stop")
        if p.junction and p.stops:
            note.append("Junction")
        if p.gap:
            note.append("no leg in the XML from the point before")
        if p.estimated:
            note.append("time estimated (not in the XML)")
        dep = p.dep if i < last else None
        arr = p.arr if i > 0 and p.stops else None
        mark = "~" if p.estimated else ""
        out.append(((p.name, mark + hhmm(arr) if arr is not None else "",
                     mark + hhmm(dep) if dep is not None else "", p.plat, given_line(p), p.path, ", ".join(note)),
                    bool(p.junction)))
    return out


def row_states(route, t: int) -> Tuple[List[str], int]:
    """Each row's state at t ('now', 'past' or ''), and the row to keep in sight."""
    w = route.where(t)
    out = []
    for i, _p in enumerate(route.points):
        if i == w.index and w.state in ("at", "moving") or (w.state == "before" and i == 0):
            out.append("now")
        elif i < w.index or w.state == "after" or (w.state == "moving" and i <= w.index):
            out.append("past")
        else:
            out.append("")
    return out, min(w.next, len(route.points) - 1)


def in_motion(route, t: int) -> bool:
    return route.where(t).state in ("at", "moving")


def status_text(route, t: int, live: bool, day: Optional[int]) -> str:
    """The line under the route: where the train is, its junctions and notes (and, in real time, a day it does not
    run on)."""
    jn = route.junctions()
    via = ""
    if jn:
        via = "  Junctions: " + ", ".join(p.name + (f" ({given_line(p)})" if given_line(p) else "") for p in jn[:8])
        via += f" and {len(jn) - 8} more" if len(jn) > 8 else ""
    runs = ""
    if live and day is not None and not route.runs(day) and not (route.end > 86400 and route.runs((day - 1) % 7)):
        from rstools.days import DAY_NAMES
        runs = f"Does not run on {DAY_NAMES[day]} (runs {route.days_text()}). "
    notes = ("  Note: " + "; ".join(route.notes) + ".") if route.notes else ""
    return runs + route.describe(t) + via + notes


def title_text(route) -> str:
    units = " + ".join(route.units)
    fleets = ", ".join(route.fleets)
    return route.label() + (f"   Units: {units}" if units else "") + (f" ({fleets})" if fleets else "")


def slider_range(route) -> Tuple[int, int]:
    return route.start - 600, route.end + 600


def start_time(route, t: int) -> int:
    lo, hi = slider_range(route)
    return route.start if not lo <= t <= hi else t


def step_time(route, t: int, direction: int) -> Optional[int]:
    """The previous / next timing point's time from t (None at an end)."""
    times = sorted({p.first for p in route.points})
    nxt = [x for x in times if x > t][:1] if direction > 0 else [x for x in times if x < t][-1:]
    return nxt[0] if nxt else None


def live_step(route, t: int, gone: int) -> int:
    """Real time: the time moved on by the seconds gone (run on to just after it arrives, then wait there)."""
    return t + gone if t < route.end + 600 else t


def map_day(route, day: Optional[int]) -> Optional[int]:
    """The day the track map shows the train on: the pane's day when it runs then, else its first day."""
    return day if day is not None and route.runs(day) else (min(route.days) if route.days else None)


# ------------------------------------------------------------------------------------------------------ the strip
@dataclass
class Strip:
    """What the strip draws, in its own pixels: the line ahead and the part run, each point's marker, the names
    (above or below, those that fit), and the train."""
    y: float                          # the markers' and train's height (the strip's middle)
    line_y: float                     # the line's height in the strip
    ahead: Tuple[float, float]
    done: Tuple[float, float]
    done_colour: str
    markers: List[Tuple[str, float, bool]] = field(default_factory=list)   # (kind, x, end): stop, pass, junction
    names: List[Tuple[str, float, float, str, bool]] = field(default_factory=list)   # (text, x, y, align, junction)
    train: Optional[float] = None


def strip_x(route, t: float, x0: float, x1: float) -> float:
    span = max(route.end - route.start, 1)
    return x0 + (x1 - x0) * (t - route.start) / span


def strip_layout(route, t: int, width: float, height: float, char: float, op: Optional[str]) -> Strip:
    """The strip for a route at t: `char` is half a character's width in the strip's font."""
    from rstools.trackmap.operators import colour
    w = max(width, 200)
    x0, x1 = 16.0, w - 16.0
    y = float(int(height / 2)) if height > 20 else 30.0
    now = max(route.start, min(route.end, t))
    out = Strip(y, 30.0, (x0, x1), (x0, strip_x(route, now, x0, x1)), colour(op, DONE))
    last_end = {-1: -1e9, 1: -1e9}                     # names above (-1) and below (1): where the last one ended
    side = -1
    gap = max(15, int(char * 4))
    for i, p in enumerate(route.points):
        x = strip_x(route, p.first if p.stops else p.time, x0, x1)
        end = i in (0, len(route.points) - 1)
        out.markers.append(("junction" if p.junction and not p.stops else "stop" if p.stops else "pass", x, end))
        if not (p.stops or p.junction):
            continue
        text = p.name if len(p.name) <= 22 else p.name[:21] + "…"
        half = len(text) * char
        align, lx = "centre", x                        # the first and last names kept inside the strip
        if x - half < 2:                               # (align: where x is on the name - its left, right or centre)
            align, lx = "left", 2
        elif x + half > w - 2:
            align, lx = "right", w - 2
        left = lx if align == "left" else lx - 2 * half if align == "right" else lx - half
        for s in (side, -side):                        # where it fits: above or below, else left out
            if left > last_end[s] + 4 or end:
                out.names.append((text, lx, y + s * gap, align, bool(p.junction and not p.stops)))
                last_end[s] = left + 2 * half
                side = -s
                break
    where = route.where(t)
    if where.state in ("at", "moving") or where.state == "before" and t >= route.start - 600:
        out.train = strip_x(route, now, x0, x1)
    return out


def strip_time(route, x: float, width: float) -> int:
    """The time at a click on the strip."""
    w = max(width, 200)
    frac = (x - 16) / max(w - 32, 1)
    return int(route.start + frac * (route.end - route.start))


# ------------------------------------------------------------------------------------------------------ the menu
@dataclass
class MenuItem:
    label: str
    action: str = ""                 # 'route', 'show', 'follow', 'compare', 'choose', 'confirm', 'copy_name',
    enabled: bool = True             # 'copy_differences', 'next', 'previous'; '' for a divider
    separator: bool = False


def list_menu(item, confirmed: bool, xml: str, own_xmls: bool, placed: bool = False,
              route: bool = True) -> List[MenuItem]:
    """The train list's right-click menu for a row: its route, the track map, confirming and copying. `placed`:
    some of the task's items say where they are (LiveItem.where), so they can be marked on the network. `route`:
    the task offers the Train route (choices.route_shown), else its item is greyed."""
    from rstools.trackmap.route import item_hint
    code = item_hint(item.label, item.key)[0]
    name = code or "this row"
    out = [MenuItem(f"Show {name}'s planned route", "route", bool(code) and route),
           MenuItem(f"Show {name} on the track map", "show", bool(code and xml)),
           MenuItem(f"Follow {name} on the track map", "follow", bool(code and xml)),
           MenuItem(f"Compare {name}'s two versions on the track map", "compare", bool(code or any(item.versions)))]
    if code and not own_xmls and not any(item.versions):
        out.append(MenuItem("Choose the two XMLs to compare...", "choose"))
    if placed:
        out.append(MenuItem("Show where the differences are on the network", "marks"))
    out += [MenuItem("", separator=True),
            MenuItem("Take off the confirmed mark" if confirmed else f"{TICK} Mark as confirmed", "confirm"),
            MenuItem("Copy the train's name", "copy_name"), MenuItem("Copy the differences", "copy_differences"),
            MenuItem("", separator=True), MenuItem("Next difference (F3)", "next"),
            MenuItem("Previous difference (Shift+F3)", "previous")]
    return out


def differences_text(item) -> str:
    """The train's differences as copied (the window cleans it, as all copied text, with fsutil.clean_cell)."""
    return "\n".join([f"{item.label}: {item.status} ({item.group})"] + list(item.notes))


def compare_notes(item) -> List[str]:
    return [item.status] + list(item.notes) if item.status else list(item.notes)


def version_names(item) -> Tuple[str, str]:
    return tuple(item.names) if len(item.names) == 2 else ("Original", "Updated")     # type: ignore[return-value]


# ------------------------------------------------------------------------------------------------------ own window
MIN_VISIBLE = (160, 60)                # px of the window that must be on a screen for a saved place to be used
DEFAULT_SIZE = (1500, 920)             # the list, details, notes and buttons in sight (UI-8)
GEOMETRY = re.compile(r"^(\d+)x(\d+)\+(-?\d+)\+(-?\d+)$")     # as 'wm geometry' gives it: '1200x800+-1920+0'


def parse_geometry(text: str) -> Optional[Tuple[int, int, int, int]]:
    """(width, height, x, y) of a 'WxH+X+Y' geometry (X / Y are negative, '+-1920', on a monitor left of / above
    the main one), or None."""
    m = GEOMETRY.match((text or "").strip())
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))


def fit_geometry(saved: str, desktop: Tuple[int, int, int, int], screen: Tuple[int, int],
                 monitors: Sequence[Tuple[int, int, int, int]] = (), default: Tuple[int, int] = DEFAULT_SIZE) -> str:
    """The geometry to open the window at: `saved` when enough of it is on the desktop (x, y, width, height of
    every monitor together) - and, given the `monitors` (left, top, right, bottom of each), when its title bar is
    on one of them (monitors of different sizes leave parts of the desktop no monitor shows) - otherwise a
    default size centred on the main screen (width, height). A saved window larger than the monitor its title bar is
    on (saved on a bigger screen) is made to fit it, moved where needed so all of it shows."""
    g = parse_geometry(saved)
    dx, dy, dw, dh = desktop
    if g:
        w, h, x, y = g
        seen_w = min(x + w, dx + dw) - max(x, dx)
        seen_h = min(y + h, dy + dh) - max(y, dy)
        on_one = not monitors or any(min(x + w, r) - max(x, left) >= MIN_VISIBLE[0] and top <= y < bottom - 20
                                     for left, top, r, bottom in monitors)
        if w >= 200 and h >= 150 and seen_w >= MIN_VISIBLE[0] and seen_h >= MIN_VISIBLE[1] and y >= dy and on_one:
            left, top, right, bottom = next(((a, b, c, d) for a, b, c, d in monitors
                                             if min(x + w, c) - max(x, a) >= MIN_VISIBLE[0] and b <= y < d - 20),
                                            (dx, dy, dx + dw, dy + dh))
            w, h = min(w, right - left), min(h, bottom - top)
            x, y = min(max(x, left), right - w), min(max(y, top), bottom - h)
            return f"{w}x{h}+{x}+{y}"
    sw, sh = screen
    w, h = min(default[0], sw - 40), min(default[1], sh - 80)
    return f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}"

