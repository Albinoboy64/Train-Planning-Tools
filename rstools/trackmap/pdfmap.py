"""Reading a track diagram PDF (vector drawings such as Network Rail's route track diagrams) into its track layout:
each page's tracks as lines with their kind (running line, siding, crossover, platform edge), and its text labels
with where they are (road and platform names, signal numbers, the page name and station names).

The PDF is read once, in a helper process (PDFium is native code), and what is kept is small: it is saved in the
app's data folder, so the map itself is never copied or shipped. Nothing here assumes one publisher: tracks are
told apart by their colour, which the caller can change (KINDS)."""
from __future__ import annotations

import gzip
import json
import math
import os
import re
import threading
from collections import Counter, OrderedDict
from functools import cached_property
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, FrozenSet, List, Mapping, Optional, Sequence, Tuple
from rstools.plainerror import because, sentence

Point = Tuple[float, float]

# colour (r, g, b) -> kind of line, as the route track diagrams draw them
KINDS: Dict[Tuple[int, int, int], str] = {
    (66, 48, 146): "running",        # running lines (blue)
    (106, 109, 110): "running",      # running lines (grey)
    (109, 110, 112): "running",
    (90, 92, 93): "running",         # running lines (dark grey)
    (99, 188, 70): "siding",         # sidings and depot roads (green) - also signal symbols, told apart by length
    (132, 194, 120): "siding",       # sidings and shed roads (light green, e.g. Littlehampton)
    (199, 46, 31): "points",         # crossovers and points (red)
    (166, 70, 154): "platform",      # platform edges (purple)
}
RED_DD_LINE = 60.0                   # a level thin red dash-dot line this long may be a line of track (_red_gaps)
THIN_BAND = 2.5                      # a filled shape whose every point is this near one straight line is a band
MIN_TRACK = 12.0                     # points: shorter lines are symbols (signals, buffer stops), not track
BOUNDARY_TEXT = 3.2                  # names this small, one over the other: a control boundary's workstations
FRAME = 40.0                         # a purple shape this deep both ways is a frame round part of a page, not a
                                     # platform (long and thin)
FORMAT = 30                          # how kept maps are read: older ones are read again from their PDF when it is
                                     # still where it was (2: lines told apart by colour family, not exact colour;
                                     # 4: text written in runs over each other read in order, crossover ends joined;
                                     # 5: the Wessex book's lines drawn as filled bands, and its red bays;
                                     # 6: crossovers in two halves or ending beside their lines, tunnels joined;
                                     # 7: words the PDF broke off rejoined, a thin-line book's pages with few
                                     # lines read as its others, roads drawn in pale red, platform boxes kept
                                     # closed, a platform named on two lines; 8: route bands over thin lines
                                     # left out, bands carrying on a drawn line kept (Havant), a line's last
                                     # short stroke carrying it on (Victoria); 9: a straight band drawn as
                                     # two triangles read as its line (Streatham), the EM book's black dash-dot
                                     # lines read as running lines; 10: fine red dotted sidings, one road
                                     # each (Letchworth EMU Sidings); 11: shorter red roads with a road's
                                     # name along them (Stewarts Lane's berthing sidings); 12: an island's
                                     # platform labels run together or staggered ('P 1P 2') split, each at
                                     # its own height; 13: the WCML book's dotted sidings, a road's name
                                     # written a word a line made one label; 14: the Wessex book's curves
                                     # drawn in short band pieces joined on to their lines; 15: a long
                                     # level band carrying on a line (West Croydon's Up Wallington); 16:
                                     # tunnels between band-drawn lines (Clayton, Dover); 17: curves in
                                     # the Wessex book's blue (0, 0, 255) pieces; 18: and grey (153);
                                     # 19: a stroked path of several parts read as a line each;
                                     # 20: each book read as its drawing family, by that family's
                                     # style rules only: FAMILY_RULES; 21: frames,
                                     # boundaries, strip axes, connector circles and the
                                     # lines of a map of the pages left out; 22: thin red
                                     # dash-dot lines read as running lines, LNE 11;
                                     # 23: bridge marks and signal lamps left out;
                                     # 24: boxes of notes drawn as platforms and RRV
                                     # arrows left out; 25: the strip books' red
                                     # platform blocks read as platforms; 26: brackets at
                                     # the page's side and small closed line symbols left out;
                                     # 27: green lines passing over the lines left out;
                                     # 28: each map notes its family's FAMILY_FORMAT;
                                     # 29: a page drawn twice in its book read once;
                                     # 30: tracks drawn dashed noted so)


def hue_kind(rgb: Tuple[int, int, int]) -> Optional[str]:
    """A thin line's kind by its colour family, for pages drawn in other shades than KINDS (Sussex 39's green
    (73, 183, 73), blue (0, 120, 190), red (241, 51, 56)): green sidings, red points, purple platforms, blue or mid
    grey running lines. Black, white, yellow and the like are not track."""
    r, g, b = rgb
    hi, lo = max(rgb), min(rgb)
    if hi - lo < 14:
        return "running" if 95 <= hi <= 170 else None          # mid grey (black is text and frames)
    if g > r + 40 and g > b + 30 and g >= 120:
        return "siding"
    if r >= 150 and r - g >= 90 and r - b >= 80:
        return "points"
    if r >= 120 and b >= 100 and g <= 110 and r - g >= 50 and b - g >= 40:
        return "platform"
    if b >= 120 and b > r + 50 and b > g + 30:
        return "running"
    return None


class TrackMapError(Exception):
    pass


@dataclass
class Track:
    kind: str
    pts: List[Point]                 # page points, origin top left
    dashed: bool = False             # drawn dashed or dotted in the book (a dotted siding, a line in a tunnel...)

    @property
    def length(self) -> float:
        return sum(math.dist(a, b) for a, b in zip(self.pts, self.pts[1:]))


@dataclass
class Label:
    text: str
    x: float                         # centre, page points from the top left
    y: float
    size: float = 0.0                # height of the text


@dataclass
class MapPage:
    index: int                       # page in the PDF (0 = first)
    width: float
    height: float
    title: str = ""                  # 'Sussex 25'
    tracks: List[Track] = field(default_factory=list)
    labels: List[Label] = field(default_factory=list)
    codes: Dict[str, Point] = field(default_factory=dict)     # TIPLOC -> where the page names it
    aliases: List[Tuple[Point, str]] = field(default_factory=list)  # (a pointer's place, a place its lines also lead
    #                                                                 to: fixes 'exit')

    @cached_property
    def texts(self) -> List[str]:
        """Each label's text as place names are compared (norm_place)."""
        return [norm_place(lb.text) for lb in self.labels]

    @cached_property
    def blob(self) -> str:
        """Every label as words between spaces, one per line (to find a name among them quickly)."""
        return "\n".join(" " + " ".join(re.split(r"[^a-z0-9]+", t)) + " " for t in self.texts)

    @cached_property
    def panels(self) -> List[bool]:
        """For each label, whether it names a signalling panel or workstation, or a depot, not the station drawn
        there ('Three Bridges' over '"T"' and 'Panel 6'; 'Dorking' over '"CBK"'; 'Gillingham' over '(Carriage
        Servicing Depot)'): such a name is written in large text on other stations' pages. So too two names in tiny
        text one over the other: the workstations either side of a control boundary ('Peterborough' over
        'Huntingdon' between the lines on LNE 40, a page with neither station)."""
        under = [lb for lb in self.labels if _PANEL_NEXT.match(lb.text) or _PANEL_ABOVE.match(lb.text)]
        tiny = [lb for lb in self.labels if 0 < lb.size < BOUNDARY_TEXT and re.fullmatch(r"[A-Za-z][A-Za-z .'&-]{3,}",
                                                                                          lb.text.strip())]
        stacked = {id(lb) for lb in tiny for o in tiny if o is not lb and abs(o.x - lb.x) < 4
                   and 0 < abs(o.y - lb.y) <= 2.5 * lb.size}
        return [(bool(under) and panel_name(under, lb)) or id(lb) in stacked for lb in self.labels]

    @cached_property
    def headings(self) -> List[str]:
        """The largest station-style names on the page (e.g. 'BRIGHTON'), largest first."""
        named = [lb for lb, panel in zip(self.labels, self.panels) if any(c.isalpha() for c in lb.text)
                 and len(lb.text) > 3 and lb.text != self.title and not panel]
        named.sort(key=lambda lb: -lb.size)
        return [lb.text for lb in named[:4]]


def _spine(pts: List[Point]) -> List[Point]:
    """A thin filled band (a line drawn as a narrow shape) as the line along one of its edges. A straight band drawn
    as two triangles in one shape, not closing on its first point (Streatham's Up Brighton Slow, Sussex 6), is the
    line between its two farthest points (its outline would run there and back)."""
    if len(pts) >= 4 and math.dist(pts[0], pts[-1]) <= 1.0:
        far = max(range(len(pts)), key=lambda i: math.dist(pts[0], pts[i]))
        return pts[:far + 1]
    if len(pts) >= 4:
        a = max(pts, key=lambda p: math.dist(pts[0], p))
        b = max(pts, key=lambda p: math.dist(a, p))
        if math.dist(a, b) > 0 and all(_seg_gap(p, a, b) <= THIN_BAND for p in pts):
            return [a, b] if (a[0], a[1]) <= (b[0], b[1]) else [b, a]
    return pts


def _same_line(a: List[Point], b: List[Point]) -> bool:
    """Two drawings of one track: their ends within a couple of points of each other (either way round)."""
    return ((math.dist(a[0], b[0]) < 2.5 and math.dist(a[-1], b[-1]) < 2.5)
            or (math.dist(a[0], b[-1]) < 2.5 and math.dist(a[-1], b[0]) < 2.5))


class _SameLines:
    """Whether a line is already among `tracks` (`_same_line` with a track of its kind), looked up in a grid of the
    tracks' ends rather than against every track, so a page of thousands of lines is not read pair by pair
    (IMP-17). Tracks appended to the list are taken in as it grows; it must not be changed otherwise."""
    CELL = 2.5                                   # _same_line's ends are under 2.5 pt apart: a neighbouring cell

    def __init__(self, tracks: List[dict]):
        self.tracks, self.seen = tracks, 0
        self.grid: Dict[Tuple[str, int, int], List[int]] = {}

    def _cell(self, p: Point) -> Tuple[int, int]:
        return math.floor(p[0] / self.CELL), math.floor(p[1] / self.CELL)

    def has(self, kind: str, pts: List[Point]) -> bool:
        while self.seen < len(self.tracks):
            tr = self.tracks[self.seen]
            for end in {self._cell(tr["pts"][0]), self._cell(tr["pts"][-1])}:
                self.grid.setdefault((tr["kind"],) + end, []).append(self.seen)
            self.seen += 1
        cx, cy = self._cell(pts[0])
        return any(_same_line(self.tracks[i]["pts"], pts) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                   for i in self.grid.get((kind, cx + dx, cy + dy), ()))


def _bounds(pts: List[Point]) -> Tuple[float, float]:
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return max(xs) - min(xs), max(ys) - min(ys)


def _colour(get, raw):
    import ctypes
    r, g, b, a = (ctypes.c_uint() for _ in range(4))
    return (r.value, g.value, b.value) if get(raw, *(ctypes.byref(v) for v in (r, g, b, a))) else None


def _pastel(stroke) -> bool:
    """A light colour (the pale yellow No TCODS bars of the Sussex and Wessex books, (249, 237, 148))."""
    r, g, b = stroke
    return min(r, g, b) >= 140 and (r + g + b) / 3 >= 200


def _strong_yellow(stroke) -> bool:
    """A strong yellow, not pastel: red and green high and close, blue low ((255, 242, 0) No TCODS bars; the LNE
    book's Moorgate lines (246, 225, 17))."""
    r, g, b = stroke
    return min(r, g) >= 180 and abs(r - g) <= 40 and b <= min(r, g) - 80 and not _pastel(stroke)


YELLOW_OVER = 3.0                        # a yellow bar this close along a drawn track lies over it (points)
YELLOW_END = 6.0                         # ...measured this far in from its ends (a crossover touches its lines there)


def _along(pts: List[Point], step: float = 5.0) -> List[Point]:
    """Points every `step` along a line, its ends included."""
    out: List[Point] = []
    for a, b in zip(pts, pts[1:]):
        n = max(1, int(math.dist(a, b) / step))
        out += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(n)]
    return out + [pts[-1]]


def _yellow_lines(tracks: List[dict], yellow: List[List[Point]]) -> None:
    """LOW-144: of the strong-yellow strokes (LOW-115), those mostly away from the tracks already read are lines of
    track and are added as running lines (the LNE book draws its Moorgate branch and crossovers in yellow); the rest
    lie along the tracks - No TCODS bars, a second drawing of a yellow line, or an outline along two lines (the EM
    book's) - and are left out. Measured away from the stroke's ends, as a crossover touches its lines at both ends.
    Longest first, so a bar over a yellow line is still a bar."""
    for pts in sorted(yellow, key=_length, reverse=True):
        drawn = [t["pts"] for t in tracks]
        whole = _length(pts)
        probe, gone = [], 0.0
        for a, b in zip(pts, pts[1:]):
            for q in _along([a, b], 2.0)[:-1]:
                d = gone + math.dist(a, q)
                if YELLOW_END <= d <= whole - YELLOW_END:
                    probe.append(q)
            gone += math.dist(a, b)
        on = sum(1 for q in probe if any(_gap_to(q, d) <= YELLOW_OVER for d in drawn))
        if not probe or on < 0.5 * len(probe):
            tracks.append({"kind": "running", "pts": pts})


ROUTE_BAND = 5.0                         # on a page drawn in thin lines, a coloured stroke this wide marks a route


def _thin_lines(objects) -> int:
    """How many of a page's path objects are lines in KINDS' colours drawn thin (or filled): 20 or more, and the page
    is drawn in thin lines (the Sussex and Kent books), as read_page_layout counts them."""
    import ctypes

    import pypdfium2.raw as R
    n = 0
    for obj in objects:
        raw = obj.raw
        mode, stroked = ctypes.c_int(), ctypes.c_int()
        R.FPDFPath_GetDrawMode(raw, ctypes.byref(mode), ctypes.byref(stroked))
        fill = _colour(R.FPDFPageObj_GetFillColor, raw) if mode.value else None
        stroke = _colour(R.FPDFPageObj_GetStrokeColor, raw) if stroked.value else None
        if (KINDS.get(stroke) if stroke else None) or (KINDS.get(fill) if fill else None):
            lw = ctypes.c_float()
            R.FPDFPageObj_GetStrokeWidth(raw, ctypes.byref(lw))
            n += lw.value < 1.8 or not stroke
    return n


DASH_BARS = 3                            # a dotted line drawn as one shape: at least this many dots
DASH_BAR = (0.4, 2.4)                    # ... each this big across (longer bars are the book's dashed crossovers and
DASH_THICK = 1.3                         # ... goods lines, read as before), at most this thick
DASH_STEP = 4.5                          # ... each at most this far from the next
DASH_LINE = 20.0                         # ... and all of them this long or more


def _dash_bars(parts: List[List[Point]]) -> Optional[List[Point]]:
    """A dotted line drawn as one filled shape made of small dots (each a sub-path) in a row (the WCML book's
    sidings: Bedford's Jowett Sidings): the line through the dots' centres, in order; None when the parts are not
    such dots (letters, symbols, a hatched box, the dashed crossovers and goods lines)."""
    dots: List[Point] = []
    for part in parts:
        if len(part) < 3:
            continue                           # (an empty sub-path between dots)
        size = max(math.dist(p, q) for p in part for q in part)
        area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(part, part[1:] + part[:1]))) / 2
        if not DASH_BAR[0] <= size <= DASH_BAR[1] or area / size > DASH_THICK:
            return None
        dots.append((sum(p[0] for p in part) / len(part), sum(p[1] for p in part) / len(part)))
    if len(dots) < DASH_BARS:
        return None
    first = max(dots, key=lambda p: math.dist(p, dots[0]))      # one end: the dot farthest from any
    first = max(dots, key=lambda p: math.dist(p, first))
    line, rest = [first], [p for p in dots if p is not first]
    while rest:                                # each the nearest dot on
        k = min(range(len(rest)), key=lambda i: math.dist(line[-1], rest[i]))
        if math.dist(line[-1], rest[k]) > DASH_STEP:
            return None
        line.append(rest.pop(k))
    if _length(line) < DASH_LINE:
        return None
    steps = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(line, line[1:]) if math.dist(a, b) > 0.3]
    for (ux, uy), (vx, vy) in zip(steps, steps[1:]):
        if ux * vx + uy * vy < 0.5 * math.hypot(ux, uy) * math.hypot(vx, vy):
            return None                        # turning sharply: not one line
    return [(round(x, 2), round(y, 2)) for x, y in line]


DOT_WIDTH = 0.45      # the finest red dotted sidings (the LNE book's Letchworth EMU Sidings are 0.5 pt)
FINE_SIDING = 40.0    # and their shortest (a short dotted tick by a point machine is not a siding: Anglia)


def _round_dots(raw, width: float) -> bool:
    """A stroke dashed as round dots: every dash and gap as long as the line is wide (a fine dotted siding; red
    points and crossovers are drawn solid or in longer dashes)."""
    import ctypes

    import pypdfium2.raw as R
    n = R.FPDFPageObj_GetDashCount(raw)
    if n <= 0 or n % 2:
        return False
    arr = (ctypes.c_float * n)()
    if not R.FPDFPageObj_GetDashArray(raw, arr, n):
        return False
    return all(abs(v - width) <= 0.1 * width + 0.02 for v in arr)


def _thick_kind(stroke, width: float, length: float, dashed: bool = False, dash_dot: bool = False) -> Optional[str]:
    """Track in the strip-diagram books (East Midlands, LNE, Anglia): thick strokes, coloured by track circuit or
    direction. Thick black lines are crossovers when short, the frames of the strips when long - but dashed, sidings
    (Cambridge's), or dash-dot (`dash_dot`: four or more parts to its dashes), running lines (the EM book's slows at
    Bedford North)."""
    if stroke is None or width < 1.8 or length < MIN_TRACK:
        return None
    r, g, b = stroke
    if min(r, g, b) > 235:
        return None                            # white
    if _pastel(stroke):
        return "pale"                          # the yellow 'No TCODS' bars: not a line of track
    if _strong_yellow(stroke):
        return "pale"                          # the same bars in a strong yellow (255, 242, 0)
    if dashed and max(r, g, b) < 70:
        return "running" if dash_dot else "siding"   # (the EM book's slow lines are drawn dash-dot in black)
    if max(r, g, b) < 70:
        return "points" if length < 120 else None
    if abs(r - g) < 12 and abs(g - b) < 12:
        return "grey" if 95 <= r <= 175 else None      # mid grey: a siding or bay (Kings Lynn), or a grid line
    return "running"


def _band(fill, pts: List[Point]):
    """A filled shape of the WCML book: ('running' / 'points', its centre line) for a thin band - a track coloured by
    track circuit, or a black crossover - 'block' for a red platform block, else None."""
    if len(pts) < 3 or len(pts) > 2000:
        return None
    area = abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))) / 2
    ends = {min(pts), max(pts), min(pts, key=lambda p: p[1]), max(pts, key=lambda p: p[1]),
            min(pts, key=lambda p: p[0] + p[1]), max(pts, key=lambda p: p[0] + p[1]),
            min(pts, key=lambda p: p[0] - p[1]), max(pts, key=lambda p: p[0] - p[1])}
    a, b = max(((p, q) for p in ends for q in ends), key=lambda pq: math.dist(*pq))     # its two ends
    length = math.dist(a, b)
    if length < MIN_TRACK:
        return None
    thick = area / length
    r, g, bl = fill
    if (r, g, bl) == (255, 0, 0) and thick >= 4:
        return "block"
    if thick > 3.5 or min(r, g, bl) > 170:
        return None                                # boxes, notes, white, the pale page grid
    dx, dy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    line = [a, b]
    if max(abs((p[0] - a[0]) * dy - (p[1] - a[1]) * dx) for p in pts) > 5.0:      # (an arrow head at an end)
        return None                                # not a band along one line (a frame, an arrow)
    if max(r, g, bl) < 70:
        return ("points", line) if length < 120 else ("black", line)
    if max(r, g, bl) - min(r, g, bl) < 40:
        return ("grey", line) if 90 <= r <= 165 and thick <= 1.6 else None   # grey: grid, tunnels - or the
    return ("running", line)                                                  # Wessex book's grey lines


