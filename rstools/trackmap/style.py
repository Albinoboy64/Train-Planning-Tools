"""How the track map is drawn (no window code): its colours, speeds and Show ticks, and the rules for sizes and
places that depend on the zoom. The window (tpt_qt.trackmap) draws from here."""
from __future__ import annotations

import math
from typing import Dict, Optional, Tuple

COLOURS = {"running": "#6E6E80", "siding": "#5DAA45", "points": "#C0504D", "platform": "#A6469A"}
UNIT = ("#1E6EDC", "#5B9BF0")                    # units of one train, alternately
OVER = "#D83A3A"                                 # longer than its road
PICKED = "#F08C00"
TEXT = "#14213D"
MAP_TEXT = "#8A8A8A"
TRACK_TEXT = "#5E6A80"                           # signal and points numbers beside a train
GHOST = "#B4BCCB"                                # the original version of a train compared (drawn under, pale)
GHOST_LINE = "#5E6A80"
SIGNAL_MARK = "#5E6A80"                          # a signal named on the page (Show > Signals, points and crossings):
                                                 # slate, so red and green mean only what Live trains has heard
POINTS_MARK = "#7D3C98"                          # ... a set of points
CROSSING_MARK = "#D68910"                        # ... a level crossing
PLATFORM_NET = "#A569BD"                         # a platform's outline on the network (OpenStreetMap)
POSSESSION_ON = "#E0A030"                        # a Section 4 possession in force at the time shown (network)
POSSESSION_CLASH = "#D0342C"                     # ... with a train of the plan running through it
LEADER = "#9AA5B8"                               # the line from a label placed away to its train
LABEL_EDGE = "#C8CFDA"
ROAD_BADGE = ("#EEF3E9", "#5DAA45", "#2F6B1F")    # a counted road's number: fill, edge, text
DEPOT = "#1B3A8A"                                # a depot's unit count
SPEEDS = {"1 min / s": 60, "5 min / s": 300, "15 min / s": 900}
REAL_TIME = "Real time"             # a speed too: a second of the day each second, from the time shown
SPEED_CHOICES = [REAL_TIME] + list(SPEEDS)
SHOW = (("headcodes", "Headcodes", True), ("diagrams", "Diagrams", True), ("types", "Unit types", True),
        ("times", "Times", False), ("length", "Cars, not units", False), ("alltext", "All map text", False),
        ("operators", "Operator colours", True), ("moving", "Trains between stations", True),
        ("bigtrains", "Larger trains", False), ("mapkey", "Network: key to the colours and marks", True),
        ("otherops", "Other operators", True), ("overview", "Overview and zoom buttons", True),
        ("signs", "Signals, points and crossings", True), ("original", "The page as drawn, under the map", False),
        ("netdetail", "Network: railway details when zoomed in (every track, platforms and mileposts)", True),
        ("planlines", "Network: the plan's lines (wide where busy)", True),
        ("background", "Network: background map (coast, towns, rivers, roads, place names)", True),
        ("tph", "Network: trains in their busiest hour", False),
        ("possessions", "Network: Section 4 possessions", False),
        ("seats", "Network: seats through the day", False),
        ("crowding", "Network: how full the plan's trains are (the last crowding check)", False),
        ("speedps", "Network: line speeds", False),
        ("speedmu", "Network: line speeds for EMUs", False),
        ("speedeps", "Network: line speeds for tilting trains (EPS)", False),
        ("gradients", "Network: gradients", False),
        ("electric", "Network: electrified lines (overhead line or third rail)", False),
        ("signalling", "Network: lines signalled both ways", False),
        ("spacing", "Network: signals by the distance to the next one", False),
        ("curves", "Network: tight curves", False),
        ("stabling", "Network: units stabled overnight", False),
        ("liveoperators", "Live trains: colour the trains by operator (not lateness)", False),
        ("livesignals", "Live trains: signals on the network (red or green, where learned)", True),
        ("livetrack", "Live trains: occupied track circuits in red (track diagrams and network, where learned)", False),
        ("liveplan", "Live trains: the plan's trains too, faint under the real ones", False),
        ("livesmooth", "Live trains: move smoothly between reports (estimated)", False),
        ("tails", "Network: trains' tails (where each has just been)", True),
        ("livetsr", "Live trains: temporary speed restrictions", True),
        ("nationallines", "Network: trains in their busiest hour, every operator (Network Rail's timetable)",
         False))
SHOW_SECTIONS = (("Every map", ("headcodes", "diagrams", "types", "times", "length", "operators", "moving", "otherops",
                                "bigtrains", "overview")),
                 ("Track diagram pages", ("alltext", "original")),
                 ("Network", ("mapkey", "netdetail", ">signs", "planlines", "background", "tails",
                              "~Colour the lines by", ">tph", ">nationallines", ">seats", ">crowding",
                              "~Line details, one at a time", ">speedps", ">speedmu", ">speedeps", ">gradients",
                              ">electric", ">signalling", ">spacing", ">curves",
                              "~From the plan", ">possessions", ">stabling")),
                 ("Live trains", ("livesmooth", "liveplan", "liveoperators", "livesignals", "livetrack", "livetsr")))
"""The Show menu's sections (Q-023, stage 12, as drawn): in a section, '~Words' is a small heading and '>key' a
tick set in under the one before it (Signals, points and crossings also acts on the track diagram pages)."""
INDENT = "\u2003\u2003"               # (two em spaces: a menu has no indent of its own)


def show_items(section_keys):
    """A section's items as (kind, key or words, indented): kind 'heading' or 'tick'."""
    out = []
    for item in section_keys:
        if item.startswith("~"):
            out.append(("heading", item[1:], False))
        else:
            out.append(("tick", item.lstrip(">"), item.startswith(">")))
    return out