BAND_PIECES = {(0, 120, 190), (0, 0, 255), (118, 118, 118), (153, 153, 153)}   # the Wessex book's band colours


FRAME_TICK = 20.0                      # a strip's mileage tick: an upright black band at most this long ...
FRAME_TICKS = 3                        # ... and a strip's frame has at least this many hanging from it


def _strip_frames(black: Sequence[List[Point]], bands: Sequence[dict]) -> Tuple[List[List[Point]], set]:
    """The WCML book's strip frames: a level black band with FRAME_TICKS or more short upright black bands (its
    mileage ticks, '50', '51') hanging from it (LNW 30). (Those frames, the ids of their ticks.)"""
    up = [b for b in bands if b["kind"] == "points" and abs(b["pts"][0][0] - b["pts"][-1][0]) <= 2.0
          and abs(b["pts"][0][1] - b["pts"][-1][1]) <= FRAME_TICK]
    frames: List[List[Point]] = []
    ticks: set = set()
    for pts in black:
        (x0, y0), (x1, y1) = pts[0], pts[-1]
        if abs(y1 - y0) > 3.0:
            continue
        lo, hi = min(x0, x1), max(x0, x1)
        on = [b for b in up if lo - 2 <= b["pts"][0][0] <= hi + 2
              and min(abs(q[1] - (y0 + (y1 - y0) * (b["pts"][0][0] - x0) / ((x1 - x0) or 1.0)))
                      for q in (b["pts"][0], b["pts"][-1])) <= 2.0]
        if len(on) >= FRAME_TICKS:
            frames.append(pts)
            ticks |= {id(b) for b in on}
    return frames, ticks


def _band_piece(fill, pts: List[Point]) -> Optional[List[Point]]:
    """A short thin filled piece (1 to MIN_TRACK long, at most 2.5 thick) in a running line's band colour - the
    Wessex book's blue (0, 120, 190) or mid grey: one piece of a curve drawn in pieces, as its two farthest points
    (joined on to a line's end by _join_pieces); None for anything else."""
    if len(pts) < 3 or len(pts) > 12:
        return None
    r, g, b = fill
    if (r, g, b) not in BAND_PIECES:
        return None
    a, z = max(((p, q) for p in pts for q in pts), key=lambda pq: math.dist(*pq))
    size = math.dist(a, z)
    area = abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(pts, pts[1:] + pts[:1]))) / 2
    if not 1.0 <= size < MIN_TRACK or area / size > 2.5:
        return None
    return [a, z]


RED_ROAD = 100.0                         # a red line at least this long and level is a road, not a set of points
BAND_LINE = 30.0                         # a filled band at least this long may be a line (the Wessex book)


def _level_share(pts: List[Point]) -> float:
    """How much of a line runs level (its stretches within about 3 degrees of across the page)."""
    total = _length(pts)
    flat = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]) if abs(b[1] - a[1]) <= 0.05 * abs(b[0] - a[0]))
    return flat / total if total else 0.0


def _underline(pts: List[Point], labels: List[dict]) -> bool:
    """A level band just under a label, centred under it and not much longer: the label underlined."""
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    if abs(y1 - y0) > 1.5:
        return False
    lo, hi, y = min(x0, x1), max(x0, x1), (y0 + y1) / 2
    for lb in labels:
        half = max(len(lb["text"]) * lb["size"] * 0.4, 1.0)
        centred = lb["x"] - half - 8 <= (lo + hi) / 2 <= lb["x"] + half + 8
        if 0 < y - lb["y"] <= lb["size"] + 4 and centred and hi - lo <= 2.5 * half + 16:
            return True                     # (a heading in two labels, 'SOUTH EASTERN SIDE' '(TVS)', is one line)
    return False


def _grey_box(fill, pts: List[Point]) -> bool:
    """A light grey filled rectangle the size of a platform."""
    r, g, b = fill
    if not (185 <= min(fill) and max(fill) <= 235 and max(fill) - min(fill) < 12) or not 4 <= len(pts) <= 6:
        return False
    w, h = _bounds(pts)
    return w >= 40 and 6 <= h <= 60 or h >= 40 and 6 <= w <= 60


def _red_block(fill, pts: List[Point]) -> bool:
    """A red filled block the size of a platform (the strip books' platforms: (239, 65, 35) on LNE 12), filling most
    of the box round it (a platform with a step in it too)."""
    r, g, b = fill
    if not (r >= 200 and g <= 110 and b <= 80) or len(pts) < 4:
        return False
    w, h = _bounds(pts)
    if not (w >= 30 and 5 <= h <= 40 or h >= 30 and 5 <= w <= 40):
        return False
    area = abs(sum(a[0] * c[1] - c[0] * a[1] for a, c in zip(pts, pts[1:] + pts[:1]))) / 2
    return area >= 0.6 * w * h


def _bezier(p0: Point, p1: Point, p2: Point, p3: Point) -> List[Point]:
    """Points along a cubic Bezier curve after p0 (to p3), a few points apart."""
    n = max(2, min(12, int((math.dist(p0, p1) + math.dist(p1, p2) + math.dist(p2, p3)) / 8)))
    out = []
    for k in range(1, n + 1):
        t = k / n
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t * t, t ** 3
        out.append((round(a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], 2),
                    round(a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1], 2)))
    return out


def _upright(pts: List[Point]) -> bool:
    return abs(pts[0][0] - pts[-1][0]) < 1.5 and all(abs(p[0] - pts[0][0]) < 1.5 for p in pts)


def _ruler(pts: List[Point], blacks: List[List[Point]]) -> bool:
    """A strip's mileage ruler: a line with three or more upright ticks hanging from it."""
    ticks = 0
    for o in blacks:
        if o is pts or not _upright(o):
            continue
        (x0, y0), (x1, y1) = o[0], o[-1]
        along = [(x0 + (x1 - x0) * k / 6, y0 + (y1 - y0) * k / 6) for k in range(7)]     # touching or crossing it
        if any(_seg_gap(q, a, b) < 2.0 for q in along for a, b in zip(pts, pts[1:])):
            ticks += 1
        if ticks >= 3:
            return True
    return False


def _edge(pts: List[Point], width: float, height: float) -> bool:
    """A level line across most of the page near its top or bottom: the frame of the strip diagram."""
    ys = [p[1] for p in pts]
    xs = [p[0] for p in pts]
    return max(ys) - min(ys) < 1.5 and max(xs) - min(xs) > 0.6 * width and (
        min(ys) < 0.12 * height or max(ys) > 0.88 * height)


def _seg_gap(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    d2 = dx * dx + dy * dy
    u = 0.0 if d2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / d2))
    return math.hypot(p[0] - a[0] - u * dx, p[1] - a[1] - u * dy)


def _page_point(rotation: int, w0: float, h0: float):
    """The function turning a point of the page's own space into the page as shown (top left origin), for a page
    stored turned (/Rotate 90 in the strip-diagram books)."""
    if rotation == 90:
        return lambda x, y: (y, x)
    if rotation == 180:
        return lambda x, y: (w0 - x, y)
    if rotation == 270:
        return lambda x, y: (h0 - y, w0 - x)
    return lambda x, y: (x, h0 - y)


@dataclass
class _PathStyle:
    """How one path of a page is drawn (_path_style): its fill and stroke colours, its stroke's width as PDFium
    gave it, and what those make it."""
    fill: Any
    stroke: Any
    kind: Optional[str]
    lw: Any
    hued: bool
    dashed: bool
    red_dd: bool
    plain: bool
    boxed: bool
    dotted: bool
    fine: bool
    ruled: bool


def _path_style(raw, ok: Callable[[str], bool]) -> Optional[_PathStyle]:
    """How a path is drawn and what that makes it (a line of a kind, a filled shape, a dotted or a ruled line);
    None for a path that is none of them. `ok`: whether a style rule is allowed."""
    import ctypes

    import pypdfium2.raw as R
    mode, stroked = ctypes.c_int(), ctypes.c_int()
    R.FPDFPath_GetDrawMode(raw, ctypes.byref(mode), ctypes.byref(stroked))
    fill = _colour(R.FPDFPageObj_GetFillColor, raw) if mode.value else None
    stroke = _colour(R.FPDFPageObj_GetStrokeColor, raw) if stroked.value else None
    kind = (KINDS.get(stroke) if stroke else None) or (KINDS.get(fill) if fill else None)
    lw = ctypes.c_float()
    R.FPDFPageObj_GetStrokeWidth(raw, ctypes.byref(lw))
    hued = False
    if not kind and stroke and 0.3 <= lw.value < 1.8:
        kind = hue_kind(stroke)        # a shade of track colour not in KINDS: used on pages drawn in thin
        hued = kind is not None        # lines only (the strip books' thin lines edge their thick tracks)
    dashed = bool(stroke) and not fill and R.FPDFPageObj_GetDashCount(raw) > 0     # (drawn so: Track.dashed)
    red_dd = (hued and kind == "points" and lw.value >= 0.8 and ok("red_dash_dot")
              and R.FPDFPageObj_GetDashCount(raw) >= 4)
    if red_dd:                         # a thin red dash-dot line: a line of track, not an edge (the LNE
        hued = False                   # book's track-circuit pages: Harringay's lines, LNE 11)
    plain = bool(fill) and not stroke and not kind
    boxed = bool(fill) and bool(stroke) and not kind and lw.value < 1.0      # (a platform block, outlined)
    dotted = (not kind and stroke is not None and 0.8 <= lw.value < 1.8 and R.FPDFPageObj_GetDashCount(raw) > 0
              and (max(stroke) < 70 or hue_kind(stroke) == "points"))       # the strip books' sidings
    fine = (ok("fine_dots") and hued and kind == "points" and DOT_WIDTH <= lw.value < 0.8
            and _round_dots(raw, lw.value))
    if fine:                           # a fine red line of round dots: a siding (Letchworth EMU Sidings)
        kind, hued, dotted = None, False, True
    ruled = (not kind and stroke is not None and max(stroke) < 70 and 1.0 <= lw.value < 1.8 and not fill
             and R.FPDFPageObj_GetDashCount(raw) <= 0)     # black, a little thinner (London Bridge)
    if not kind and not (stroke and lw.value >= 1.8) and not plain and not boxed and not dotted and not ruled:
        return None
    return _PathStyle(fill, stroke, kind, lw, hued, dashed, red_dd, plain, boxed, dotted, fine, ruled)


def _path_points(obj, shown, left: float, bottom: float) -> Tuple[List[Point], List[int]]:
    """A path's points on the page as shown (a curve drawn along it), and where each of its parts starts in them."""
    import ctypes

    import pypdfium2.raw as R
    raw = obj.raw
    m = obj.get_matrix()
    pts: List[Point] = []
    curve: List[Point] = []            # a Bezier segment's two control points, then its end
    starts: List[int] = []             # where each of its parts (sub-paths) starts in pts
    for i in range(R.FPDFPath_CountSegments(raw)):
        seg = R.FPDFPath_GetPathSegment(raw, i)
        x, y = ctypes.c_float(), ctypes.c_float()
        R.FPDFPathSegment_GetPoint(seg, ctypes.byref(x), ctypes.byref(y))
        px, py = m.on_point(x.value, y.value)
        sx, sy = shown(px - left, py - bottom)
        if R.FPDFPathSegment_GetType(seg) == R.FPDF_SEGMENT_MOVETO:
            starts.append(len(pts))
        if R.FPDFPathSegment_GetType(seg) == R.FPDF_SEGMENT_BEZIERTO and pts:
            curve.append((sx, sy))
            if len(curve) == 3:        # drawn along the curve, not through its control points
                pts.extend(_bezier(pts[-1], *curve))
                curve = []
            continue
        curve = []
        pts.append((round(sx, 2), round(sy, 2)))
    if starts and starts[0] != 0:
        starts.insert(0, 0)
    return pts, starts


def _path_parts(whole: List[Point], starts: List[int], style: _PathStyle) -> Optional[List[List[Point]]]:
    """The lines a path is read as: each part of a stroked line of several parts, else the whole of it; None for
    a row of small rings."""
    fill, stroke, kind, dotted, red_dd = style.fill, style.stroke, style.kind, style.dotted, style.red_dd
    rings = [whole[a:b] for a, b in zip(starts, starts[1:] + [len(whole)])] \
        if len(starts) > 1 and stroke and not fill else []          # (filled: a dotted or dashed line)
    if rings and all(len(q) >= 3 and math.dist(q[0], q[-1]) < 0.6 and max(_bounds(q)) < MIN_TRACK
                     for q in rings):
        return None                    # a row of small rings: a signal's lamps (Kent 3, drawn green)
    split = (bool(stroke) and not fill and not dotted and len(starts) > 1
             and (kind not in ("platform", "points") or red_dd))
    return _parts(whole, starts) if split else [whole]


class _PageDrawing:
    """What read_page_layout has read of one page's drawing, sorted by how each path is drawn, and the steps that
    make its tracks of it. `allow`, `thin_book`: as read_page_layout's; `thin_page`: the page is drawn in thin
    lines."""

    def __init__(self, allow: Optional[FrozenSet[str]], thin_book: bool, thin_page: bool):
        self.allow, self.thin_book, self.thin_page = allow, thin_book, thin_page
        self.tracks: List[dict] = []
        self.same = _SameLines(self.tracks)              # (tracks are only added to until the lines are joined below)
        self.bands: List[dict] = []                 # filled colour bands (the WCML book): used if nothing else is
        self.blocks: List[Tuple[float, float, float, float]] = []                  # red platform blocks
        self.blacks: List[List[Point]] = []         # thick black lines
        self.thin_blacks: List[List[Point]] = []    # black lines 1 to 1.8 pt wide (track on the Sussex and Kent books)
        self.greys: List[Tuple[float, float, float, float]] = []                   # light grey boxes (platforms?)
        self.reds: List[Tuple[float, float, float, float]] = []                    # red filled blocks (platforms?)
        self.dots: List[List[Point]] = []           # thin dotted black or red lines
        self.bars: List[List[Point]] = []           # dotted lines drawn as one filled shape of small black dots
        self.fine_dots: List[List[Point]] = []    # fine red lines of round dots: one road each, 5 pt apart (Letchworth)
        self.thin = 0                               # tracks drawn as thin lines in KINDS' colours
        self.pale: List[List[Point]] = []           # the yellow bars over lines (No TCODS)
        self.yellow: List[List[Point]] = []         # strong-yellow strokes: bars over lines, or lines (LOW-144)
        self.pieces: List[dict] = []                # short filled bands: the pieces of a curved running line
        self.band_bits: List[dict] = []             # ... in the Wessex book's band colours (used on band pages)
        self.grey_bands: List[dict] = []            # thin mid-grey filled bands: lines in the Wessex book, else a grid
        # long thin black filled bands: the WCML book's plain lines, else frames
        self.black_bands: List[List[Point]] = []
        self.dashes: List[List[Point]] = []         # short strokes in a line's colour: a tunnel drawn dashed
        self.shaded: List[dict] = []                # thin lines in a shade of track colour not in KINDS
        self.red_lines: List[List[Point]] = []      # level thin red dash-dot lines (the LNE book's track-circuit pages)
        self.rules: Counter = Counter()             # style rules used on the page (STYLE_RULES)

    def ok(self, rule: str) -> bool:
        """Whether the page's book may use a style rule."""
        return self.allow is None or rule in self.allow

    def read_paths(self, objects, shown, left: float, bottom: float) -> None:
        """Sort every path of the page by how it is drawn: tracks of a kind, and the lines and shapes decided once
        the page's style is known."""
        for obj in objects:
            raw = obj.raw
            style = _path_style(raw, self.ok)
            if style is None:
                continue
            whole, starts = _path_points(obj, shown, left, bottom)
            parts = _path_parts(whole, starts, style)
            if parts is not None:
                self.add_parts(raw, style, parts, starts)

    def add_parts(self, raw, style: _PathStyle, parts: List[List[Point]], starts: List[int]) -> None:
        """Keep each line of one path in the list for the way it is drawn (a track, or a line or shape decided
        later). What the first part of a path makes its kind, the rest keep."""
        import pypdfium2.raw as R
        fill, stroke, kind, lw = style.fill, style.stroke, style.kind, style.lw
        hued, dashed, red_dd, plain = style.hued, style.dashed, style.red_dd, style.plain
        boxed, dotted, fine, ruled = style.boxed, style.dotted, style.fine, style.ruled
        for part_no, pts in enumerate(parts):   # a stroked line of several parts: each its own line (EM page
            #                                    13's Up and Down Slow drawn as one path: not joined across from
            #                                    one's end to the next's start)
            length = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
            if red_dd:                     # (a level one long enough to be a line: used where nothing else is
                if length >= RED_DD_LINE and _level_share(pts) >= 0.99:          # read along it, below)
                    self.red_lines.append(pts)
                continue
            if fine and length < FINE_SIDING:
                kind, hued, dotted = "points", True, False      # a short dotted tick: red as before
            if dotted:
                if fine:
                    self.fine_dots.append(pts)
                    self.rules["fine_dots"] += 1
                elif length >= MIN_TRACK:
                    self.dots.append(pts)
                continue
            if ruled:
                if length >= MIN_TRACK:
                    self.thin_blacks.append(pts)
                continue
            if boxed:
                if _grey_box(fill, pts):
                    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
                    self.greys.append((min(xs), min(ys), max(xs), max(ys)))
                continue
            if plain and fill is not None and max(fill) < 70 and len(starts) >= DASH_BARS and self.ok("dot_bars"):
                line = _dash_bars([pts[a:b] for a, b in zip(starts, starts[1:] + [len(pts)])])
                if line is not None:           # a dotted siding drawn as one shape of small black dots (the
                    self.bars.append(line)          # WCML book: Bedford's Jowett Sidings)
                    self.rules["dot_bars"] += 1
                    continue
            if plain:
                self.add_filled(fill, pts)
                continue
            if not kind:
                dashed = R.FPDFPageObj_GetDashCount(raw) > 0
                if stroke and max(stroke) < 70 and lw.value >= 1.8 and not dashed and length >= MIN_TRACK:
                    self.blacks.append(pts)         # thick black: decided once the page's style is known
                    continue
                kind = _thick_kind(stroke, lw.value, length, dashed)
                if R.FPDFPageObj_GetDashCount(raw) >= 4 and self.ok("dash_dot"):
                    dd = _thick_kind(stroke, lw.value, length, dashed, True)
                    if dd != kind:             # (the EM book's slow lines, drawn dash-dot in black)
                        kind = dd
                        self.rules["dash_dot"] += 1
                if kind == "running" and self.thin_page and lw.value >= ROUTE_BAND:
                    continue                   # a wide translucent band marking a route over the thin lines
                if kind == "pale":
                    (self.yellow if _strong_yellow(stroke) else self.pale).append(pts)   # drawn over the real lines:
                    continue              # kept only on a page where nothing else is (a yellow line alone: below)
                if kind == "grey":
                    kind = None if _upright(pts) or math.dist(pts[0], pts[-1]) < 0.5 else "siding"
                if not kind:
                    continue
            elif not hued and not red_dd and (lw.value < 1.8 or not stroke) and part_no == 0:
                self.thin += 1               # (once a path)
            if fill and not stroke:
                pts = _spine(pts)              # a band drawn filled: its edge is the line
                length = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
            w, h = _bounds(pts) if pts else (0, 0)
            if len(pts) < 2 or length < MIN_TRACK:
                if kind == "running" and len(pts) >= 2 and 2.0 <= length:
                    self.dashes.append(pts)         # (one dash of a tunnel, or a symbol: used only between two lines)
                if kind == "running" and fill and not stroke and length >= 1.0:
                    self.pieces.append({"kind": kind, "pts": pts})      # one piece of a curved line: joined on below
                continue                       # signal heads, arrows, buffer stops
            if kind in ("siding", "running") and min(w, h) > 6 and math.dist(pts[0], pts[-1]) < 0.5:
                continue                       # a closed shape: a symbol or a box, not a road
            if self.same.has(kind, pts):
                continue                       # the same track drawn twice (its outline and its band)
            if hued and kind == "platform" and self.thin_book and self.thin < 20 and min(w, h) > FRAME:
                continue                       # a purple frame round a strip of the page (Kent 52), not a platform
            (self.shaded if hued else self.tracks).append({"kind": kind, "pts": pts, **({DASHED: 1} if dashed else {})})

    def add_filled(self, fill, pts: List[Point]) -> None:
        """Keep a plain filled shape as what it is: a band (a line or a platform block), a piece of a curved
        band, or a grey or red box."""
        band = _band(fill, pts)
        bit = _band_piece(fill, pts) if band is None else None    # (on a page of lines drawn as
        if bit is not None:            # bands: a short piece of a curved band - Portsmouth Harbour's
            self.band_bits.append({"kind": "running", "pts": bit})   # platform 5 curving on to its main line)
            return
        if band is None and _grey_box(fill, pts):
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            self.greys.append((min(xs), min(ys), max(xs), max(ys)))
        if band is None and self.ok("platform_blocks") and _red_block(fill, pts):
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            self.reds.append((min(xs), min(ys), max(xs), max(ys)))
        if band == "block":
            xs, ys = [p[0] for p in pts], [p[1] for p in pts]
            self.blocks.append((min(xs), min(ys), max(xs), max(ys)))
        elif band and band[0] == "black":
            self.black_bands.append(band[1])       # a long black band: a line on the WCML book (below)
        elif band and band[0] == "grey":
            self.grey_bands.append({"kind": "running", "pts": band[1]})
        elif band:
            self.bands.append({"kind": band[0], "pts": band[1]})

    def add_shaded_and_black(self, width: float, height: float) -> Tuple[bool, bool]:
        """Add the lines in other shades and the thick black lines where the page's style makes them track.
        Returns whether the page is read as one drawn in thin lines, and whether it has shaded lines left out."""
        # Pages drawn in thin lines of KINDS' colours (the Sussex and Kent books): other shades of track colour are
        # track, and thick black lines are running lines (short ones crossovers or mileage posts: tidy_tracks keeps
        # only those joining the track). In the strip-diagram books, long thick black lines frame the strips.
        sussex = self.thin >= 20 or (self.thin_book and self.thin > 0)
        own_running = any(t["kind"] == "running" for t in self.tracks)
        left_out = bool(self.shaded) and self.thin > 0 and not sussex and own_running      # (kept in a thin-line book)
        if sussex or not own_running:                  # (a page with none: its lines are shaded)
            for t in self.shaded:
                if not self.same.has(t["kind"], t["pts"]):
                    self.tracks.append(t)
        for pts in self.blacks + (self.thin_blacks if sussex else []):
            length = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
            w, h = _bounds(pts)
            if min(w, h) > 6 and math.dist(pts[0], pts[-1]) < 0.5:
                continue                       # a box
            if sussex:
                self.tracks.append({"kind": "running" if length >= 60 else "points", "pts": pts})
            elif _upright(pts) or _ruler(pts, self.blacks) or _edge(pts, width, height):
                continue                       # a strip's frame or mileage ruler, or a mileage tick
            elif self.ok("strip_black"):            # track drawn black (the Anglia book): short slants are crossovers
                w, h = _bounds(pts)
                kind = "points" if length < 120 and h > 0.35 * w and w > 0.35 * h else "running"
                if not self.same.has(kind, pts):
                    self.tracks.append({"kind": kind, "pts": pts})
                    self.rules["strip_black"] += 1
        return sussex, left_out

    def add_dotted(self) -> None:
        """Add the dotted sidings (dotted lines, shapes of dots, fine red dots), unless the centre of a drawn
        line."""
        drawn = [t["pts"] for t in self.tracks]
        kept: List[List[Point]] = []
        for pts in sorted(self.dots, key=lambda q: -len(q)) if self.ok("dotted_sidings") else ():
            mid = pts[len(pts) // 2]
            if any(_gap_to(pts[0], d) < 2.5 and _gap_to(mid, d) < 2.5 for d in drawn):
                continue
            if any(all(_gap_to(q, d) < 6.5 for q in (pts[0], mid, pts[-1])) for d in kept):
                continue                   # the other rail of the same siding
            kept.append(pts)
            self.tracks.append({"kind": "siding", "pts": pts, DASHED: 1})
            self.rules["dotted_sidings"] += 1
        for pts in self.bars:                   # (a dotted siding of black dots: unless the centre of a drawn line)
            mid = pts[len(pts) // 2]
            if not any(_gap_to(pts[0], d) < 2.5 and _gap_to(mid, d) < 2.5 for d in drawn):
                self.tracks.append({"kind": "siding", "pts": pts, DASHED: 1})
        for pts in self.fine_dots:              # (drawn as one line each: no other rail)
            mid = pts[len(pts) // 2]
            if not any(_gap_to(pts[0], d) < 2.5 and _gap_to(mid, d) < 2.5 for d in drawn):
                self.tracks.append({"kind": "siding", "pts": pts, DASHED: 1})

    def bars_as_lines(self) -> None:
        """On a page whose lines were not found, take the bars drawn over them as its running lines."""
        if self.ok("bars_as_lines") and not any(t["kind"] == "running" and _length(t["pts"]) >= 60
                                                for t in self.tracks):
            # a page whose lines were not found: the bars drawn over them are the nearest there is to its lines
            self.tracks.extend({"kind": "running", "pts": pts} for pts in self.pale + self.yellow)
            self.rules["bars_as_lines"] += len(self.pale) + len(self.yellow)
            self.yellow = []

    def add_band_lines(self, labels: List[dict], width: float) -> None:
        """Add the running lines drawn as thin filled bands (the Wessex book), or on any other page the red roads
        and the bands that carry on a drawn line."""
        coloured = [b for b in self.bands if b["kind"] == "running" and _length(b["pts"]) >= BAND_LINE]
        lined = coloured + [b for b in self.grey_bands if _length(b["pts"]) >= BAND_LINE]
        own_lines = sum(_length(t["pts"]) for t in self.tracks if t["kind"] == "running")
        band_lines = sum(_length(b["pts"]) for b in lined)
        if (len(self.bands) <= 2 * len(self.tracks) and len(coloured) >= 4 and own_lines < band_lines
                and self.ok("line_bands")):
            self.rules["line_bands"] += 1
            self.pieces += self.band_bits          # its curves' pieces too (elsewhere such bits are symbols: Kent 43's
            #                                        Kingsferry Bridge)
            self.same = _SameLines(self.tracks)    # the Wessex book: its running lines drawn as thin filled bands, blue
            edges = [t["pts"] for t in self.tracks if t["kind"] == "platform"]
            drawn = [t["pts"] for t in self.tracks if t["kind"] == "running"]
            added = 0
            for b in lined:                    # and grey, among stroked sidings, points and platforms
                if any(_gap_to(b["pts"][0], e) < 3 and _gap_to(b["pts"][-1], e) < 3 for e in edges):
                    continue                   # (a shaded platform's own side)
                mid = ((b["pts"][0][0] + b["pts"][-1][0]) / 2, (b["pts"][0][1] + b["pts"][-1][1]) / 2)
                if any(all(_gap_to(q, e) < 12 for q in (b["pts"][0], mid, b["pts"][-1])) for e in drawn):
                    continue                   # (shading along a line already drawn, not a line joining two)
                if _underline(b["pts"], labels):
                    continue                   # a name underlined (PORTSMOUTH & SOUTHSEA)
                if not self.same.has(b["kind"], b["pts"]):
                    self.tracks.append(b)
                    added += 1
            for t in self.tracks if added >= 4 else ():   # its bays drawn as long level red lines: roads, not points
                L = _length(t["pts"])
                open_line = math.dist(t["pts"][0], t["pts"][-1]) >= 0.5 * L       # (not a red box)
                if t["kind"] == "points" and L >= RED_ROAD and _level_share(t["pts"]) >= 0.5 and open_line:
                    t["kind"] = "running"
        else:
            if self.ok("red_roads"):
                kinds = [t["kind"] for t in self.tracks]
                _red_roads(self.tracks, width, labels)
                self.rules["red_roads"] += sum(1 for k, t in zip(kinds, self.tracks) if k != t["kind"])
            if self.ok("band_links"):
                before = len(self.tracks)
                _band_links(self.tracks, lined, width)
                self.rules["band_links"] += len(self.tracks) - before

    def join_up(self) -> None:
        """Join the lines: curves drawn in pieces, last short strokes, yellow and red dash-dot lines, ends that
        stop short, tunnels and crossovers; boxes are dropped."""
        _join_pieces(self.tracks, self.pieces)
        _carry_strokes(self.tracks, self.dashes)         # a line's last short stroke (a crossover's end at Victoria)
        if self.ok("yellow_lines"):
            before = len(self.tracks)
            _yellow_lines(self.tracks, self.yellow)   # a yellow line with no track under it is a running line (LOW-144)
            self.rules["yellow_lines"] += len(self.tracks) - before
        if self.red_lines:
            self.rules["red_dash_dot"] += _red_gaps(self.tracks, self.red_lines)
        _snap_ends(self.tracks)
        _join_tunnels(self.tracks, self.dashes)
        _join_split_crossovers(self.tracks)
        _join_crossovers(self.tracks)
        _join_curved_crossovers(self.tracks)
        _drop_boxes(self.tracks)

    def add_platform_boxes(self, labels: List[dict]) -> None:
        """Add the grey and red blocks with a platform's name in them as platforms."""
        for rule, boxes in (("grey_platforms", self.greys), ("platform_blocks", self.reds)):     # a grey block with
            for x0, y0, x1, y1 in boxes if self.ok(rule) else ():         # 'Platform 7' in it (the Anglia book), or a
                if any(x0 <= lb["x"] <= x1 and y0 <= lb["y"] <= y1      # red one (the LNE and EM books)
                       and re.match(r"(?i)plat(?:form)?\.?\s*\d", lb["text"]) for lb in labels):
                    self.tracks.append({"kind": "platform", "pts": [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]})
                    self.rules[rule] += 1

    def add_track_bands(self, labels: List[dict], width: float, height: float) -> None:
        """On a page whose tracks are drawn as filled bands (the WCML book), add them, its plain black lines and
        its platform blocks, and name the blocks' numbers as platforms."""
        if len(self.bands) > 2 * len(self.tracks) and self.ok("track_bands"):   # the WCML book: tracks drawn as filled
            self.rules["track_bands"] += 1                            # bands, platforms as red blocks
            upright = Counter(round(abs(b["pts"][-1][1] - b["pts"][0][1])) for b in self.bands       # the mileage grid:
                              if abs(b["pts"][0][0] - b["pts"][-1][0]) < 1)                       # four or more
            self.same = _SameLines(self.tracks)          # (the lines have been joined and tidied since)
            frames, ticks = _strip_frames(self.black_bands, self.bands) if self.ok("black_bands") else ([], set())
            for b in self.bands:                    # numbered '1', '2'... (named here as the other books name them)
                (x0, y0), (x1, y1) = b["pts"][0], b["pts"][-1]          # alike, upright
                if abs(x0 - x1) < 1 and upright[round(abs(y1 - y0))] >= 4 or id(b) in ticks:
                    continue
                if not self.same.has(b["kind"], b["pts"]):
                    self.tracks.append(b)
            for pts in self.black_bands if self.ok("black_bands") else ():  # its plain lines (no track circuit colour),
                (x0, y0), (x1, y1) = pts[0], pts[-1]                # drawn black: not the page's frame, a strip's
                if _edge(pts, width, height) or (abs(x0 - x1) < 1 and upright[round(abs(y1 - y0))] >= 4) or (
                        any(pts is f for f in frames)):             # frame with its mileage ticks, nor the grid
                    continue
                if not self.same.has("running", pts):
                    self.tracks.append({"kind": "running", "pts": pts})
                    self.rules["black_bands"] += 1
            for x0, y0, x1, y1 in self.blocks:     # the platforms, as the other books' platform edges
                self.tracks.append({"kind": "platform", "pts": [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]})
            for lb in labels:
                if re.fullmatch(r"\d{1,2}[a-zA-Z]?", lb["text"]) and any(
                        x0 - 1 <= lb["x"] <= x1 + 1 and y0 - 1 <= lb["y"] <= y1 + 1 for x0, y0, x1, y1 in self.blocks):
                    lb["text"] = "Plat " + lb["text"]


def read_page_layout(pdf_path: str, index: int, pdf=None, thin_book: bool = False,
                     allow: Optional[FrozenSet[str]] = None, known: Optional[List[dict]] = None) -> dict:
    """One page's layout as plain data (runs in a helper process). `pdf`: the PDF already open (left open).
    `thin_book`: the book draws its pages in thin lines (the Sussex and Kent books, _thin_style), so a page with few
    lines in KINDS' colours is read as its other pages are. `allow`: the style rules (STYLE_RULES) its book's drawing
    family uses (None: all of them). The result carries THIN (the page itself is drawn so) and SHADED (it has lines
    in other shades left out that thin_book would keep), which _thin_style takes off, and RULES: how many times each
    style rule changed what was read on the page (kept with the page: why a page reads as it does). `known`: its
    labels, read already (_read_heads), so they are not read twice."""
    import re

    import pypdfium2 as pdfium
    import pypdfium2.raw as R
    own = pdf is None
    if own:
        pdf = pdfium.PdfDocument(pdf_path)
    try:
        page = pdf[index]
        width, height = page.get_size()
        left, bottom, right, top = page.get_mediabox()
        shown = _page_point(page.get_rotation(), right - left, top - bottom)
        objects = [obj for obj in page.get_objects(max_depth=8) if obj.type == R.FPDF_PAGEOBJ_PATH]
        thin_page = thin_book or _thin_lines(objects) >= 20      # (as `sussex` below, known before the lines)
        drawing = _PageDrawing(allow, thin_book, thin_page)
        drawing.read_paths(objects, shown, left, bottom)
        sussex, left_out = drawing.add_shaded_and_black(width, height)
        if not sussex:                         # dotted sidings (the LNE book), unless the centre of a drawn line
            drawing.add_dotted()
        drawing.bars_as_lines()
        labels = ([dict(lb) for lb in known] if known is not None
                  else _labels(page, shown, left, bottom, page.get_rotation() in (90, 270)))
        drawing.add_band_lines(labels, width)
        drawing.join_up()
        drawing.add_platform_boxes(labels)
        drawing.add_track_bands(labels, width, height)
        tracks, rules, thin = drawing.tracks, drawing.rules, drawing.thin
        _not_track(tracks, labels, rules, drawing.ok, width)
    finally:
        if own:
            pdf.close()
    title = page_title([(lb["text"], lb["size"]) for lb in labels], pdf_path)          # 'Sussex 25'
    codes: Dict[str, Point] = {}
    for lb in labels:                          # '54299 : MORGATEGN' (STANOX : TIPLOC) in the strip-diagram books
        for code in re.findall(r"\b\d{5}\s*:\s*([A-Z][A-Z0-9]{2,8})\b", lb["text"]):
            codes.setdefault(code, (lb["x"], lb["y"]))
    return {"index": index, "width": round(width, 1), "height": round(height, 1), "title": title,
            "tracks": tracks, "labels": labels, "codes": codes, THIN: thin >= 20,
            SHADED: left_out, RULES: {k: v for k, v in sorted(rules.items()) if v}}


FRAME_SIDE = 30.0                       # a line turning square, both sides this long, is a frame or a boundary
LETTER_CIRCLE = 40.0                    # a round outline at most this wide is a connector's circle ('A')
_MILES = re.compile(r"^(\d{1,3})m$")
_CHAINS = re.compile(r"^(\d{1,2})ch$")
TICK_UNDER = 10.0                       # a strip's mileage tick: 'NNm' with 'NNch' this little below it, about level
AXIS_TICKS = 3                          # ... and a strip's axis has at least this many of them, level
AXIS_ABOVE = 25.0                       # ... a level line this little above its ticks is the axis, not a track
AXIS_EDGE = 15.0                        # ... drawn from about its first tick to its last


def mileage_axes(labels: Sequence[Tuple[str, float, float]]) -> List[List[Tuple[float, float, str]]]:
    """A strip book's page's strips, top first, each as the mileage ticks along its axis ('01m' over '20ch', level,
    AXIS_TICKS or more): (x, y of the 'NNm', its mileage). `labels`: (text, x, y) of each label."""
    chains = [(x, y, m.group(1)) for text, x, y in labels for m in [_CHAINS.match(text.strip())] if m]
    ticks = []
    for text, x, y in labels:
        m = _MILES.match(text.strip())
        under = [c for c in chains if abs(c[0] - x) <= 4.0 and 0.0 < c[1] - y <= TICK_UNDER] if m else []
        if m and under:
            ticks.append((x, y, f"{int(m.group(1))}m {int(under[0][2])}ch"))
    rows: List[List[Tuple[float, float, str]]] = []
    for t in sorted(ticks, key=lambda t: t[1]):
        if rows and abs(rows[-1][0][1] - t[1]) <= 3.0:
            rows[-1].append(t)
        else:
            rows.append([t])
    return [sorted(r) for r in rows if len(r) >= AXIS_TICKS]


def _square_corner(pts: Sequence[Point]) -> bool:
    """A line turning square from level to upright (or back), both sides FRAME_SIDE long or more: a frame, a box
    round a shed or a signal box's area, or the boundary between two control areas (Sussex 91, Wessex 7). Track
    turns in curves or slants; a line joined from pieces may double back square on a slant (Peckham Rye, Kent 57),
    never level and upright."""
    def square(u: Point) -> bool:
        return abs(u[1]) <= 0.05 * abs(u[0]) or abs(u[0]) <= 0.05 * abs(u[1])
    for a, b, c in zip(pts, pts[1:], pts[2:]):
        u, v = (b[0] - a[0], b[1] - a[1]), (c[0] - b[0], c[1] - b[1])
        if math.hypot(*u) >= FRAME_SIDE and math.hypot(*v) >= FRAME_SIDE and square(u) and square(v) \
                and (abs(u[0]) > abs(u[1])) != (abs(v[0]) > abs(v[1])):
            return True
    return False


def _axis(pts: Sequence[Point], axes: Sequence[List[Tuple[float, float, str]]]) -> bool:
    """A level line drawn just above a strip's mileage ticks, from about its first tick to its last: the strip's
    axis or frame drawn in a track's colour (the EM book's blue and orange rules between strips), not a track."""
    ys, xs = [p[1] for p in pts], [p[0] for p in pts]
    if not axes or max(ys) - min(ys) > 1.0:
        return False
    return any(0.0 < r[0][1] - ys[0] <= AXIS_ABOVE and min(xs) <= r[0][0] + AXIS_EDGE
               and max(xs) >= r[-1][0] - AXIS_EDGE for r in axes)


def _letter_circle(pts: Sequence[Point]) -> bool:
    """A small round outline: the circle round a connector's letter ('A': the line carries on where the other
    'A' is), drawn in a platform's colour on the thin-line books, not a platform."""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    if len(pts) < 8 or min(w, h) < 4.0 or max(w, h) > LETTER_CIRCLE or max(w, h) > 1.3 * min(w, h):
        return False
    cx, cy = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2
    rs = [math.dist((cx, cy), p) for p in pts]
    return max(rs) - min(rs) < 0.15 * max(rs)


BRIDGE_SPAN = 20.0                      # a bridge mark's middle at least this long ...
BRIDGE_FOOT = 12.0                      # ... its two ends at most this long, turned the same way
BRACKET_EDGE = 60.0                     # ... or one this near the page's side: the lines leaving the page there


def _bridge_mark(pts: Sequence[Point]) -> bool:
    """A bracket: a straight middle with a short end turned the same way at each end (']', ')(' drawn straight):
    the mark of a bridge over the lines, or a bracket round a group of them (Sussex 43, Kent 57)."""
    if len(pts) != 4:
        return False
    (a0, a1, b0, b1) = pts
    span, la, lb = math.dist(a1, b0), math.dist(a0, a1), math.dist(b0, b1)
    if span < BRIDGE_SPAN or not (1.0 <= la <= BRIDGE_FOOT and 1.0 <= lb <= BRIDGE_FOOT):
        return False
    m = ((b0[0] - a1[0]) / span, (b0[1] - a1[1]) / span)
    side_a = m[0] * (a0[1] - a1[1]) - m[1] * (a0[0] - a1[0])
    side_b = m[0] * (b1[1] - b0[1]) - m[1] * (b1[0] - b0[0])
    return side_a * side_b > 0 and abs(side_a) > 0.5 * la and abs(side_b) > 0.5 * lb


OVER_LINES = 2                          # a straight green line across this many running lines, joining none of them
OVER_SQUARE = 0.6                       # ... at a good angle (sine at least this): a bridge, or a railway over
OVER_RUN = 2.0                          # ... each line this many times as long as it (not the side of a shed)


def _passes_over(t: dict, tracks: Sequence[dict]) -> bool:
    """A straight siding-coloured line crossing two or more running lines nearly square and joining no track at
    either end: a bridge's mark with its mileage (Southampton's 78.76, Wessex 30) or another railway passing over
    (the Brighton main line over Queenstown Road, Wessex 4), drawn green. A siding crossing a line on a slant
    (Kent 6) is kept."""
    pts = t["pts"]
    a, z = pts[0], pts[-1]
    span = math.dist(a, z)
    if span < 20 or max(_seg_gap(q, a, z) for q in pts) > 0.15 * span:
        return False
    others = [o for o in tracks if o is not t and o["kind"] in ("running", "siding")]
    if any(_seg_gap(e, c, d) < 3.0 for e in (a, z) for o in others for c, d in zip(o["pts"], o["pts"][1:])):
        return False
    u = ((z[0] - a[0]) / span, (z[1] - a[1]) / span)
    crossed = 0
    for o in others:
        if o["kind"] != "running" or _length(o["pts"]) < OVER_RUN * span:    # (a line, not a shed's side)
            continue
        for c, d in zip(o["pts"], o["pts"][1:]):
            L = math.dist(c, d)
            square = L > 0 and abs(u[0] * (d[1] - c[1]) - u[1] * (d[0] - c[0])) / L >= OVER_SQUARE
            if square and any(_crossed(p, q, [[c, d]]) for p, q in zip(pts, pts[1:])):   # (its own strokes:
                #                                                         lines ending at a break line, Kent 57)
                crossed += 1
                break
    return crossed >= OVER_LINES


def _crossed(a: Point, b: Point, lines: Sequence[Sequence[Point]]) -> bool:
    """A line runs on across the stretch a-b (under a bridge), not only up to it (lines ending at a break line,
    Peckham Rye on Kent 57, are joined there)."""
    def turn(p: Point, q: Point, r: Point) -> float:
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return any(turn(a, b, c) * turn(a, b, d) < 0 and turn(c, d, a) * turn(c, d, b) < 0
               and min(_seg_gap(c, a, b), _seg_gap(d, a, b)) > 1.5
               for pts in lines for c, d in zip(pts, pts[1:]))


BOX_DEEP = 20.0                         # a platform's outline this thick (twice its area over its outline's
BOUNDARY_DEEP = 30.0                    # length) with no platform named in it is a box of notes; this thick, a
_PLATFORM_NAME = re.compile(r"(?i)\bplat|\bplatform|^p\s?\d|^\d{1,2}[a-z]?$|^bay\b")     # boundary


def _box_thickness(pts: Sequence[Point]) -> float:
    """How thick a closed outline is: twice its area over the length round it (a long thin box: its width)."""
    if len(pts) < 4 or math.dist(pts[0], pts[-1]) > 1.5:
        return 0.0
    twice = abs(sum(p[0] * q[1] - q[0] * p[1] for p, q in zip(pts, pts[1:])))
    return twice / max(sum(math.dist(p, q) for p, q in zip(pts, pts[1:])), 1.0)


def _note_box(pts: Sequence[Point], labels: Sequence[dict]) -> bool:
    """A platform's outline that is no platform: a box round notes ('Victoria "VS" Panel 10', a workstation's phone
    numbers: Kent 11, Anglia 67) - thick and naming no platform - or the boundary drawn round a whole junction in a
    platform's colour (Kent 6 & 27)."""
    deep = _box_thickness(pts)
    if deep >= BOUNDARY_DEEP:
        return True
    if deep < BOX_DEEP:
        return False
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return not any(min(xs) <= lb["x"] <= max(xs) and min(ys) <= lb["y"] <= max(ys)
                   and _PLATFORM_NAME.search(lb["text"].strip()) for lb in labels)


RRV_STEM = (12.0, 70.0)                 # an RRV access point's arrow: an upright stroke this long ...
RRV_NEAR = (6.0, 26.0)                  # ... one end this near its 'RRV' label (across, up or down: 3 lines of text)


def _rrv_stem(pts: Sequence[Point], labels: Sequence[dict]) -> bool:
    """The upright arrow from a road-rail access point's 'RRV' box to its line (Sussex 1, Kent 1): a straight
    upright stroke starting at the box."""
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    if abs(x1 - x0) > 1.5 or not RRV_STEM[0] <= abs(y1 - y0) <= RRV_STEM[1]:
        return False
    if any(abs(p[0] - x0) > 1.5 for p in pts):
        return False
    return any(lb["text"].strip().upper().startswith("RRV") and any(
        abs(lb["x"] - x) <= RRV_NEAR[0] and abs(lb["y"] - y) <= RRV_NEAR[1] for x, y in ((x0, y0), (x1, y1)))
        for lb in labels)


# 'Click on location to visit that page' (EM page 4); 'Click' 'on the location to' (LNE page 4, in two labels)
_CLICK_MAP = re.compile(r"(?i)\bclick\s+on\s+(?:a\s+|the\s+)?location\s+to\b")


def click_map(texts: Sequence[str]) -> bool:
    """The page's labels say it is a map of the book's pages to click on (its lines are roads, rivers and coasts)."""
    return bool(_CLICK_MAP.search(" ".join(texts)))


def _not_track(tracks: List[dict], labels: Sequence[dict], rules: Counter, ok: Callable[[str], bool],
               width: float = 0.0) -> None:
    """Take out what is drawn in a track's colour but is not track (style rules square_frames, mileage_axes,
    letter_circles, click_maps, bridge_marks), so the map drawn, the network and the places found all go without
    it."""
    if ok("click_maps") and tracks and click_map([lb["text"] for lb in labels]):
        rules["click_maps"] += len(tracks)
        tracks.clear()
        return
    axes = mileage_axes([(lb["text"], lb["x"], lb["y"]) for lb in labels]) if ok("mileage_axes") else []
    kept, lines = [], ("running", "siding")
    for t in tracks:
        pts = t["pts"]
        if len(pts) >= 3 and t["kind"] in ("running", "siding", "points") and ok("square_frames") \
                and _square_corner(pts) and _red_box(Track(t["kind"], pts)) is None:   # (not a platform box)
            rules["square_frames"] += 1
        elif t["kind"] == "running" and len(pts) >= 2 and _axis(pts, axes):
            rules["mileage_axes"] += 1
        elif t["kind"] == "platform" and ok("letter_circles") and _letter_circle(pts):
            rules["letter_circles"] += 1
        elif ok("note_boxes") and (t["kind"] == "platform" and _note_box(pts, labels) or t["kind"] == "points" and (
                box := _red_box(Track("points", pts))) is not None and _note_box(box.pts, labels)):
            rules["note_boxes"] += 1                   # (a red box: a platform once the map is loaded, tidy_tracks)
        elif t["kind"] == "running" and ok("rrv_arrows") and _rrv_stem(pts, labels):
            rules["rrv_arrows"] += 1
        elif t["kind"] in ("running", "siding") and ok("bridge_marks") and _bridge_mark(pts) and (
                _crossed(pts[1], pts[2], [o["pts"] for o in tracks if o is not t and o["kind"] in lines])
                or width > 0 and min(pts[1][0], width - pts[1][0]) <= BRACKET_EDGE):   # (or the bracket the lines
            #                                                                            leave the page at, Sussex 41)
            rules["bridge_marks"] += 1
        elif t["kind"] == "siding" and ok("bridge_marks") and _passes_over(t, tracks):
            rules["bridge_marks"] += 1
        else:
            kept.append(t)
    tracks[:] = kept


NAMED_ROAD = 40.0                        # a shorter level red line with a road's name along it is a road too
_ROAD_NAME = re.compile(r"\b(?:SIDINGS?|ROAD|LOOP)\b", re.I)
RED_FRAME = 0.8                          # a red line over this share of the page's width is a frame, not a road
BAND_END = 3.0                           # a band's end this near a drawn line's end carries that line on
BAND_EDGE = 40.0                         # ... or this near the page's side, where the line leaves the page


BAND_MAIN = 150.0                        # a level band this long carrying on a line from one end is that line


def _band_links(tracks: List[dict], bands: List[dict], width: float) -> None:
    """On a page whose bands are not read as its lines (its stroked lines outweigh them), a thin filled band that
    carries on a drawn line is a line all the same: one with each end at a drawn line's end, or one end so and the
    other at the side of the page (Havant, Wessex 49: its Up Main through platform 1 drawn as grey bands between
    stroked grey curves), or a long level one carrying on a drawn line from one end (West Croydon's Up Wallington
    drawn as a band east of the station, Sussex 90)."""
    ends = [t["pts"][e] for t in tracks if t["kind"] in ("running", "siding") for e in (0, -1)]
    same = _SameLines(tracks)

    def at_end(p: Point) -> bool:
        return any(math.dist(p, q) <= BAND_END for q in ends)

    def at_side(p: Point) -> bool:
        return p[0] <= BAND_EDGE or p[0] >= width - BAND_EDGE
    for b in sorted(bands, key=lambda b: -_length(b["pts"])):
        p, q = b["pts"][0], b["pts"][-1]
        if at_side(p) and at_side(q):
            continue                                 # (along the page's own side: a frame)
        main = _length(b["pts"]) >= BAND_MAIN and _level_share(b["pts"]) >= 0.9      # (a long level band: a
        if (at_end(p) and (at_end(q) or at_side(q) or main)) or (at_end(q) and (at_side(p) or main)):   # main line)
            if not same.has("running", b["pts"]):
                tracks.append({"kind": "running", "pts": b["pts"]})


def _named_road(pts: List[Point], labels: Sequence[dict]) -> bool:
    """A level line with a road's name written just above it, along it: 'BERTHING SIDING No. 1' (Kent 3)."""
    (x0, y0), (x1, y1) = pts[0], pts[-1]
    if abs(y1 - y0) > 3:
        return False
    lo, hi, y = min(x0, x1), max(x0, x1), (y0 + y1) / 2
    return any(_ROAD_NAME.search(lb["text"]) and lo <= lb["x"] <= hi and -1 <= y - lb["y"] <= lb["size"] + 3
               for lb in labels)


def _red_roads(tracks: List[dict], width: float, labels: Sequence[dict] = ()) -> None:
    """Long level red lines away from the drawn running lines are roads drawn in pale red, not points: depot roads
    (Ramsgate's carriage shed roads and reception roads, Kent 15) and goods loops (Southampton's Up Goods Loop and
    Down Loop, Wessex 30). Read as sidings. Shorter ones too (NAMED_ROAD) where a road's name is written along
    them (Stewarts Lane's BERTHING SIDING No. 1 and No. 2, Kent 3 / Sussex 82). Left as they are: a red line along a
    running line (a second drawing of it, Wimbledon), a red box, one across most of the page (a frame), a slanting
    one (a crossover)."""
    drawn = [t["pts"] for t in tracks if t["kind"] == "running"]
    for t in tracks:
        if t["kind"] != "points":
            continue
        pts = t["pts"]
        L = _length(pts)
        if L > RED_FRAME * width or _level_share(pts) < 0.5 or math.dist(pts[0], pts[-1]) < 0.5 * L:
            continue
        if L < RED_ROAD and not (L >= NAMED_ROAD and _named_road(pts, labels)):
            continue
        steps = _along(pts)
        mid = steps[len(steps) // 2]
        if any(all(_gap_to(q, d) < 3 for q in (pts[0], mid, pts[-1])) for d in drawn):
            continue
        t["kind"] = "siding"


RED_DD_BESIDE = 4.5                      # a running line this near a red dash-dot line, level with it, is read along it
RED_DD_GAP = 3.0                         # ... and a stretch of it this long with none is a gap in the line


def _red_gaps(tracks: List[dict], red_lines: List[List[Point]]) -> int:
    """The LNE book's track-circuit pages draw each line as a thin red dash-dot line, with each track circuit as a
    coloured band over it; where no band is drawn only the red line shows, so the line was read in pieces with gaps
    (Harringay's, LNE 11). Each gap is filled at the height of the pieces beside it; a red line beside nothing is
    a line of its own. Where a line is read along it (LNE 24's, 3 pt off its band) nothing is added. Returns how
    many lines were added."""
    level = [t for t in tracks if t["kind"] == "running" and _level_share(t["pts"]) >= 0.99]
    added = 0
    for pts in red_lines:
        y = sum(p[1] for p in pts) / len(pts)
        a, b = min(p[0] for p in pts), max(p[0] for p in pts)
        cover = sorted((min(q[0] for q in t["pts"]), max(q[0] for q in t["pts"]),
                        sum(q[1] for q in t["pts"]) / len(t["pts"])) for t in level
                       if abs(sum(q[1] for q in t["pts"]) / len(t["pts"]) - y) <= RED_DD_BESIDE
                       and max(q[0] for q in t["pts"]) > a and min(q[0] for q in t["pts"]) < b)
        x, at = a, None                        # (how far along the line is covered, and the height of the last piece)
        new: List[List[Point]] = []
        for x0, x1, yy in cover + [(b, b, None)]:
            if x0 - x >= RED_DD_GAP:
                h = at if at is not None else yy if yy is not None else y
                new.append([(round(x, 2), round(h, 2)), (round(x0, 2), round(h, 2))])
            if x1 > x:
                x, at = x1, yy
        for line in new:
            tracks.append({"kind": "running", "pts": line})
            added += 1
    return added


def _carries_on(line: List[Point], seg: List[Point]) -> bool:
    """seg starts where line ends and leads on in much the same direction, not back over it."""
    x1, y1 = line[-1]
    x0, y0 = next((q for q in reversed(line[:-1]) if math.dist(q, line[-1]) >= 3.0), line[0])    # (not a hook)
    dx, dy = x1 - x0, y1 - y0
    ex, ey = seg[1][0] - seg[0][0], seg[1][1] - seg[0][1]
    n = math.hypot(dx, dy) * math.hypot(ex, ey)
    return n > 0 and (dx * ex + dy * ey) / n > 0.5 and not any(math.dist(seg[1], q) < 1.5 for q in line)


class _PieceJoin:
    """What _join_pieces works with: the pieces as short lines with a grid of their ends, and grids of the running
    lines' ends and stretches, kept up as pieces are joined on."""
    cell = 3.0
    body = 20.0                                     # a running line's every stretch, in larger squares

    def __init__(self, tracks: List[dict]):
        self.tracks = tracks
        self.segs: List[List[Point]] = []
        self.seg_grid: Dict[Tuple[int, int], List[int]] = {}
        self.alive: List[bool] = []
        self.end_grid: Dict[Tuple[int, int], set] = {}       # a running line's two ends
        self.end_cells: Dict[int, List[Tuple[int, int]]] = {}
        self.body_grid: Dict[Tuple[int, int], set] = {}

    def key(self, p: Point) -> Tuple[int, int]:
        """The grid square a point is in."""
        return int(math.floor(p[0] / self.cell)), int(math.floor(p[1] / self.cell))

    def around(self, p: Point):
        """A point's grid square and the eight round it."""
        cx, cy = self.key(p)
        return ((cx + i, cy + j) for i in (-1, 0, 1) for j in (-1, 0, 1))

    def add_pieces(self, pieces: List[dict]) -> None:
        """Keep each piece as a short line from its start to its farthest point, in the order drawn, less those
        too short and those drawn twice."""
        segs, seg_grid, key, around = self.segs, self.seg_grid, self.key, self.around
        for piece in pieces:
            pts = piece["pts"]
            far = max(pts, key=lambda q: math.dist(pts[0], q))
            seg = [pts[0], far]
            if math.dist(*seg) < 1.0:
                continue
            near = {i for c in around(seg[0]) for i in seg_grid.get(c, ())}
            if any(_same_line(seg, segs[i]) for i in near):
                continue
            for p in seg:
                seg_grid.setdefault(key(p), []).append(len(segs))
            segs.append(seg)
        self.alive = [True] * len(segs)

    def note_ends(self, ti: int) -> None:
        """Note where running line ti's two ends now are."""
        tracks, key, end_grid, end_cells = self.tracks, self.key, self.end_grid, self.end_cells
        for c in end_cells.pop(ti, ()):
            end_grid[c].discard(ti)
        pts = tracks[ti]["pts"]
        end_cells[ti] = [key(pts[0]), key(pts[-1])]
        for c in end_cells[ti]:
            end_grid.setdefault(c, set()).add(ti)

    def note_stretch(self, ti: int, a: Point, b: Point) -> None:
        """Note the larger squares a stretch of running line ti passes through."""
        body, body_grid = self.body, self.body_grid
        x0, x1 = sorted((a[0], b[0]))
        y0, y1 = sorted((a[1], b[1]))
        for i in range(int(math.floor(x0 / body)), int(math.floor(x1 / body)) + 1):
            for j in range(int(math.floor(y0 / body)), int(math.floor(y1 / body)) + 1):
                body_grid.setdefault((i, j), set()).add(ti)

    def note(self, ti: int) -> None:
        """Note running line ti's ends and its every stretch."""
        tracks, note_ends, note_stretch = self.tracks, self.note_ends, self.note_stretch
        note_ends(ti)
        pts = tracks[ti]["pts"]
        for a, b in zip(pts, pts[1:]):
            note_stretch(ti, a, b)

    def extend(self, si: int) -> Optional[int]:
        """Join piece si on to the first line (in the page's order) it carries on; the line's index."""
        segs, tracks, around, end_grid = self.segs, self.tracks, self.around, self.end_grid
        carries_on, note_ends, note_stretch = _carries_on, self.note_ends, self.note_stretch
        seg = segs[si]
        for ti in sorted({ti for p in seg for c in around(p) for ti in end_grid.get(c, ())}):
            t = tracks[ti]
            line = t["pts"]
            for fwd in (True, False):
                here = line if fwd else line[::-1]
                for s_ in (seg, seg[::-1]):
                    if math.dist(here[-1], s_[0]) < 3.0 and carries_on(here, s_):
                        t["pts"] = here + [s_[1]] if fwd else (here + [s_[1]])[::-1]
                        note_ends(ti)
                        note_stretch(ti, here[-1], s_[1])
                        return ti
        return None

    def branch(self) -> Optional[int]:
        """A piece that leaves a running line part way along it (the curve of points) starts a line of its own."""
        segs, alive, tracks, note = self.segs, self.alive, self.tracks, self.note
        body, body_grid = self.body, self.body_grid
        for si, seg in enumerate(segs):
            if not alive[si]:
                continue
            cands: set = set()
            for p in seg:
                bx, by = int(math.floor(p[0] / body)), int(math.floor(p[1] / body))
                for i in (-1, 0, 1):
                    for j in (-1, 0, 1):
                        cands |= body_grid.get((bx + i, by + j), set())
            for ti in sorted(cands):
                pts = tracks[ti]["pts"]
                for s_ in (seg, seg[::-1]):
                    gap_far = None
                    for a, b in zip(pts, pts[1:]):
                        if _seg_gap(s_[0], a, b) < 4.5:
                            if gap_far is None:
                                gap_far = min(_seg_gap(s_[1], c, d) for c, d in zip(pts, pts[1:]))
                            if gap_far > 4.0:
                                dx, dy = b[0] - a[0], b[1] - a[1]
                                u = max(0.0, min(1.0, ((s_[0][0] - a[0]) * dx + (s_[0][1] - a[1]) * dy)
                                                 / max(dx * dx + dy * dy, 1e-9)))
                                tracks.append({"kind": "running", "pts": [(a[0] + u * dx, a[1] + u * dy), s_[1]]})
                                alive[si] = False
                                note(len(tracks) - 1)
                                return len(tracks) - 1
        return None


def _join_pieces(tracks: List[dict], pieces: List[dict]) -> None:
    """Add the short pieces a curved line is drawn in (a running line leaving the straight at the points) to the
    running line they continue, so the curve is drawn and a train can follow it. A piece that does not carry on a
    line's direction (a buffer stop, a signal head) is left out.

    The pieces are tried in the order they were drawn, exactly as a plain search of every piece against every line
    would, but through grids of the lines' ends and the pieces' ends, so a page drawn in thousands of pieces is read
    in well under a second rather than minutes (the plain search grew with the square of the pieces)."""
    import heapq
    join = _PieceJoin(tracks)
    join.add_pieces(pieces)
    for ti, t in enumerate(tracks):
        if t["kind"] == "running" and t["pts"]:
            join.note(ti)
    seg_grid, alive, around, extend, branch = join.seg_grid, join.alive, join.around, join.extend, join.branch
    segs = join.segs
    todo = list(range(len(segs)))              # pieces that may join a line; every other piece is known not to
    heapq.heapify(todo)
    while True:
        while todo:
            si = heapq.heappop(todo)
            if not alive[si]:
                continue
            joined = extend(si)
            if joined is not None:
                alive[si] = False
                pts = tracks[joined]["pts"]
                for p in (pts[0], pts[-1]):    # only pieces at the line's new end can now carry it on
                    for c in around(p):
                        for sj in seg_grid.get(c, ()):
                            if alive[sj]:
                                heapq.heappush(todo, sj)
        new = branch()
        if new is None:
            return
        pts = tracks[new]["pts"]
        for p in (pts[0], pts[-1]):
            for c in around(p):
                for sj in seg_grid.get(c, ()):
                    if alive[sj]:
                        heapq.heappush(todo, sj)


def _snap_ends(tracks: List[dict], reach: float = 4.5) -> None:
    """Draw the end of a line that stops a little short of the line it leaves (the drawn curve of a crossover, a
    siding's first point) on to that line, so the two join. An end that runs alongside the nearest line (a siding
    drawn just beside a running line) is not a join and is left where it is, and a line is never drawn with both
    ends on to the same line (it would vanish into it)."""
    lines = [t for t in tracks if t["kind"] in ("running", "siding") and len(t["pts"]) >= 2]
    for t in tracks:
        if t["kind"] not in ("running", "siding", "points") or len(t["pts"]) < 2:
            continue
        if len(t["pts"]) >= 4 and math.dist(t["pts"][0], t["pts"][-1]) < 1.0:
            continue                           # a closed shape (a red platform box beside a road): kept closed
        moves = {}
        for end in (0, -1):
            e = t["pts"][end]
            best = None
            for o in lines:
                if o is t:
                    continue
                for a, b in zip(o["pts"], o["pts"][1:]):
                    d = _seg_gap(e, a, b)
                    if best is None or d < best[0]:
                        dx, dy = b[0] - a[0], b[1] - a[1]
                        u = max(0.0, min(1.0, ((e[0] - a[0]) * dx + (e[1] - a[1]) * dy) / max(dx * dx + dy * dy, 1e-9)))
                        best = (d, (a[0] + u * dx, a[1] + u * dy), id(o), (a, b))
            if best is not None and 1.0 < best[0] <= reach and not _alongside(t["pts"], end, *best[3]):
                moves[end] = (best[1], best[2])
        if len(moves) == 2 and moves[0][1] == moves[-1][1]:
            continue
        for end, (q, _o) in moves.items():
            t["pts"][end] = q


CROSSOVER_REACH = 8.0                    # a crossover's end drawn this far short of the line it points at is joined


def _ray(e: Point, d: Point, a: Point, b: Point) -> Optional[float]:
    """How far along the ray from e in direction d (a unit vector) it meets the stretch a-b; None if it does not."""
    sx, sy = b[0] - a[0], b[1] - a[1]
    den = d[0] * sy - d[1] * sx
    if abs(den) < 1e-9:
        return None
    t = ((a[0] - e[0]) * sy - (a[1] - e[1]) * sx) / den
    u = ((a[0] - e[0]) * d[1] - (a[1] - e[1]) * d[0]) / den
    return t if t >= 0 and 0 <= u <= 1 else None


def _join_crossovers(tracks: List[dict]) -> None:
    """Carry on a crossover or set of points (a 'points' line joined to a line at one end) that stops short of the
    running line or siding it points at - up to CROSSOVER_REACH further on its own way, meeting it at a slant as
    points do - so the track network joins there: the junction is read as one, and a train can run over it. A
    line joined at neither end (a symbol, a mileage tick) is left as it is."""
    lines = [t for t in tracks if t["kind"] in ("running", "siding") and len(t["pts"]) >= 2]
    near_any = [t for t in tracks if t["kind"] in ("running", "siding", "points") and len(t["pts"]) >= 2]
    def on_line(t: dict, e: Point) -> bool:
        return any(_seg_gap(e, a, b) <= 2.5 for o in near_any if o is not t for a, b in zip(o["pts"], o["pts"][1:]))
    for t in tracks:
        if t["kind"] != "points" or len(t["pts"]) < 2 or _length(t["pts"]) < MIN_TRACK:
            continue
        joined = [on_line(t, t["pts"][0]), on_line(t, t["pts"][-1])]
        if joined[0] == joined[1]:
            continue                                  # joined at both ends, or at neither (a symbol, a tick)
        _carry_on(t, -1 if joined[0] else 0, lines)


def _carry_on(t: dict, end: int, lines: List[dict]) -> None:
    """Carry the line t on from its end `end`, up to CROSSOVER_REACH along its own way, to meet the line it points
    at (at a slant, not square on), if one is there."""
    e, q = t["pts"][end], t["pts"][1 if end == 0 else -2]
    n = math.dist(e, q)
    if n < 1.0:
        return
    d = ((e[0] - q[0]) / n, (e[1] - q[1]) / n)
    hits = []
    for o in lines:
        if o is t:
            continue
        for a, b in zip(o["pts"], o["pts"][1:]):
            h = _ray(e, d, a, b)
            L = math.dist(a, b)
            slant = L > 0 and abs(d[0] * (b[0] - a[0]) + d[1] * (b[1] - a[1])) / L > 0.5
            if h is not None and h <= CROSSOVER_REACH and slant:
                hits.append(h)
    if hits:
        h = min(hits)
        hit = (e[0] + d[0] * h, e[1] + d[1] * h)
        if end == 0:
            t["pts"].insert(0, hit)
        else:
            t["pts"].append(hit)


TUNNEL_HEADING = 5.0                     # its lines' ends' way, over at least this (a band's outline leaves
#                                          a 1.3 pt stub across its first point: Clayton Tunnel, Sussex 23)
TUNNEL_GAP = 120.0                       # a tunnel drawn dashed between two lines: at most this long


CARRY_TOUCH = 0.6                        # a short stroke starting this near a running line's end carries it on
CARRY_TURN = 45.0                        # ... turning at most this many degrees from it


def _carry_strokes(tracks: List[dict], dashes: List[List[Point]]) -> None:
    """A running line drawn as a chain of strokes whose last is shorter than MIN_TRACK (Victoria's crossovers 224
    and 222A, Kent 1: 9.5 and 7.3 pt) carried on by it: a short stroke in a line's colour that starts at the line's
    end and keeps about its direction. Each stroke carries on one line once (it may then be the end of another)."""
    if not dashes:
        return
    cos_max = math.cos(math.radians(CARRY_TURN))
    at: Dict[Tuple[int, int], List[int]] = {}           # each stroke by the squares its two ends are in
    for k, d in enumerate(dashes):
        for p in (d[0], d[-1]):
            at.setdefault((int(p[0] // 2), int(p[1] // 2)), []).append(k)
    used: set = set()

    def follow(t: dict, end: int) -> bool:
        h = _heading_at(t["pts"], end)
        if h is None:
            return False
        e = t["pts"][end]
        cx, cy = int(e[0] // 2), int(e[1] // 2)
        for k in sorted({k for i in (-1, 0, 1) for j in (-1, 0, 1) for k in at.get((cx + i, cy + j), ())} - used):
            d = dashes[k]
            if math.dist(d[0], e) <= CARRY_TOUCH:
                far = d[-1]
            elif math.dist(d[-1], e) <= CARRY_TOUCH:
                far = d[0]
            else:
                continue
            size = math.dist(e, far)
            if size < 1.0 or ((far[0] - e[0]) * h[0] + (far[1] - e[1]) * h[1]) / size < cos_max:
                continue
            t["pts"] = t["pts"] + [far] if end == -1 else [far] + t["pts"]
            used.add(k)
            return True
        return False
    for t in tracks:
        if t["kind"] == "running" and len(t["pts"]) >= 2:
            for end in (0, -1):
                while follow(t, end):
                    pass
    dashes[:] = [d for k, d in enumerate(dashes) if k not in used]


def _join_tunnels(tracks: List[dict], dashes: List[List[Point]]) -> None:
    """Join two running lines through a tunnel drawn as dashes between its portals (Sussex 56, Oxted): their ends
    face each other along one straight line (within TUNNEL_GAP) and two or more dashes in a line's colour lie on
    the way between, so the tunnel's line is added and a train runs through it."""
    if len(dashes) < 2:
        return
    mids = [((d[0][0] + d[-1][0]) / 2, (d[0][1] + d[-1][1]) / 2) for d in dashes]
    ends = []
    for t in tracks:
        if t["kind"] == "running" and len(t["pts"]) >= 2:
            for end in (0, -1):
                h = _heading_at(t["pts"], end, TUNNEL_HEADING)   # (past a band's end stub)
                if h is not None:
                    ends.append((t["pts"][end], h, id(t)))
    pairs = []
    for i, (pa, ha, ta) in enumerate(ends):
        for j in range(i + 1, len(ends)):
            pb, hb, tb = ends[j]
            if ta == tb:
                continue
            gap = math.dist(pa, pb)
            if not 3.0 <= gap <= TUNNEL_GAP:
                continue
            ux, uy = (pb[0] - pa[0]) / gap, (pb[1] - pa[1]) / gap
            if ha[0] * ux + ha[1] * uy < 0.995 or -(hb[0] * ux + hb[1] * uy) < 0.995:
                continue                          # not facing each other along one line
            on = sum(1 for m in mids if _seg_gap(m, pa, pb) <= 1.0 and
                     0.0 < (m[0] - pa[0]) * ux + (m[1] - pa[1]) * uy < gap)
            if on >= 2:
                pairs.append((gap, i, j))
    used: set = set()
    for _gap, i, j in sorted(pairs):              # each end joined once, to the nearest end facing it
        if i in used or j in used:
            continue
        used |= {i, j}
        tracks.append({"kind": "running", "pts": [ends[i][0], ends[j][0]]})


SPLIT_GAP = 14.0                         # a crossover's two halves this far apart, pointing at each other, are one


def _heading_at(pts: List[Point], end: int, over: float = 1.0) -> Optional[Point]:
    """The way a line runs out at its end `end` (0 or -1), over its last stretch of `over` points or more."""
    walk = pts if end == -1 else pts[::-1]
    e = walk[-1]
    q = next((q for q in reversed(walk[:-1]) if math.dist(q, e) >= over), None)
    if q is None:
        return None
    n = math.dist(q, e)
    return (e[0] - q[0]) / n, (e[1] - q[1]) / n


def _join_split_crossovers(tracks: List[dict]) -> None:
    """Make one line of a crossover drawn as two curved halves, the short straight middle between them left out as
    too short for track (Sussex 44's 1517A/B: two halves 10.6 points apart): two 'points' lines whose ends lie
    within SPLIT_GAP, each running out straight at the other. The second is added on to the first."""
    pts_of = [t for t in tracks if t["kind"] == "points" and len(t["pts"]) >= 2]
    used: set = set()
    for i, a in enumerate(pts_of):
        if id(a) in used:
            continue
        for b in pts_of[i + 1:]:
            if id(b) in used or b is a:
                continue
            done = False
            for ea in (0, -1):
                for eb in (0, -1):
                    pa, pb = a["pts"][ea], b["pts"][eb]
                    gap = math.dist(pa, pb)
                    if not 1.0 <= gap <= SPLIT_GAP:
                        continue
                    ha, hb = _heading_at(a["pts"], ea), _heading_at(b["pts"], eb)
                    if ha is None or hb is None:
                        continue
                    ux, uy = (pb[0] - pa[0]) / gap, (pb[1] - pa[1]) / gap
                    if ha[0] * ux + ha[1] * uy > 0.9 and -(hb[0] * ux + hb[1] * uy) > 0.9:
                        first = a["pts"] if ea == -1 else a["pts"][::-1]
                        second = b["pts"] if eb == 0 else b["pts"][::-1]
                        a["pts"] = first + second
                        b["kind"] = ""
                        used.add(id(b))
                        done = True
                        break
                if done:
                    break
            if done:
                break
    tracks[:] = [t for t in tracks if t["kind"]]


CURVE_REACH = 6.0                        # a crossover drawn as an S-curve ends this near alongside the line it joins


def _join_curved_crossovers(tracks: List[dict]) -> None:
    """Draw on to its line each end of a crossover drawn as an S-curve that finishes level, a little to the side of
    the line it joins (Sussex 25's 1861 to 1863, Sussex 44's 1517A/B): an end running alongside a running line or
    siding within CURVE_REACH, the crossover leaving that line (its other end well away from it), each end on a
    line of its own. _snap_ends leaves an end alongside a line as it is, for a siding drawn beside a running line;
    a crossover's end alongside its line is where it joins."""
    lines = [t for t in tracks if t["kind"] in ("running", "siding") and len(t["pts"]) >= 2]
    near_any = [t for t in tracks if t["kind"] in ("running", "siding", "points") and len(t["pts"]) >= 2]

    def on_line(t: dict, e: Point) -> bool:
        return any(_seg_gap(e, a, b) <= 2.5 for o in near_any if o is not t for a, b in zip(o["pts"], o["pts"][1:]))
    for t in tracks:
        pts = t["pts"]
        if t["kind"] != "points" or len(pts) < 3 or _length(pts) < 15:
            continue
        moves: Dict[int, Tuple[Point, int]] = {}
        for end in (0, -1):
            e = pts[end]
            if on_line(t, e):
                continue
            other = pts[-1 if end == 0 else 0]
            best = None
            for k, o in enumerate(lines):
                for a, b in zip(o["pts"], o["pts"][1:]):
                    d = _seg_gap(e, a, b)
                    if d > CURVE_REACH or (best is not None and d >= best[0]):
                        continue
                    if not _alongside(pts, end, a, b) or _seg_gap(other, a, b) < 2 * CURVE_REACH:
                        continue                      # (not level with it, or not leaving it: not its join)
                    dx, dy = b[0] - a[0], b[1] - a[1]
                    u = ((e[0] - a[0]) * dx + (e[1] - a[1]) * dy) / max(dx * dx + dy * dy, 1e-9)
                    if 0.0 < u < 1.0:
                        best = (d, (a[0] + u * dx, a[1] + u * dy), k)
            if best is not None:
                moves[end] = (best[1], best[2])
        if len(moves) == 2 and moves[0][1] == moves[-1][1]:
            continue                                  # both on the same line: it would vanish into it
        for end, (q, _k) in moves.items():
            if end == 0:
                pts.insert(0, q)
            else:
                pts.append(q)


def _alongside(pts: List[Point], end: int, a: Point, b: Point) -> bool:
    """The line pts, near its end `end`, runs parallel to the stretch a-b (within about 10 degrees)."""
    e = pts[end]
    walk = pts[::-1] if end == -1 else pts
    q = next((q for q in walk[1:] if math.dist(q, e) >= 3.0), walk[-1])
    ux, uy = q[0] - e[0], q[1] - e[1]
    vx, vy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(ux, uy) * math.hypot(vx, vy)
    return n > 0 and abs(ux * vx + uy * vy) / n > 0.985


def _length(pts: List[Point]) -> float:
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


BOX_MAX = 50.0                           # the largest signal box symbol drawn as siding strokes (points across)


def _drop_boxes(tracks: List[dict]) -> None:
    """Take out a box drawn as separate sidings' or lines' strokes meeting end to end (the signal box symbol;
    Norwood's carriage washer, Sussex 44), and the short lines drawn inside it."""
    cand = [i for i, t in enumerate(tracks) if t["kind"] in ("siding", "running") and len(t["pts"]) <= 3]
    seen: set = set()
    for start in cand:
        if start in seen:
            continue
        group, todo = {start}, [start]
        while todo:
            a = tracks[todo.pop()]["pts"]
            for j in cand:
                if j not in group and any(math.dist(p, q) < 2.5 for p in (a[0], a[-1])
                                          for q in (tracks[j]["pts"][0], tracks[j]["pts"][-1])):
                    group.add(j)
                    todo.append(j)
        seen |= group
        ends = [p for i in group for p in (tracks[i]["pts"][0], tracks[i]["pts"][-1])]
        closed = len(group) >= 3 and all(sum(1 for q in ends if math.dist(p, q) < 2.5) == 2 for p in ends)
        if not closed:
            continue
        xs, ys = [p[0] for i in group for p in tracks[i]["pts"]], [p[1] for i in group for p in tracks[i]["pts"]]
        x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        if min(x1 - x0, y1 - y0) < 6:
            continue                           # a thin loop, not a box
        if max(x1 - x0, y1 - y0) > BOX_MAX or len(group) > 8:
            continue                           # larger than the symbol: a loop of sidings, kept with what is inside
        for i in cand:
            if i in group or all(x0 - 1 <= p[0] <= x1 + 1 and y0 - 1 <= p[1] <= y1 + 1 for p in tracks[i]["pts"]):
                seen.add(i)
                tracks[i]["kind"] = ""
    tracks[:] = [t for t in tracks if t["kind"]]


def _labels(page, shown, left: float = 0.0, bottom: float = 0.0, turned: bool = False) -> List[dict]:
    """Every line of text with its centre and height, read character by character (labels at an angle, such as a
    siding's name drawn along it, are kept whole)."""
    tp = page.get_textpage()
    out: List[dict] = []
    runs: List[Tuple[List[str], List[tuple]]] = []
    word: List[str] = []
    boxes: List[tuple] = []

    def flush():
        if "".join(word).strip() and boxes:
            runs.append((list(word), list(boxes)))
        word.clear()
        boxes.clear()
    def centre(b):
        return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2

    def angle(a, b) -> float:
        (x1, y1), (x2, y2) = centre(a), centre(b)
        return math.degrees(math.atan2(y2 - y1, x2 - x1))
    spaced = False
    for i in range(tp.count_chars()):
        ch = tp.get_text_range(i, 1)
        if ch in ("\r", "\n", ""):
            flush()
            spaced = False
            continue
        if ch == " ":
            spaced = True
            word.append(ch)
            continue
        box = tp.get_charbox(i)
        if boxes:
            far = math.dist(centre(box), centre(boxes[-1])) > 25        # the next character is elsewhere
            level = len(boxes) > 1 and abs(angle(boxes[0], boxes[-1])) < 5      # a word written level...
            split = spaced and level and abs(box[1] - boxes[0][1]) > 1.5       # ...then text off its line: two
                                                                                # labels side by side ('Plat 1',
                                                                                # 'Plat 2' just above). Not
                                                                                # `turned`: flush() reads that.
            if far or split:
                flush()
        spaced = False
        word.append(ch)
        boxes.append(box)
    flush()
    if not turned:
        runs = _rejoin_words(runs)
    for chars, bxs in ([] if turned else _interleaved(runs)) or runs:
        text = " ".join("".join(chars).split())
        l, r = min(b[0] for b in bxs), max(b[2] for b in bxs)
        b_, t = min(b[1] for b in bxs), max(b[3] for b in bxs)
        x, y = shown((l + r) / 2 - left, (b_ + t) / 2 - bottom)
        size = max((bx[2] - bx[0]) if turned else (bx[3] - bx[1]) for bx in bxs)   # a character's height
        two = _ISLAND.match(text)
        if two:                                # an island's two platforms in one label ('P3 P4'): two labels,
            heights = _part_heights(two, bxs)  # the first named on the track above - unless the two are written
            for k, (part, dy) in enumerate(((two.group(1), -0.5), (two.group(2), 0.5))):     # at two heights
                mid = heights[k] if heights else (b_ + t) / 2              # ('P 1P 2', Beckenham Junction on
                px, py = shown(l + (r - l) * (0.25 + 0.5 * k) - left, mid - bottom)          # Kent 5: P 2 higher)
                out.append({"text": part, "x": round(px, 1), "y": round(py + (0 if heights else dy), 1),
                            "size": round(size, 1)})
            continue
        out.append({"text": text, "x": round(x, 1), "y": round(y, 1), "size": round(size, 1)})
    return _stacked_roads(_stacked_platforms(out))


_PLAT_WORD = re.compile(r"(?i)^(?:platform|plat)\.?$")
_PLAT_NO = re.compile(r"^\d{1,2}[A-Za-z]?$")


def _stacked_platforms(labels: List[dict]) -> List[dict]:
    """A platform's name written on two lines ('Platform' over '2', or '1' over 'Platform', inside Bowes Park's
    island in the LNE book) made one label 'Platform 2', half way between the two: the number directly above or
    below the word, as wide as it is centred, within a line and a half of it."""
    used: set = set()
    joined: Dict[int, dict] = {}
    for i, lb in enumerate(labels):
        if i in used or not _PLAT_WORD.match(lb["text"]):
            continue
        near = [(abs(o["y"] - lb["y"]), j) for j, o in enumerate(labels) if j not in used and j != i
                and _PLAT_NO.match(o["text"]) and abs(o["x"] - lb["x"]) < 4
                and 0 < abs(o["y"] - lb["y"]) < 1.6 * max(lb["size"], o["size"], 1.0)
                and -1.0 < o["size"] - lb["size"] <= 1.5]     # (the number may be written larger: Lewisham's '4')
        if near:
            j = min(near)[1]
            used |= {i, j}
            no = labels[j]
            joined[i] = {"text": f"{lb['text']} {no['text']}", "x": lb["x"], "y": round((lb["y"] + no["y"]) / 2, 1),
                         "size": lb["size"]}
    return [joined.get(k, lb) for k, lb in enumerate(labels) if k in joined or k not in used]


_ROAD_WORD = re.compile(r"(?i)^(?:sidings?|road|loop|shed|neck|headshunt)$")
_ONE_WORD = re.compile(r"^[A-Za-z][A-Za-z.&'-]*$")


def _stacked_roads(labels: List[dict]) -> List[dict]:
    """A road's name written one word a line ('Run' / 'Round' / 'Siding' at Bedford St Johns, the WCML book) made
    one label 'Run Round Siding': a road word (Siding, Road, Loop...) with one or two single words directly above it,
    each centred on it, about the same size, within two lines of the next."""
    used: set = set()
    joined: Dict[int, dict] = {}
    for i, lb in enumerate(labels):
        if i in used or not _ROAD_WORD.match(lb["text"].strip()):
            continue
        stack, top = [i], lb
        while len(stack) < 3:
            size = max(top["size"], 1.0)
            above = [(top["y"] - o["y"], j) for j, o in enumerate(labels) if j not in used and j not in stack
                     and _ONE_WORD.match(o["text"].strip()) and abs(o["x"] - lb["x"]) < 2.0
                     and abs(o["size"] - lb["size"]) < 0.5 and 0 < top["y"] - o["y"] < 2.0 * size]
            if not above:
                break
            j = min(above)[1]
            stack.append(j)
            top = labels[j]
        if len(stack) < 2:
            continue
        parts = [labels[k] for k in reversed(stack)]
        used |= set(stack)
        joined[i] = {"text": " ".join(p["text"].strip() for p in parts), "x": lb["x"],
                     "y": round(sum(p["y"] for p in parts) / len(parts), 1), "size": lb["size"]}
    return [joined.get(k, lb) for k, lb in enumerate(labels) if k in joined or k not in used]


_ISLAND = re.compile(r"^((?:P|Plat|Platform)\.?\s*\d{1,2}[A-Za-z]?)\s*((?:P|Plat|Platform)\.?\s*\d{1,2}[A-Za-z]?)$",
                     re.I)                     # ('P 1P 2': written with no space between, Kent 5)
STAGGER = 1.0                                  # an island label's two parts this far apart up the page: own heights


def _part_heights(two, bxs) -> Optional[Tuple[float, float]]:
    """The heights (PDF y) of an island label's two parts, each from its own characters, when each is written level
    and the two clearly apart up the page; None when level together, or written along a slant or up the page
    (Sussex 66, 91: the parts' heights then say nothing of the tracks), or the characters cannot be told apart."""
    n1 = len(two.group(1).replace(" ", ""))
    if len(bxs) != n1 + len(two.group(2).replace(" ", "")):
        return None
    parts = (bxs[:n1], bxs[n1:])
    mids = [[(b[1] + b[3]) / 2 for b in part] for part in parts]
    if any(max(m) - min(m) >= STAGGER for m in mids):
        return None
    ys = [sum(m) / len(m) for m in mids]
    return (ys[0], ys[1]) if abs(ys[0] - ys[1]) >= STAGGER else None


def _level(bxs: Sequence[tuple]) -> bool:
    """The characters (their boxes) sit on one level line."""
    return max(b[1] for b in bxs) - min(b[1] for b in bxs) < 0.8


def _rejoin_words(runs: List[Tuple[List[str], List[tuple]]]) -> List[Tuple[List[str], List[tuple]]]:
    """A run of text the PDF broke off mid-word put back on to the run it carries on: Sussex 70 writes 'UP CARR', then
    a '2' far away, then 'IAGE SIDING' on from the 'R', which would otherwise read as two labels. Joined only when the
    second run starts on the same level line, in the same size, less than a third of a character's height after the
    first ends, and the words either side of the join are letters only (one word carried on: never a name and a
    signal written next to it, 'JUBILEE SIDINGS' 'AD2047', nor two numbers)."""
    out: List[Tuple[List[str], List[tuple]]] = []
    for chars, bxs in runs:
        mine = None
        words = "".join(chars).split()
        if bxs and words and words[0].isalpha() and _level(bxs):
            h = max(b[3] - b[1] for b in bxs)
            for k, (c2, b2) in enumerate(out):
                before = "".join(c2).split()
                if not before or not before[-1].isalpha() or not _level(b2) or abs(b2[-1][1] - bxs[0][1]) > 0.8 or \
                        abs(max(q[3] - q[1] for q in b2) - h) > 0.6:
                    continue
                if -0.3 <= bxs[0][0] - b2[-1][2] < h / 3:
                    mine = k
                    break
        if mine is None:
            out.append((list(chars), list(bxs)))
            continue
        c2, b2 = out[mine]
        while c2 and c2[-1] == " ":
            c2 = c2[:-1]
        out[mine] = (c2 + list(chars), b2 + list(bxs))
    return out


def _interleaved(runs: List[Tuple[List[str], List[tuple]]]) -> List[Tuple[List[str], List[tuple]]]:
    """Runs of text written over each other on one line made one, their characters in order across: a book that
    writes 'NO.1  12 CARS' as 'NO', 'CARS' then '.1 12' over the gap would otherwise give 'NO CARS' and '.1 12'.
    Spaces go where the gap between two characters is wider than a third of their height. [] when no runs were
    joined (the runs as read are kept)."""
    joined = False
    out: List[Tuple[List[str], List[tuple]]] = []
    for chars, bxs in runs:
        keep = [(c, b) for c, b in zip([c for c in chars if c != " "], bxs)]
        mine = None
        if _level(bxs):
            h = max(b[3] - b[1] for b in bxs)
            l, r = min(b[0] for b in bxs), max(b[2] for b in bxs)
            for k, (_c2, b2) in enumerate(out):
                if not _level(b2) or abs(b2[0][1] - bxs[0][1]) > 0.8 or abs(max(q[3] - q[1] for q in b2) - h) > 0.6:
                    continue
                l2, r2 = min(q[0] for q in b2), max(q[2] for q in b2)
                if (l2 - 0.5 <= l and r <= r2 + 0.5) or (l - 0.5 <= l2 and r2 <= r + 0.5):  # one inside the other
                    mine = k
                    break
        if mine is None:
            out.append((list(chars), list(bxs)))
            continue
        joined = True
        old_chars, old_boxes = out[mine]
        pairs = [(c, b) for c, b in zip([c for c in old_chars if c != " "], old_boxes)] + keep
        pairs.sort(key=lambda cb: cb[1][0])
        h = max(b[3] - b[1] for _c, b in pairs)
        text: List[str] = []
        for i, (c, b) in enumerate(pairs):
            if i and b[0] - pairs[i - 1][1][2] > h / 3:
                text.append(" ")
            text.append(c)
        out[mine] = (text, [b for _c, b in pairs])
    return out if joined else []


def _read_all(pdf_path: str) -> List[dict]:
    """Every page's layout (in one helper process), a page drawn twice in the book once (_copies); a PDF over
    PDF_MAX_PAGES is refused (TooLargeError)."""
    import pypdfium2 as pdfium
    from rstools import limits
    pdf = pdfium.PdfDocument(pdf_path)            # opened once for the whole book (IMP-17)
    try:
        count = len(pdf)
        limits.check_pages(count, pdf_path)
        heads = [_page_head(pdf, i) for i in range(count)]
        skip = _copies(heads)
        pages = [read_page_layout(pdf_path, i, pdf, known=lb) for i, _w, _h, lb in heads if i not in skip]
        pages, family = _book_rules(pages, lambda again, rules: [read_page_layout(pdf_path, i, pdf, False, rules)
                                                                 for i in again], pdf_path)
        allow = book_rules(family, pdf_path)
        return _noted(_family(_thin_style(pages, lambda again: [read_page_layout(pdf_path, i, pdf, True, allow)
                                                                for i in again]), family), skip)
    finally:
        pdf.close()


THIN, SHADED = "thin_style", "shaded_left_out"
DASHED = "dash"                     # (kept with a track drawn dashed or dotted: Track.dashed)
# How each drawing family's books are read: a change to the reading of one family's books only (a rule in its
# FAMILY_RULES) adds one to its number, so only those books are read again; a change to every book's adds to FORMAT.
FAMILY_FORMAT: Dict[str, int] = {"track bands": 2, "line bands": 1, "thin lines": 1, "strip": 1}    # (track
# bands 2: its black lines)
FAMILY_FORMAT_KEY = "family_format"
RULES = "rules"                     # (kept with each page: the style rules used on it, and how many times)
FAMILY = "family"                   # (kept with each page: its book's drawing family, book_family)

# The style rules: ways a book draws its track that the reader knows, each used only on pages drawn that way.
STYLE_RULES = (
    "dash_dot",            # black dash-dot lines are running lines (the EM book's slows)
    "red_dash_dot",        # thin red dash-dot lines are running lines (the LNE book's track-circuit pages)
    "fine_dots",           # fine red lines of round dots are sidings (the LNE book's Letchworth EMU Sidings)
    "dot_bars",            # a row of small black dots drawn as one shape is a siding (the WCML book's Jowett)
    "strip_black",         # thick black lines that are not frames or rulers are track (the Anglia book)
    "dotted_sidings",      # thin dotted black or red lines are sidings (the strip books)
    "bars_as_lines",       # a page with no lines found: the yellow bars drawn over them are its lines
    "line_bands",          # running lines drawn as thin filled bands, blue or grey (the Wessex book)
    "red_roads",           # long level red lines away from the running lines are roads (Kent, Sussex, Wessex)
    "band_links",          # a thin band carrying a drawn line on is that line (Havant, Wessex 49; Sussex 90)
    "yellow_lines",        # a strong yellow line with no track under it is a running line (the LNE book)
    "grey_platforms",      # a grey block with 'Platform 7' in it is a platform (the Anglia book)
    "track_bands",         # tracks drawn as filled bands and platforms as red blocks (the WCML book)
    "square_frames",       # a line turning square is a frame or a boundary, not track (_square_corner)
    "mileage_axes",        # a level line just above a strip's mileage ticks is its axis (the strip books)
    "letter_circles",      # a small round outline in a platform's colour is a connector's circle ('A')
    "click_maps",          # a map of the book's pages to click on has no track (its roads and rivers)
    "bridge_marks",        # a short bracket across the lines is a bridge's mark, not track (_bridge_mark)
    "note_boxes",          # a thick box in a platform's colour naming no platform is a box of notes (_note_box)
    "rrv_arrows",          # the upright arrow from an 'RRV' box to its line is not track (_rrv_stem)
    "platform_blocks",     # a red block with 'Platform 2' in it is a platform (the LNE and EM books, _red_block)
    "black_bands",         # a long thin black band is a plain line, on a page drawn in bands (the WCML book)
)
NOT_TRACK = frozenset({"square_frames", "mileage_axes", "letter_circles", "click_maps"})     # (every family's)
# (not bridge_marks on the books drawn in bands: a band's outline, its two thin ends turned the same way, is one;
# nor note_boxes on the WCML book, whose platforms are thick red blocks, some with no number in them)

# The drawing families (book_family) and the style rules each uses. A rule is left out of a family where it was
# found to misread that family's pages, each checked against the real books (packaging/trackmap_check.py) and by
# eye. A new rule goes into the families whose books draw that way; the check shows every page it moves.
FAMILY_RULES: Dict[str, FrozenSet[str]] = {
    # the WCML book. Not band_links: the bands it would join are read as lines anyway
    "track bands": frozenset({"track_bands", "dot_bars", "yellow_lines", "bars_as_lines", "black_bands"}) | NOT_TRACK,
    # the Wessex book: track_bands for its provisional resignalling pages (Wessex 11's copy, 85, 86, 104...: their
    # running lines drawn as red bands). Not strip_black: it read outlines as track (Wessex 10, 83)
    "line bands": frozenset({"line_bands", "track_bands", "red_roads", "band_links", "bars_as_lines",
                             "yellow_lines", "dotted_sidings", "bridge_marks", "note_boxes", "rrv_arrows"})
                  | NOT_TRACK,
    # the Sussex and Kent books. Not strip_black (Slade Green Depot's shed outlines, Kent 82) or dotted_sidings
    # (dotted lines on the overview maps)
    "thin lines": frozenset({"red_roads", "band_links", "bars_as_lines", "yellow_lines", "bridge_marks",
                             "note_boxes", "rrv_arrows"}) | NOT_TRACK,
    # the strip books: track_bands for the LNE book's Moorgate branch, drawn as bands (LNE pages 122-123)
    "strip": frozenset({"dash_dot", "red_dash_dot", "fine_dots", "dot_bars", "strip_black", "dotted_sidings",
                        "bars_as_lines", "yellow_lines", "grey_platforms", "track_bands", "note_boxes",
                        "platform_blocks"}) | NOT_TRACK,
}

# A book with a rule of its family it does not use, found by a word in the PDF's name (a book under another name
# is read by its family's rules alone).
BOOK_RULES_LEFT_OUT: Dict[str, FrozenSet[str]] = {
    "anglia": frozenset({"track_bands"}),       # its level crossings' striped bars are not tracks (Anglia 26-165)
}


def book_rules(family: str, pdf_path: str = "") -> FrozenSet[str]:
    """The style rules a book of this family uses (FAMILY_RULES), less those its own name leaves out
    (BOOK_RULES_LEFT_OUT)."""
    name = os.path.basename(pdf_path).lower()
    left_out = frozenset().union(*(rules for word, rules in BOOK_RULES_LEFT_OUT.items() if word in name))
    return FAMILY_RULES[family] - left_out


def book_family(pages: Sequence[dict]) -> str:
    """How a book draws its track, from its pages as first read: 'track bands' (the WCML book: half its pages or
    more are drawn as filled bands), 'line bands' (the Wessex book: a quarter or more of its pages have running
    lines drawn as thin filled bands), 'thin lines' (the Sussex and Kent books: most pages drawn in thin lines of
    KINDS' colours) or 'strip' (the strip-diagram books: East Midlands, LNE, Anglia). A new book, or a new edition,
    is placed the same way."""
    drawn = [p for p in pages if p.get("tracks")]
    if not drawn:
        return "strip"

    def share(rule: str) -> float:
        return sum(1 for p in drawn if (p.get(RULES) or {}).get(rule)) / len(drawn)
    if share("track_bands") >= 0.5:
        return "track bands"
    if share("line_bands") >= 0.25:
        return "line bands"
    if 2 * sum(1 for p in drawn if p.get(THIN)) > len(drawn):
        return "thin lines"
    return "strip"


def _book_rules(pages: List[dict], read_again: Callable[[List[int], FrozenSet[str]], List[dict]],
                pdf_path: str = "") -> Tuple[List[dict], str]:
    """The book's pages that used a style rule its family does not (book_family, FAMILY_RULES) read again without
    it: (the pages, the book's family). read_again(page indexes, rules allowed) -> those pages, read so."""
    family = book_family(pages)
    allow = book_rules(family, pdf_path)
    again = [int(p["index"]) for p in pages if set(p.get(RULES) or {}) - allow]
    if again:
        fresh = {int(p["index"]): p for p in read_again(again, allow)}
        pages = [fresh.get(int(p["index"]), p) for p in pages]
    return pages, family


def _family(pages: List[dict], family: str) -> List[dict]:
    """The book's pages, each noting the family the book was read as (FAMILY)."""
    for p in pages:
        p[FAMILY] = family
    return pages


def _thin_style(pages: List[dict], read_again: Callable[[List[int]], List[dict]]) -> List[dict]:
    """A book drawing most of its pages in thin lines of KINDS' colours (the Sussex and Kent books): its few pages
    with fewer such lines (Dorking, Sussex 37: its sidings and points in other shades of green and red) read again
    as its other pages are, so their sidings are not left out. read_again(page indexes) -> those pages, read so.
    The page's THIN / SHADED notes are taken off."""
    drawn = [p for p in pages if p.get("tracks")]
    if drawn and 2 * sum(1 for p in drawn if p.get(THIN)) > len(drawn):
        again = [int(p["index"]) for p in pages if p.get(SHADED)]
        if again:
            fresh = {int(p["index"]): p for p in read_again(again)}
            pages = [fresh.get(int(p["index"]), p) for p in pages]
    for p in pages:
        p.pop(THIN, None)
        p.pop(SHADED, None)
    return pages


def _read_pages(pdf_path: str, indexes: List[int], thin_book: bool = True,
                allow: Optional[FrozenSet[str]] = None) -> List[dict]:
    """Pages read again (in the helper process): as a thin-line book's (_thin_style), or with only the style rules
    its family uses (_book_rules)."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(pdf_path)
    try:
        return [read_page_layout(pdf_path, i, pdf, thin_book, allow) for i in indexes]
    finally:
        pdf.close()


PAGE_CHUNK = 6          # pages read per call to the helper process (so a book's progress can be shown)
HEAD_CHUNK = 24         # ... pages' labels read per call, first (copies found from them before the tracks are read)
HEAD_SHARE = 0.3        # ... the share of the progress bar for reading the labels


Head = Tuple[int, float, float, List[dict]]     # a page's index, width, height and labels (read before its tracks)


def _page_head(pdf, index: int) -> Head:
    page = pdf[index]
    width, height = page.get_size()
    left, bottom, right, top = page.get_mediabox()
    shown = _page_point(page.get_rotation(), right - left, top - bottom)
    return index, round(width, 1), round(height, 1), _labels(page, shown, left, bottom,
                                                             page.get_rotation() in (90, 270))


def _read_heads(pdf_path: str, start: int, stop: int) -> Tuple[int, List[Head]]:
    """(the book's page count, the labels of pages start..stop-1, as _page_head); a PDF over PDF_MAX_PAGES is
    refused (TooLargeError), as _read_all does."""
    import pypdfium2 as pdfium
    from rstools import limits
    pdf = pdfium.PdfDocument(pdf_path)
    try:
        count = len(pdf)
        limits.check_pages(count, pdf_path)
        return count, [_page_head(pdf, i) for i in range(start, min(stop, count))]
    finally:
        pdf.close()


def _read_known(pdf_path: str, heads: List[Head]) -> List[dict]:
    """The layouts of these pages, their labels read already (_read_heads)."""
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(pdf_path)
    try:
        return [read_page_layout(pdf_path, i, pdf, known=labels) for i, _w, _h, labels in heads]
    finally:
        pdf.close()


COPIES = "copies"                       # (kept with a map: each page drawn twice in its book -> the copy read)


def _copies(heads: Sequence[Head]) -> Dict[int, int]:
    """The book's pages drawn twice in it, left unread: page index -> the copy read in its place (copies.in_book:
    the East Midlands book's track-circuit copies of its pages, about half its pages)."""
    from .copies import in_book
    return in_book([(i, w, h, [(lb["text"], lb["x"], lb["y"]) for lb in labels]) for i, w, h, labels in heads])


def _noted(pages: List[dict], skip: Mapping[int, int]) -> List[dict]:
    """The pages read, the first noting which pages were left unread as copies of which (COPIES)."""
    if pages and skip:
        pages[0][COPIES] = {str(i): k for i, k in sorted(skip.items())}
    return pages


READERS_MAX = 4        # helper processes reading one book, at most ...
READERS_MEMORY_MB = 600  # ... and all the books being read, every thread but one, as free memory allows (below normal
#                          priority, so the PC stays easy to use; rstools.cores: 16 threads, 15 helpers)
_READERS: Optional[threading.BoundedSemaphore] = None
_READERS_MADE = threading.Lock()


def _all_readers() -> threading.BoundedSemaphore:
    """The helpers all the books being read share (made when the first book is read)."""
    global _READERS
    with _READERS_MADE:
        if _READERS is None:
            from rstools import cores
            _READERS = threading.BoundedSemaphore(cores.helpers(mb_each=READERS_MEMORY_MB))
        return _READERS


def _readers(want: int) -> int:
    """How many helper processes a book may be read with: up to `want`, less those other books being read hold
    (one always). Each one taken is given back with _readers_done."""
    got, pool = 1, _all_readers()
    while got < want and pool.acquire(blocking=False):
        got += 1
    return got


def _readers_done(got: int) -> None:
    pool = _all_readers()
    for _ in range(got - 1):
        pool.release()


def _read_book(pdf_path: str, progress: Callable[[float], None]) -> List[dict]:
    """Every page's layout, read a few pages at a time in helper processes (several at once, below normal priority,
    so a long book is read on the cores the PC can spare), with progress(fraction done). The pages are put back in
    order, so the book reads the same however many helped."""
    from rstools.isolate import helper
    pages: List[dict] = []
    workers = _readers(READERS_MAX)
    try:
        with helper(os.path.basename(pdf_path), workers) as call:
            count, heads = call(_read_heads, pdf_path, 0, HEAD_CHUNK)       # each page's labels first (a third
            done = [len(heads)]                                             # of the time), its copies found
            progress(HEAD_SHARE * min(1.0, done[0] / max(count, 1)))

            def got_heads(_i, got):
                done[0] += len(got[1])
                progress(HEAD_SHARE * min(1.0, done[0] / max(count, 1)))
            for _n, part in call.all(_read_heads, [(pdf_path, s, s + HEAD_CHUNK)
                                                   for s in range(len(heads), count, HEAD_CHUNK)], got_heads):
                heads += part
            skip = _copies(heads)
            todo = [h for h in heads if h[0] not in skip]
            read = [0]

            def got_pages(_i, got):
                read[0] += len(got)
                progress(HEAD_SHARE + (1 - HEAD_SHARE) * min(1.0, read[0] / max(len(todo), 1)))
            for part in call.all(_read_known, [(pdf_path, todo[s:s + PAGE_CHUNK])
                                               for s in range(0, len(todo), PAGE_CHUNK)], got_pages):
                pages += part
            pages, family = _book_rules(pages, lambda again, rules: call(_read_pages, pdf_path, again, False, rules),
                                        pdf_path)
            allow = book_rules(family, pdf_path)
            return _noted(_family(_thin_style(pages, lambda again: call(_read_pages, pdf_path, again, True, allow)),
                                  family), skip)
    finally:
        _readers_done(workers)


# --------------------------------------------------------------------------- the map kept in the data folder
def store_dir() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "trackmaps")


def import_map(pdf_path: str, log: Callable[[str], None] = lambda m: None,
               progress: Optional[Callable[[float], None]] = None, name: str = "") -> str:
    """Read a track diagram PDF and keep its layout in the data folder; returns the name it is kept under. The PDF
    itself is not copied. progress(fraction of the pages read), when given: the book is read a few pages at a time.
    name: a kept map read again, kept under its own name (its PDF may now be the Imported files copy, which can be
    named 'Sussex (2).pdf'); a new map is named after its PDF."""
    from rstools import limits
    from rstools.fsutil import safe_stem
    from rstools.isolate import run
    if not os.path.isfile(pdf_path):
        from rstools.fsutil import no_file
        raise TrackMapError(no_file(pdf_path))
    try:
        limits.check_pdf(pdf_path)
    except OSError as exc:
        raise TrackMapError(sentence(exc))
    log(f"Reading the track layout from {os.path.basename(pdf_path)}...")
    try:
        pages = (run(_read_all, pdf_path, name=os.path.basename(pdf_path)) if progress is None
                 else _read_book(pdf_path, progress))
    except OSError as exc:
        raise TrackMapError(f"'{os.path.basename(pdf_path)}' could not be read as a track diagram PDF "
                            f"({because(exc)}).")
    except Exception as exc:                  # PDFium's own errors: not a PDF, password protected...
        raise TrackMapError(f"'{os.path.basename(pdf_path)}' could not be read as a track diagram PDF "
                            f"({because(exc)}).")
    if not any(p["tracks"] for p in pages):
        raise TrackMapError(f"'{os.path.basename(pdf_path)}' has no track drawn as lines that the app can read "
                            "(a scanned or picture-only PDF cannot be used).")
    if not name:
        name = safe_stem(os.path.splitext(os.path.basename(pdf_path))[0])[:80]
        if name + ".json.gz" == NOT_A_MAP:
            name += " map"                   # never over the TPR lengths kept beside the maps
    try:
        os.makedirs(store_dir(), exist_ok=True)
    except OSError as exc:
        raise TrackMapError(f"The settings folder could not be written ({because(exc)}).")
    keep = kept_pages(name)                  # trimmed to the pages a timetable uses (trim_map): still trimmed
    if keep is not None:
        pages = [p for p in pages if p.get("index") in keep]
    _write_map(name, pdf_path, pages)
    log(f"Track layout of {plural_pages(len(pages))} kept as '{name}'"
        + (" (trimmed to the pages in use)." if keep is not None else "."))
    return name


def _write_map(name: str, pdf_path: str, pages: List[dict]) -> None:
    from rstools.fsutil import atomic_path
    path = os.path.join(store_dir(), name + ".json.gz")
    family = next((str(p[FAMILY]) for p in pages if p.get(FAMILY)), "")
    try:
        with atomic_path(path) as tmp, gzip.open(tmp, "xt", encoding="utf-8") as fh:
            json.dump({"source": os.path.basename(pdf_path), "path": os.path.abspath(pdf_path), "format": FORMAT,
                       FAMILY: family, FAMILY_FORMAT_KEY: FAMILY_FORMAT.get(family, 0), "pages": pages}, fh,
                      separators=(",", ":"))
    except OSError as exc:
        raise TrackMapError(f"The track map '{name}' could not be kept in the settings folder ({because(exc)}).")
    with _LOAD_LOCK:
        _LOADED.pop(path, None)
    _write_info(path, (FORMAT, os.path.abspath(pdf_path), family, FAMILY_FORMAT.get(family, 0)))


# --------------------------------------------------------------------------- maps trimmed to the pages in use
def _trim_path(name: str) -> str:
    return os.path.join(store_dir(), name + TRIM_NOTE)


TRIM_NOTE = ".trim.json"                 # beside a trimmed map: the page indexes kept (read again: still trimmed)


def kept_pages(name: str) -> Optional[set]:
    """The page indexes a trimmed map keeps (None: not trimmed, every page kept)."""
    from rstools.fsutil import read_json
    try:
        got = read_json(_trim_path(name))
        keep = got.get("keep") if isinstance(got, dict) else None
        return {int(i) for i in keep} if isinstance(keep, list) else None
    except (OSError, ValueError, TypeError):
        return None


def trim_map(name: str, keep: set) -> Tuple[int, int]:
    """Keep only the pages `keep` (indexes) of a kept map - in the data folder, and whenever it is read again from
    its PDF; (pages kept, pages dropped). Every page comes back with untrim_map."""
    from rstools.fsutil import write_json
    path = os.path.join(store_dir(), name + ".json.gz")
    try:
        data = _read_capped(path)
    except (OSError, ValueError, EOFError) as exc:
        raise TrackMapError(f"The track map '{name}' could not be read ({because(exc)}).")
    pages = [p for p in data.get("pages", []) if isinstance(p, dict)]
    kept = [p for p in pages if p.get("index") in keep]
    if not kept:
        raise TrackMapError(f"No page of the track map '{name}' would be kept: it was left as it is.")
    try:
        write_json(_trim_path(name), {"keep": sorted(keep)})
    except OSError as exc:
        raise TrackMapError(f"The settings folder could not be written ({because(exc)}).")
    if len(kept) < len(pages):
        _write_map(name, str(data.get("path") or data.get("source") or name), kept)
    return len(kept), len(pages) - len(kept)


def untrim_map(name: str) -> str:
    """Bring back every page of a trimmed map, by reading its PDF again (the map's name; TrackMapError when the PDF
    is no longer where it was)."""
    path = map_source(name)[1]
    if not path or not os.path.isfile(path):
        raise TrackMapError(f"The PDF of the track map '{name}' is no longer at {path or 'its old place'}: add it "
                            "again to bring back all its pages.")
    from rstools.fsutil import temp_path
    note, aside = _trim_path(name), ""
    try:                                 # set aside (so every page is read), put back if the read fails
        if os.path.exists(note):
            aside = temp_path(note)
            os.replace(note, aside)
    except OSError as exc:
        raise TrackMapError(f"The settings folder could not be written ({because(exc)}).")
    try:
        done = import_map(path, name=name)
    except BaseException:
        if aside:
            try:
                os.replace(aside, note)  # (still trimmed, and still listed as trimmed)
            except OSError:
                pass
        raise
    if aside:
        try:
            os.remove(aside)
        except OSError:
            pass
    return done


def plural_pages(n: int) -> str:
    from rstools.naming import plural
    return plural(n, "page")


def stored_maps() -> List[str]:
    """The names of the track maps kept in the data folder."""
    try:
        return sorted(f[:-len(".json.gz")] for f in os.listdir(store_dir())
                      if f.endswith(".json.gz") and f != NOT_A_MAP)
    except OSError:
        return []


NOT_A_MAP = "lengths.json.gz"           # the TPR lengths, kept beside the maps (rstools.trackmap.lengths)
KEEP_LOADED = 16                         # maps kept read in memory (the ones opened most recently): more than a
                                         # set of books, as a search reads every one (7 books with room for 6 read
                                         # each from disk on every search); about 15 MB each
Info = Tuple[int, str, str, int]         # how a kept map was read: FORMAT, its PDF, its family, FAMILY_FORMAT
_LOADED: "OrderedDict[str, Tuple[Tuple[float, int, Tuple[str, int, int]], List[MapPage], Info]]" = OrderedDict()
_LOAD_LOCK = threading.Lock()


def load_map(name: str) -> List[MapPage]:
    """A kept track map's pages (read once while the file is unchanged; callers must not change them)."""
    return _load(name)[0]


def map_source(name: str) -> Tuple[int, str]:
    """(how the kept map was read: FORMAT then, the PDF it was read from - '' when not known). Read from the small
    note kept beside the map, so the map itself is only read when the note is missing or older than the map. A PDF
    moved or deleted since is read from its copy in Imported files where there is one."""
    from rstools.imported import find
    fmt, src = _read_as(name)[:2]
    return fmt, find(src)


def _read_as(name: str) -> Info:
    """How the kept map was read (Info), from its small note where that is up to date, else from the map."""
    path = os.path.join(store_dir(), name + ".json.gz")
    from rstools.fsutil import read_json
    try:
        note = read_json(_info_path(path))
        if (isinstance(note, dict) and note.get("stamp") == _stamp(path) and isinstance(note.get("format"), int)
                and isinstance(note.get("path"), str)):
            family, ffmt = note.get(FAMILY), note.get(FAMILY_FORMAT_KEY)
            return (note["format"], note["path"], family if isinstance(family, str) else "",
                    ffmt if isinstance(ffmt, int) else 0)
    except (OSError, ValueError):
        pass
    return _load(name)[1]


def _info_path(path: str) -> str:
    return path[:-len(".json.gz")] + ".info.json"


def _stamp(path: str) -> List[int]:
    st = os.stat(path)
    return [st.st_mtime_ns, st.st_size]


def _write_info(path: str, info: Info) -> None:
    from rstools.fsutil import write_json
    try:
        write_json(_info_path(path), {"format": info[0], "path": info[1], FAMILY: info[2],
                                      FAMILY_FORMAT_KEY: info[3], "stamp": _stamp(path)})
    except OSError:
        pass                                 # only a quicker way to read the map's format; the map still opens


def outdated_maps() -> List[Tuple[str, str]]:
    """The kept maps read by an older version of the app (they may miss track), with their PDF ('' when not
    known): read before FORMAT, or before their drawing family's FAMILY_FORMAT (a change for one family reads only
    its books again)."""
    out = []
    for name in stored_maps():
        try:
            fmt, src, family, ffmt = _read_as(name)
        except TrackMapError:
            continue
        if fmt < FORMAT or ffmt < FAMILY_FORMAT.get(family, 0):
            from rstools.imported import find
            out.append((name, find(src)))
    return out


def _read_capped(path: str) -> dict:
    """The kept map's JSON, refusing one that unpacks to more than TRACKMAP_MAX_BYTES."""
    from rstools import limits
    limit = limits.get("TRACKMAP_MAX_BYTES")
    from rstools.fsutil import read_most
    with gzip.open(path, "rb") as fh:
        raw = read_most(fh, limit)
    if len(raw) > limit:
        raise limits.TooLargeError(f"'{os.path.basename(path)}' unpacks to more than "
                                   f"{limits.size_text(limit)}, larger than any real track map, so it was not "
                                   f"opened. If it is genuine, raise '{limits.label('TRACKMAP_MAX_BYTES')}' in "
                                   "Settings > File limits.")
    return json.loads(raw.decode("utf-8"))


def _load(name: str) -> Tuple[List[MapPage], Info]:
    from rstools import limits
    path = os.path.join(store_dir(), name + ".json.gz")
    try:
        st = os.stat(path)
        from .fixes import user_stamp
        stamp = (st.st_mtime, st.st_size, user_stamp())         # (the user's own fixes edited: loaded again)
        with _LOAD_LOCK:
            hit = _LOADED.get(path)
            if hit is not None and hit[0] == stamp:
                _LOADED.move_to_end(path)
                return hit[1], hit[2]
        limits.check_size(path, "PDF_MAX_BYTES", "track map")
        data = _read_capped(path)
        pages = [page_from_dict(p) for p in data.get("pages", [])]
        for page in pages:                     # kept before the book's own titles were looked for (LOW-145)
            if not page.title:
                page.title = page_title([(lb.text, lb.size) for lb in page.labels], str(data.get("source") or ""))
        from .fixes import aliases, apply, for_book
        fixes = for_book(str(data.get("source") or data.get("path") or name))
        for page in pages if fixes else ():    # the book's own faults put right (map_fixes.csv)
            mine = fixes.get(" ".join(page.title.split()).casefold())
            if mine:
                page.tracks = apply(page.tracks, mine, Track)
                page.aliases = aliases(mine)
        info = (int(data.get("format") or 1), str(data.get("path") or ""), str(data.get(FAMILY) or ""),
                int(data.get(FAMILY_FORMAT_KEY) or 0))
    except (OSError, ValueError, EOFError) as exc:
        raise TrackMapError(f"The track map '{name}' could not be read ({because(exc)}). Add the PDF again.")
    except (KeyError, TypeError, AttributeError, IndexError) as exc:
        from rstools.errorlog import note_once
        note_once(f"Reading the kept track map '{name}'", exc)    # (the detail for the error log, not the message)
        raise TrackMapError(f"The track map '{name}' is damaged. Add the PDF again.")
    with _LOAD_LOCK:
        _LOADED[path] = (stamp, pages, info)
        _LOADED.move_to_end(path)
        while len(_LOADED) > KEEP_LOADED:
            _LOADED.popitem(last=False)
    _write_info(path, info)
    return pages, info


def _gap_to(p: Point, pts: Sequence[Point]) -> float:
    return min((_seg_gap(p, a, b) for a, b in zip(pts, pts[1:])), default=math.inf)


BOX_TAIL = 12.0                         # a red box drawn on past its corner within this square is still a box


def _red_box(t: Track) -> Optional[Track]:
    """A red platform box drawn as 'points' (the Sussex and Kent books): a shape that closes on its first point
    (Horsham), maybe drawn on a little past it (Epsom: an arrowhead after it, within BOX_TAIL), more than 3 pt across
    both ways. The box (the tail left off) as a platform; None for anything else."""
    if t.kind != "points" or len(t.pts) < 4 or min(_bounds(t.pts)) <= 3:
        return None
    k = next((k for k in range(3, len(t.pts)) if math.dist(t.pts[k], t.pts[0]) < 1.0), None)
    if k is None or max(_bounds(t.pts[k:])) > BOX_TAIL or min(_bounds(t.pts[:k + 1])) <= 3:
        return None
    return Track("platform", t.pts[:k + 1])


def tidy_tracks(tracks: List[Track], join: float = 4.0) -> List[Track]:
    """The page's tracks without what only looks like track: symbols smaller than a track (signal heads drawn as
    circles), 'crossovers' joining no line (mileage posts, arrows) and short or upright loose lines touching nothing
    at either end (the stems of RRV and access arrows)."""
    sized = [t for t in tracks if t.kind == "platform" or max(_bounds(t.pts)) >= MIN_TRACK]
    sized = [_red_box(t) or t for t in sized]       # a red platform box (Horsham; Epsom's with a tail after it)
    sized = [t for t in sized if t.kind != "platform" or (
        max(_bounds(t.pts)) >= 25                                       # not a sign ('A', no entry)
        and not (len(t.pts) == 2 and abs(t.pts[0][0] - t.pts[1][0]) < 1.5))]    # nor a panel's boundary line
    lines = [t for t in sized if t.kind in ("running", "siding", "points")]
    boxes = {id(t): (min(q[0] for q in t.pts) - join, min(q[1] for q in t.pts) - join,
                     max(q[0] for q in t.pts) + join, max(q[1] for q in t.pts) + join) for t in lines}

    def joined(p: Point, me: Track, kinds: Tuple[str, ...]) -> bool:
        for o in lines:
            if o is me or o.kind not in kinds:
                continue
            x0, y0, x1, y1 = boxes[id(o)]
            if x0 <= p[0] <= x1 and y0 <= p[1] <= y1 and _gap_to(p, o.pts) <= join:
                return True
        return False
    out = []
    for t in sized:
        if t.kind == "points":
            if not (joined(t.pts[0], t, ("running", "siding")) or joined(t.pts[-1], t, ("running", "siding"))):
                continue                                # a crossover joins the lines it crosses between
        elif t.kind in ("running", "siding") and (t.length < 60 or (
                len(t.pts) == 2 and abs(t.pts[0][0] - t.pts[1][0]) < 1.5 and t.length < 200)):
            if not (joined(t.pts[0], t, ("running", "siding", "points"))
                    or joined(t.pts[-1], t, ("running", "siding", "points"))):
                continue
        out.append(t)
    return out


_TITLE = re.compile(r"[A-Za-z][A-Za-z ]*\s\d+[A-Za-z]?")


def page_title(labels: Sequence[Tuple[str, float]], source: str = "") -> str:
    """A page's title ('Sussex 25'): its largest 'Name N' label of 10 pt or more; else (LOW-145) a label of any size
    naming the book itself, the first word of its PDF's file name ('Wessex 73' in the Wessex book, whose titles are
    about 9 pt, the size of its place names: a size alone cannot tell them apart)."""
    ordered = sorted(labels, key=lambda lb: -lb[1])
    found = next((text for text, size in ordered if _TITLE.fullmatch(text) and size >= 10), "")
    words = re.findall(r"[A-Za-z]+", os.path.splitext(os.path.basename(source))[0])
    if found or not words or len(words[0]) < 3:
        return found
    own = re.compile(re.escape(words[0]) + r"\s+\d+[A-Za-z]?", re.I)
    return next((text for text, _size in ordered if own.fullmatch(text)), "")


_PANEL_NEXT = re.compile(r"^\s*(?:[\"'“”]\s*[A-Z]{1,4}\s*[\"'“”]|(?:panel|workstation|work\s*station)\b.*"
                         r"|ws\s*\d+|.*\bpanel\s*\d+"
                         r"|(?=.*[()]).*\b(?:depot|sidings?|yard|works|servicing|maintenance|t\s*&\s*r\s*s\s*m\s*d|emud?)\b.*)\s*$",
                         re.I)                    # (the last: 'Gillingham' over '(Carriage Servicing Depot)')


def panel_name(labels: Sequence[Label], lb: Label) -> bool:
    """A label naming a signalling panel or workstation, or a depot after its town: the line just under it is a
    quoted code ('"T"', '"CBK"'), 'Panel 6' / 'Workstation 2', or a depot in brackets ('(Carriage Servicing
    Depot)'); or the line just above it names a control centre ('TBROC' over 'SUTTON', Sussex 6)."""
    reach = 3 * max(lb.size, 4.0)
    return any(o is not lb and abs(o.x - lb.x) < 50 and (
        (0 < o.y - lb.y < reach and _PANEL_NEXT.match(o.text)) or
        (0 < lb.y - o.y < reach and _PANEL_ABOVE.match(o.text))) for o in labels)


_PANEL_ABOVE = re.compile(r"^\s*(?:t?b?roc|asc|iecc|scc)\s*$", re.I)      # a control centre, over its workstation


def page_from_dict(p: dict) -> MapPage:
    return MapPage(int(p["index"]), float(p["width"]), float(p["height"]), str(p.get("title", "")),
                   tidy_tracks([Track(str(t["kind"]), [(float(x), float(y)) for x, y in t["pts"]], bool(t.get(DASHED)))
                                for t in p.get("tracks", [])]),
                   [Label(str(lb["text"]), float(lb["x"]), float(lb["y"]), float(lb.get("size", 0)))
                    for lb in p.get("labels", [])],
                   {str(k): (float(v[0]), float(v[1])) for k, v in (p.get("codes") or {}).items()})


_SPELL = ((" g c ", " garden city "), (" peterboro ", " peterborough "), (" rd ", " road "), (" jn ", " junction "))


def norm_place(name: str) -> str:
    """A place name as maps write it: no '(C)' / '(E)' part, brackets and apostrophes dropped ('Kensington (Olympia)'
    -> 'kensington olympia', "Shepherd's Bush" -> 'shepherds bush'), 'St.' as 'St', '&' as 'and'."""
    text = re.sub(r"\(\s*[A-Za-z]{1,2}\s*\)", " ", name or "")          # '(C)', '(E)': a part of a station
    text = re.sub(r"[()]", " ", text).replace("'", "").replace("’", "")
    text = text.replace("&", " and ").replace(".", " ")
    text = " " + " ".join(text.split()).casefold() + " "
    for short, full in _SPELL:
        text = text.replace(short, full)
    return text.strip()


# what a siding, depot or yard's name adds to the place it is at ('Selhurst T&R.S.M.D', 'Bognor Sidings',
# 'Letchworth C.S.D'): the place is found on a map by what is left. Each word can be matched one way only (a word
# with a digit splits at its first digit; 'emud' only through 'e\s*m\s*u\s*d'), so a long run of words that ends
# in something else fails at once instead of trying every way (CodeQL py/redos)
STABLING_TAIL = re.compile(r"(?:\s+(?:t\s*and\s*r\s*s\s*m\s*d|t\s*r\s*s\s*m\s*d|tmd|e\s*m\s*u\s*d|"
                            r"depot|traincare|"
                            r"c\s*s\s*d|c\s*h\s*s|c\s*s|carriage\s+sidings?|sidings?|sdgs?|yard|turnback|reception|"
                            r"run\s+round|a/d\s+line|shed|[^\W\d]*\d\w*))+$")
_GENERIC = {"bridge", "road", "street", "junction", "park", "central", "station"}


_INITIALS = re.compile(r"\b(?:[A-Za-z]\.)+[A-Za-z]\b\.?")    # 'R.S.M.D', 'C.S.' (each letter, a dot)


PART_GAP = 12.0                     # a stroked line's parts this near each other are one line drawn in dashes


def _parts(pts: List[Point], starts: Sequence[int]) -> List[List[Point]]:
    """A stroked line's parts (sub-paths), each its own line where it starts more than PART_GAP from where the last
    one ended: the PDF moves the pen between them, so nothing is drawn across (EM page 13's Up and Down Slow, one
    path). Nearer, they are one line drawn in dashes (the Wessex book's sidings)."""
    out: List[List[Point]] = []
    for s, e in zip(starts, list(starts[1:]) + [len(pts)]):
        part = pts[s:e]
        if not part:
            continue
        if out and math.dist(out[-1][-1], part[0]) <= PART_GAP:
            out[-1] = out[-1] + (part[1:] if out[-1][-1] == part[0] else part)
        else:
            out.append(part)
    return out


def place_variants(name: str, at: bool = True) -> List[str]:
    """The ways a map may name a place: 'London Victoria (C)' -> 'london victoria', 'victoria'; a depot or siding
    by the place it is at as well ('Selhurst T&R.S.M.D' -> 'selhurst'), unless `at` is False (its own names only)."""
    base = norm_place(name)
    out = [base]
    initials = norm_place(_INITIALS.sub(lambda m: m.group(0).replace(".", ""), name or ""))
    if initials != base:                                    # 'Selhurst T&R.S.M.D' as Sussex 7 writes it, 'T&RSMD'
        out.append(initials)
    if re.search(r"\(\s*c\s*\)", name or "", re.I):       # 'London Bridge (C)': the Central side, 'LONDON BRIDGE
        out[:0] = [base + " ctl", base + " central"]         # CTL' on the map (named first: preferred)
    bare = norm_place(re.sub(r"\([^)]*\)", " ", name or ""))      # 'Sutton (Surrey)' is also 'Sutton'
    if bare and bare != base:
        out.append(bare)
    if base.startswith("london ") and base[len("london "):] not in _GENERIC:
        out.append(base[len("london "):])
    for tail in (" station", " low level", " high level"):
        if base.endswith(tail):
            out.append(base[:-len(tail)])
    short = STABLING_TAIL.sub("", base).strip(" -") if at else ""
    if short and short != base and short not in _GENERIC:
        out.append(short)
    return [v for v in dict.fromkeys(out) if v]


def name_codes(place: str) -> List[str]:
    """The codes a strip-diagram book may give a place instead of its TIPLOC: its name in capitals without spaces
    ('Old Street' -> 'OLDSTREET')."""
    return [re.sub(r"[^A-Z0-9]", "", v.upper()) for v in place_variants(place)]


def page_rank(p: MapPage, place: str, tiplocs: Sequence[str] = ()) -> int:
    """How surely a page shows a place: 0 its heading or its TIPLOC code, 1 a label naming it, 2 a label containing
    its name, 9 not at all (or an index or key page, with no drawing)."""
    if len(p.tracks) < 4:
        return 9
    variants = place_variants(place)
    if any(t in p.codes for t in list(tiplocs) + name_codes(place)):
        return 0
    if any(norm_place(h) == v or norm_place(h).startswith(v + " ") for h in p.headings for v in variants):
        return 0
    if any(t in variants and not panel for t, panel in zip(p.texts, p.panels)):
        return 1
    blob = p.blob
    return 2 if any(" " + " ".join(re.split(r"[^a-z0-9]+", v)) + " " in blob for v in variants) else 9



# --------------------------------------------------------------------------- the text worth showing on the map
_JUNK = re.compile(
    r"@|https?:|www\.|\bext\s*:|\bint\s*:|\b0\d{3,4}\s?\d{3}\s?\d{3,4}\b|\.co\.uk|\bphone\b|\btel\b|"
    r"\bcontact\b|\bemail\b|\bpage\b|\bsee\s+\d|\bgo to\b|pts\b|\byards\b|\btunnel\b|\bviaduct\b|\bcrossing\b|"
    r"\bwhite light\b|^sub$|\bponderosa\b|\bbridge\s+\d|\bpedestrian\b|\bgrid ref|\bwarning\b|\bclearance\b|"
    r"\bfootbridge\b|\bfb\b|\briver\b|\bdanger\b|\btrack circuits?\b|\bchange of\b|\belr\b|\b[A-Z]{2,4}\d\s*[-:]\s*\d|"
    r"\bcdr\b|\bcdr-|^[AB]\d{2,4}\b|\bV\d+\.\d+\s*:|\bLC\b|\blevel crossing\b|\bculvert\b|\bunderpass\b|\baccess\b|"
    r"\bdate\b|\bedition|\bupdated\b|\bproduced\b|\bversion\b|\bform\b|\bnote:|\bdrawing\b|\bpost code\b|"
    r"\b\d+\s*m\b\s*\.?\s*\d+\s*(?:c|ch|y)\b|\d+m\.?\d+(?:ch|c|y)\b|\bchainage\b|\bmileages?\b|\byds\b|"
    r"\b\d+(?:\.\d+)?ch\b|\bpoints?\b|\bpts\b|\btcods\b|\bsignal(?:s|ler|ling)?\b|\brelay\b|\bhut\b|\broom\b|"
    r"\bsub-?station\b|\belectrified\b|\bnon[- ]elec|\baxle\b|\btripwire\b|\blobby\b|\brrv\b|\blor\s*:|\belr\s*:|"
    r"\blimit of\b|\bpanel\b|\bvehicle access\b|\bcontrolled\b|\bprocess applies\b|\bauto(?:matic)?\b|"
    r"\binternal\b|\bofficial\b|\bcopyright\b|\bproperty of\b|\bnetwork rail\b|\bsb\b|\broc\b|\basc\b|"
    r"\bdiagram\b|\bpermission\b|\buncontrolled\b|\bfeedback\b|\bstructure\b|\bbridge no\b|\bisolation\b|"
    r"\boverhead\b|\bole\b|\bneutral section\b|\bconductor rail\b|\bgap\b|\btrap\b|\bcatch\b|\bderailer\b|"
    r"\bwhere fitted\b|\.\s?\.\s?\.|\btbroc\b|\bx?td\b|^[A-Z][a-z]+ [ivx]+$|\bunder\s+\w+\s+control\b|"
    r"^\W*to\W*$|^\W*from\W*$", re.I)
_CODE = re.compile(r"^[*#]?[A-Z]{0,4}\s?\d{1,5}[A-Za-z]{0,3}(?:\s*[&/,]\s*[A-Z]{0,4}\d{1,5}[A-Za-z]{0,3})*\W*$|"
                   r"^[A-Z]{2}\d{3}[A-Z]?$|^[A-Z]{1,3}$|^[\d\s.,:;()+-]+$|^\d{5}\s*:")


_TAIL = re.compile(r"\s*\b\d+\s*(?:yds|yards|y)\b\.?|\s*\b\d+\s*m\s*\.?\s*\d+\s*(?:ch|c)\b\.?", re.I)


def map_text(text: str) -> str:
    """A label as shown: without the yardages and mileages written after a road's name ('NO. 2 Shed Road (12 CARS)
    385yds' -> 'NO. 2 Shed Road (12 CARS)')."""
    return " ".join(_TAIL.sub("", text or "").split())


def useful_label(text: str, title: str = "") -> bool:
    """Whether a label helps planning (a station, platform, siding, depot or line name) rather than being signal
    numbers, mileages, page references, phone numbers, notes and the publisher's own text."""
    t = map_text(text)
    if not t or t == title:
        return False
    if re.match(r"^(?:p|plat|platform)\.?\s*\d{1,2}[a-z]?$", t, re.I):
        return True                                 # a platform
    if len(t) > 36 or _CODE.match(t) or _JUNK.search(t):
        return False
    if re.fullmatch(r"[A-Za-z][A-Za-z ]*\s\d+[A-Za-z]?", t) and t.split()[0].istitle() and len(t.split()) == 2 \
            and t.split()[1].isdecimal():
        return False                                # another page's title ('Sussex 18')
    letters = re.findall(r"[A-Za-z]{3,}", t)
    if not letters:
        return False
    if t.lstrip("( ")[:1].islower() or re.match(r"^\(\s*\d+\s*\)", t):
        return False                                # the middle of a note broken over lines; '( 1) TBH'
    return True


_CIRCUIT = re.compile(r"^(?!(?:DOWN|SLOW|FAST|LOOP|MAIN|ROAD|SPUR|DOCK|NECK|SHED|GATE|EAST|WEST|LANE|HOVE|KENT|DEAL|"
                      r"MOOR|PARK|HILL|FORD|ELEC|STAR|CCTV)\b)[A-Z]{4}(?:\s+[A-Z]\s*Line)?$")


def shown_names(page: MapPage) -> List[Label]:
    """The page's labels worth showing (useful_label), without a name written three or more times over the page (a
    signalling panel's area - 'Three Bridges "T" Panel 6' - not a place on it) nor a page's many track circuit
    names."""
    keep = [lb for lb in page.labels if useful_label(lb.text, page.title)]
    circuits = [lb for lb in keep if _CIRCUIT.match(map_text(lb.text)) and lb.size < 6]
    if len(circuits) >= 10:                          # track circuit names ('AAAB', 'ABWR'), not places
        keep = [lb for lb in keep if lb not in circuits]
    seen = Counter(map_text(lb.text).casefold() for lb in keep)
    return [lb for lb in keep if seen[map_text(lb.text).casefold()] < 3
            or re.match(r"(?i)^(?:p|plat|platform)\.?\s*\d", lb.text)]



LEGIBLE_PX = 5.0                     # a page's name smaller than this on screen, as zoomed, is left out ...
NAME_ALWAYS = 7.0                    # ... but names this large on the page (stations, headings) never are


WRITTEN_OVER = 0.5                  # a name lying this much (of the smaller) over a larger one kept is left out
_ALWAYS_WRITTEN = re.compile(r"(?i)^\s*(?:up|down|dn)(?![a-z])|^\s*(?:p|plat|platform)\.?\s*\d")   # (lines', plats')


def apart(names: Sequence[Tuple[Tuple[float, float], str, float]]) -> List[Tuple[Tuple[float, float], str, float]]:
    """The names to write (centre, text, size in points), leaving out one whose box lies mostly over a larger one's
    (or an earlier one's of its size) - the book writing two names over each other ('DOWN CARRIAGE SIDINGS' over
    'UP CARRIAGE SIDING' at Victoria) - in their order. A line's or platform's name is always written."""
    def box(n):
        (x, y), text, size = n
        h = max(size, 1.0)
        w = max(0.55 * h * len(text), h)
        return x - w / 2, y - h / 2, x + w / 2, y + h / 2
    kept: List[Tuple[float, float, float, float]] = []
    keep = set()
    for i in sorted(range(len(names)), key=lambda i: -names[i][2]):
        b = box(names[i])
        area = (b[2] - b[0]) * (b[3] - b[1])
        over = False
        for k in ([] if _ALWAYS_WRITTEN.match(names[i][1]) else kept):
            w = min(b[2], k[2]) - max(b[0], k[0])
            h = min(b[3], k[3]) - max(b[1], k[1])
            if w > 0 and h > 0 and w * h > WRITTEN_OVER * min(area, (k[2] - k[0]) * (k[3] - k[1])):
                over = True
                break
        if not over:
            kept.append(b)
            keep.add(i)
    return [n for i, n in enumerate(names) if i in keep]


def legible(size: float, scale: float) -> bool:
    """Whether a name `size` points tall on the page is worth writing at `scale` screen pixels to a page point: the
    window writes small text no smaller than it can be read, so zoomed well out the platforms', lines' and notes'
    names would run into each other; the large names stay."""
    return size <= 0 or size >= NAME_ALWAYS or size * scale * 1.1 >= LEGIBLE_PX

_ON_TRACK = re.compile(r"\bpts\b|\bpoints?\b|\bsignals?\b|\btrap\b|\bcatch\b|\bderailer\b|\blevel crossing\b|"
                       r"\bLC\b|\bstop board\b|\blimit of\b|\btrack circuits?\b|\bbuffer", re.I)
_NEVER = re.compile(r"@|https?:|www\.|\.co\.uk|\bext\s*:|\bint\s*:|\b0\d{3,4}\s?\d{3}\s?\d{3,4}\b|\bphone\b|\btel\b|"
                    r"\bcontact\b|\bemail\b|\bpage\b|\bsee\s+\d|\bgo to\b|\bcopyright\b|\bproperty of\b|"
                    r"\bnetwork rail\b|\bdate\b|\bedition|\bupdated\b|\bproduced\b|\bversion\b|\bdrawing\b|"
                    r"\bgrid ref|\bpost code\b|\bpermission\b|\buncontrolled\b|\bfeedback\b|\binternal\b|\bofficial\b|"
                    r"\bmileages?\b|\bchainage\b|\belr\b|\d+\s*m\s*\.?\s*\d+\s*(?:c|ch)\b|\d\.\d", re.I)
_SIGNAL_ID = re.compile(r"^[*#]?[A-Z]{0,4}\s?\d{1,5}[A-Z]{0,2}(?:(?:\s*[&/,]\s*|\s+)[A-Z]{0,4}\d{1,5}[A-Z]{0,2})*$")
_MILEAGE_PART = re.compile(r"^\d+\s*(?:m|ch|c|y|yds|mls?)$|\bcdr\b|\bxtd\b|\brrv\b|\baccess\b", re.I)


def track_label(text: str, title: str = "") -> bool:
    """Whether a label is a signal or points number, a trap point, buffer stop, level crossing or the like: worth
    showing only beside a platform or road a train stands on (never a page reference, phone number or mileage)."""
    t = map_text(text).strip(" .;:")
    if not t or t == title or len(t) > 36 or useful_label(text, title) or _NEVER.search(t) or \
            _MILEAGE_PART.search(t):
        return False
    return bool(_ON_TRACK.search(t) or _SIGNAL_ID.match(t))