OVERLAYS = ("speedps", "speedmu", "speedeps", "gradients", "electric", "signalling", "spacing",
            "curves")                                    # one at a time: ticking one clears the others


def show_label(label: str) -> str:
    """A Show tick's words under its section, without the 'Network: ' or 'Live trains: ' its section says."""
    for start in ("Network: ", "Live trains: "):
        if label.startswith(start):
            rest = label[len(start):]
            return rest[:1].upper() + rest[1:]
    return label


def mixed(a: str, b: str, f: float) -> str:
    """The colour a moved a fraction f of the way to b ('#RRGGBB')."""
    pairs = ((int(a[i:i + 2], 16), int(b[i:i + 2], 16)) for i in (1, 3, 5))
    return "#" + "".join(f"{round(x + (y - x) * f):02X}" for x, y in pairs)


TPH_COLOURS = ("#8FB3D9", "#3F7CB8", "#E0902F", "#C0392B")    # up to 2, 3-4, 5-8, more than 8 trains an hour
ORIGINAL_PX = 4096                               # the page as drawn: this many pixels across (sharp to ~5 px a point)
ORIGINAL_LINES = 0.35                            # ... with the map's own lines this opaque over it
SIGNS_FROM = 2.5                                 # screen pixels per page point: signals and points shown from here
#                                                  (closer in than a whole page: a page's 2,000 numbers would crowd it)
DAY_MODE, NIGHT_MODE = "Through the day", "Overnight berthing"


LARGER = 1.4                                     # Show > Larger trains: trains this much bigger


def bar_width(k: float, large: bool = False) -> int:
    """A unit's bar width in pixels at zoom k (Show > Larger trains: wider)."""
    width = max(5, min(10, int(3 * k)))
    return round(width * LARGER) if large else width


def train_radius(k: float, large: bool = False) -> float:
    """A train's marker on the network (radius in pixels) at zoom k (pixels per 100 m): small zoomed right out, so
    they do not pile up, and larger as the map is zoomed in (Show > Larger trains: bigger still)."""
    r = 3.5 if k < 0.8 else 5.0 if k < 2.5 else 6.0 if k < 5.0 else 7.0
    return r * LARGER if large else r


def map_font_size(size: float, k: float) -> float:
    """The map's own text at its size on the page as now zoomed, never too small to read nor larger than the
    trains' labels (pixels, unrounded: the size a name grows to smoothly while the map zooms)."""
    return max(7.0, min(13.0, (size or 4.5) * k * 1.1))


def map_font_px(size: float, k: float) -> int:
    """map_font_size in whole pixels: the size the name is written at once the map settles."""
    return round(map_font_size(size, k))


def badge_spot(p0: Tuple[float, float], p1: Tuple[float, float], gap: float = 12.0) -> Tuple[float, float]:
    """Where a counted road's 'Rd N' badge goes: just past the road's stop end (screen points)."""
    (x0, y0), (x1, y1) = p0, p1
    d = max(math.hypot(x1 - x0, y1 - y0), 1.0)
    return x0 - (x1 - x0) / d * gap, y0 - (y1 - y0) / d * gap


def unit_colours(operator: Optional[str]) -> Tuple[str, str]:
    """The two shades an operator's units are drawn in, alternately (the app's blues for none)."""
    from .operators import shades
    return shades(operator, UNIT)


def operator_of(stand, cache: Dict[tuple, Optional[str]]) -> Optional[str]:
    """The operator a unit's train is run by (fleet, unit, headcode), worked out once each."""
    from .operators import operator_of as find
    key = (stand.fleet, stand.unit, (stand.leaves_as or stand.arrived_as)[:4])
    if key not in cache:
        cache[key] = find(*key)
    return cache[key]


def default_show() -> Dict[str, bool]:
    return {key: on for key, _label, on in SHOW}


def show_flags(saved: Dict[str, bool]) -> Dict[str, bool]:
    """The Show ticks as saved, with any not saved yet at their default."""
    flags = default_show()
    flags.update({k: v for k, v in saved.items() if k in flags and isinstance(v, bool)})
    return flags


# the map in dark mode (the Qt window): the page dark grey, its track and names lighter, trains as they are
DARK = {"background": "#1E1E1E", "running": "#A5A5B8", "siding": "#7CC864", "points": "#E07A77",
        "platform": "#C77CC0", "map_text": "#9A9A9A", "track_text": "#9AA6BC", "label": "#2B2B2B",
        "label_text": "#F0F0F0", "label_edge": "#5A5A5A"}
LIGHT = {"background": "#FFFFFF", **COLOURS, "map_text": MAP_TEXT, "track_text": TRACK_TEXT, "label": "#FFFFFF",
         "label_text": TEXT, "label_edge": LABEL_EDGE}


def arrow_head(body, front, gap: float, size: float = 7.0):
    """A chevron just ahead of a moving train's front dot, pointing the way it goes (along the last part of its
    body to its front): its three points on screen, or None when the way cannot be told."""
    import math
    fx, fy = front
    back = next(((x, y) for x, y in reversed(list(body)) if math.hypot(fx - x, fy - y) > 1.0), None)
    if back is None:
        return None
    dx, dy = fx - back[0], fy - back[1]
    n = math.hypot(dx, dy)
    ux, uy = dx / n, dy / n
    tip = (fx + ux * (gap + size), fy + uy * (gap + size))
    base = (fx + ux * (gap + 1), fy + uy * (gap + 1))
    return [(base[0] - uy * size * 0.6, base[1] + ux * size * 0.6), tip,
            (base[0] + uy * size * 0.6, base[1] - ux * size * 0.6)]
