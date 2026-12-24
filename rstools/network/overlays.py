"""The network view's overlays (Show > Network): line speeds and gradients (rstools.network.linespeed), how each
line is electrified (OpenStreetMap, rstools.network.osm), which way lines are signalled and how far apart their
signals are (Network Rail's TPS model, rstools.network.tps), and tight curves (worked out from the shape of the
shipped tracks, rstools.network.tracks). Each is a set of pieces (linespeed.Piece) found by linespeed.Lookup,
with its colour, hover card and words for the status line made here, so the window only draws them."""
from __future__ import annotations

import bisect
import math
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from rstools.network import linespeed
from rstools.network.linespeed import Lookup, Piece

UNIT = linespeed.UNIT
SPEEDS = tuple(linespeed.CHOICES)                # line speeds for most trains, EMUs, tilting trains
KINDS = SPEEDS + ("gradients", "electric", "signalling", "spacing", "curves")
SOURCE = {**{k: "tps" for k in SPEEDS}, "gradients": "tps", "signalling": "tps", "electric": "electric",
          "spacing": "signals", "curves": "curves"}  # the pieces each overlay draws

SYSTEMS = ("o", "r", "4", "?")                   # OpenStreetMap's ways of electrifying (osm.ELECTRIC), by index
SYSTEM_WORDS = {"o": "overhead line", "r": "third rail", "4": "fourth rail", "?": "electrified (how not given)"}
ELECTRIC_COLOURS = ("#2F7FC1", "#E07B39", "#7A1F4B", "#9AA5B8")
ELECTRIC_DARK = ("#4C9BE0", "#EE8045", "#C24B86", "#929CAE")
SIGNALLED_COLOURS = ("#9AA5B8", "#3F7CB8", "#3F7CB8", "#E0902F")   # none, one way (either), both ways
SPACING_STEPS = (600, 1000, 1600, 2500)          # metres to the next signal: a band is up to its step
SPACING_COLOURS = ("#8E1B1B", "#D95F2B", "#F0B24A", "#66B2E8", "#2E6FC4")
SPACING_DARK = ("#C23B34", "#EE8045", "#F7CB6B", "#7CC7F5", "#4C8DE6")
CURVE_STEPS = (300, 600, 1000, 1600)             # metres of radius: a band is up to its step (the last: gentler)
CURVE_COLOURS = linespeed.GRADE_COLOURS[::-1]    # (as the gradients': the tightest as the steepest)
CURVE_DARK = linespeed.GRADE_DARK[::-1]
CURVE_REACH = 150.0                              # metres back and ahead a bend is measured over
CURVE_LEAST = 100.0                              # metres: nearer a track's end than this a bend is not measured
CURVE_GENTLEST = 5000.0                          # metres: a gentler curve counts as straight
SIGNAL_DOT = 5.0                                 # pixels: a signal's square on the spacing overlay


# ------------------------------------------------------------------------------------------- the pieces
def electric_pieces(data: dict, north: float) -> List[Piece]:
    """OpenStreetMap's electrified lines (osm.load()['electric']: [[e, n, ...], system, volts]) as pieces: value
    the system's index in SYSTEMS, more its voltage (0 not given)."""
    out: List[Piece] = []
    for row in data.get("electric") or []:
        try:
            flat, system, volts = row
            pts = [(flat[i] / UNIT, (north - flat[i + 1]) / UNIT) for i in range(0, len(flat) - 1, 2)]
        except (TypeError, ValueError, IndexError):
            continue
        k = SYSTEMS.index(system) if system in SYSTEMS else len(SYSTEMS) - 1
        out += [Piece(p[0], p[1], q[0], q[1], -1, 0, k, int(volts) if isinstance(volts, int) else 0)
                for p, q in zip(pts, pts[1:])]
    return out


ALONGSIDE = 0.12                                 # network units (12 m): an electrified line this near a track is its
STEP = 1.0                                       # network units (100 m): a track is looked at every this far at most
NEAR_CELL = 0.25                                 # network units (25 m): the squares the lines are filed in
SQUARE = 0.8                                     # a line crossing a track at more than about 35 degrees is not its


def on_tracks(found: Sequence[Piece], rail) -> List[Piece]:
    """Pieces of another map's lines (OpenStreetMap's electrified lines, a few metres off Network Rail's tracks and
    sometimes across them) laid on the shipped tracks (`rail`, a paths.Railway): each track, looked at every STEP or
    less, with the figures of the line running alongside it within ALONGSIDE, so the overlay follows the tracks
    drawn. A track with no line alongside is left out."""
    grid: Dict[Tuple[int, int], List[Piece]] = {}
    for p in found:                                   # (filed in each square it passes through)
        n = max(1, math.ceil(math.hypot(p.x1 - p.x0, p.y1 - p.y0) / NEAR_CELL))
        cells = {(int((p.x0 + (p.x1 - p.x0) * i / n) // NEAR_CELL), int((p.y0 + (p.y1 - p.y0) * i / n) // NEAR_CELL))
                 for i in range(n + 1)}
        for cell in cells:
            grid.setdefault(cell, []).append(p)
    out: List[Piece] = []
    for pts in rail.edges:
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            d = math.hypot(bx - ax, by - ay)
            if d <= 0:
                continue
            ux, uy = (bx - ax) / d, (by - ay) / d
            n = max(1, math.ceil(d / STEP))
            run: Optional[List] = None                 # (pieces alike one after another: one piece)
            for i in range(n):
                f0, f1 = i / n, (i + 1) / n
                got = _alongside(grid, ax + (bx - ax) * (f0 + f1) / 2, ay + (by - ay) * (f0 + f1) / 2, ux, uy)
                key = None if got is None else (got.value, got.more)
                if run is not None and run[1] == key:
                    run[3] = f1
                    continue
                if run is not None and run[1] is not None:
                    out.append(_part(ax, ay, bx, by, run))
                run = [got, key, f0, f1]
            if run is not None and run[1] is not None:
                out.append(_part(ax, ay, bx, by, run))
    return out


def _part(ax: float, ay: float, bx: float, by: float, run: List) -> Piece:
    got, _key, f0, f1 = run
    return Piece(ax + (bx - ax) * f0, ay + (by - ay) * f0, ax + (bx - ax) * f1, ay + (by - ay) * f1, -1, 0,
                 got.value, got.more, got.name)


def _alongside(grid: Dict[Tuple[int, int], List[Piece]], x: float, y: float, ux: float, uy: float
               ) -> Optional[Piece]:
    """The nearest piece within ALONGSIDE of (x, y) running the way (ux, uy) (either way along it)."""
    best, got = ALONGSIDE, None
    cx, cy = int(x // NEAR_CELL), int(y // NEAR_CELL)
    for gx in (cx - 1, cx, cx + 1):
        for gy in (cy - 1, cy, cy + 1):
            for p in grid.get((gx, gy), ()):
                dx, dy = p.x1 - p.x0, p.y1 - p.y0
                d = math.hypot(dx, dy)
                if d == 0 or abs(dx * ux + dy * uy) < SQUARE * d:
                    continue
                t = max(0.0, min(1.0, ((x - p.x0) * dx + (y - p.y0) * dy) / (d * d)))
                far = math.hypot(x - (p.x0 + dx * t), y - (p.y0 + dy * t))
                if far < best:
                    best, got = far, p
    return got


def radius_at(p: Tuple[float, float], a: Tuple[float, float], b: Tuple[float, float]) -> int:
    """The radius of the circle through three points of a track (metres, all in metres), rounded to 50 m; 0 when
    they are in a line or the curve is gentler than CURVE_GENTLEST."""
    ab, bc, ac = math.dist(p, a), math.dist(a, b), math.dist(p, b)
    area = abs((a[0] - p[0]) * (b[1] - p[1]) - (b[0] - p[0]) * (a[1] - p[1])) / 2
    if area <= 1e-6:
        return 0
    r = ab * bc * ac / (4 * area)
    return int(50 * round(r / 50)) if r <= CURVE_GENTLEST else 0


def _along(pts: Sequence[Tuple[float, float]], cum: Sequence[float], s: float) -> Tuple[float, float]:
    i = max(1, min(bisect.bisect_left(cum, s), len(pts) - 1))
    t = (s - cum[i - 1]) / ((cum[i] - cum[i - 1]) or 1.0)
    return (pts[i - 1][0] + t * (pts[i][0] - pts[i - 1][0]), pts[i - 1][1] + t * (pts[i][1] - pts[i - 1][1]))


def bends(pts: Sequence[Tuple[float, float]]) -> List[int]:
    """Each point's radius along a track (metres; 0 at the ends, where straight or gentle, and where the track
    does not reach CURVE_LEAST either side). Measured through the points CURVE_REACH back and ahead, since the
    shipped tracks are kept only to within about 8 m: over a shorter reach that alone would look like a bend."""
    cum = [0.0]
    for p, q in zip(pts, pts[1:]):
        cum.append(cum[-1] + math.dist(p, q))
    out = [0] * len(pts)
    for i in range(1, len(pts) - 1):
        reach = min(CURVE_REACH, cum[i], cum[-1] - cum[i])
        if reach >= CURVE_LEAST:
            out[i] = radius_at(_along(pts, cum, cum[i] - reach), pts[i], _along(pts, cum, cum[i] + reach))
    return out


def curve_pieces(graph: dict, north: float) -> List[Piece]:
    """The shipped tracks (tracks.load(): BNG metres) as pieces, value each piece's radius (the sharper of the
    bends at its ends, metres; 0 straight or gentle). Worked out from the tracks' shape, so a radius is a fair
    guide, not a survey."""
    nodes = graph.get("nodes") or []
    out: List[Piece] = []
    for edge in graph.get("edges") or []:
        try:
            a, b, mid = edge
            pts = ([(float(nodes[a][0]), float(nodes[a][1]))]
                   + [(float(mid[i]), float(mid[i + 1])) for i in range(0, len(mid) - 1, 2)]
                   + [(float(nodes[b][0]), float(nodes[b][1]))])
        except (TypeError, ValueError, IndexError):
            continue
        radii = bends(pts)
        for i in range(len(pts) - 1):
            r = min((x for x in (radii[i], radii[i + 1]) if x), default=0)
            (e1, n1), (e2, n2) = pts[i], pts[i + 1]
            out.append(Piece(e1 / UNIT, (north - n1) / UNIT, e2 / UNIT, (north - n2) / UNIT, -1, 0, r))
    return out


def signal_pieces(model, north: float) -> List[Piece]:
    """TPS's numbered signals as dots (pieces of no length): value the metres to the next signal facing the same
    way (0 none found), name the signal's plate."""
    return [Piece(sg.east / UNIT, (north - sg.north) / UNIT, sg.east / UNIT, (north - sg.north) / UNIT, -1, 0,
                  sg.ahead, 0, sg.name) for sg in model.signals]


_LAYERS: Dict[Tuple[str, float], Optional[Lookup]] = {}


def layer(source: str, north: float, apart: bool = False) -> Optional[Lookup]:
    """The pieces of one of SOURCE's sources for a network whose grid starts at `north` (made once; None when its
    data is not shipped; apart: TPS's line speeds fitted in a helper process, linespeed.lookup)."""
    key = (source, north)
    if key not in _LAYERS:
        if source == "tps":
            _LAYERS[key] = linespeed.lookup(north, apart)
            return _LAYERS[key]
        from rstools.network import fitted
        found = fitted.shipped(source, north) if source in fitted.SOURCES else None   # (worked out in advance)
        if found is None:
            found = made(source, north)
        _LAYERS[key] = Lookup(found) if found else None
    return _LAYERS[key]


def made(source: str, north: float) -> List[Piece]:
    """The pieces of one of SOURCE's sources other than TPS's line speeds, worked out now (rstools.network.fitted
    ships electric's and curves')."""
    found: List[Piece] = []
    if source == "electric":
        from rstools.network import osm
        found = electric_pieces(osm.load(), north)
        from rstools.network import model as network, tracks
        graph = tracks.load()
        if found and graph.get("edges"):            # (on the tracks drawn, not beside them)
            found = on_tracks(found, network._railway(graph, north))
    elif source == "curves":
        from rstools.network import review, tracks
        found = curve_pieces(review.shown(tracks.load()), north)
    elif source == "signals":
        from rstools.network import tps
        found = signal_pieces(tps.load_model(), north)
    return found


def ready(source: str, north: float) -> Optional[Lookup]:
    """A source's pieces if already made (never makes them: for a card on the window's thread)."""
    if source == "tps":
        return linespeed._LOOKUP.get(north)
    return _LAYERS.get((source, north))


# ------------------------------------------------------------------------------------------- colours and words
def _band(value: float, steps: Sequence[float]) -> int:
    return sum(1 for s in steps if value > s)


def colours(kind: str, dark: bool = False) -> Tuple[str, ...]:
    """An overlay's colours, in the order of its bands: on the dark map, lighter ones."""
    if kind in SPEEDS:
        return linespeed.SPEED_DARK if dark else linespeed.SPEED_COLOURS
    return {"gradients": (linespeed.GRADE_COLOURS, linespeed.GRADE_DARK), "electric": (ELECTRIC_COLOURS, ELECTRIC_DARK),
            "signalling": (SIGNALLED_COLOURS,) * 2, "spacing": (SPACING_COLOURS, SPACING_DARK),
            "curves": (CURVE_COLOURS, CURVE_DARK)}.get(kind, ((), ()))[dark]


def widths(kind: str) -> Dict[str, float]:
    """Each of an overlay's colours -> how much wider than the narrowest its lines are drawn: the second cue beside
    the colour, widest where the figure matters most (fast, steep, tight). {}: all the same."""
    more = (tuple(i / (len(linespeed.SPEED_COLOURS) - 1) for i in range(len(linespeed.SPEED_COLOURS)))
            if kind in SPEEDS else {"gradients": (0.0, 0.25, 0.5, 0.75, 1.0), "curves": (1.0, 0.75, 0.5, 0.25, 0.0)
                                    }.get(kind, ()))
    return {c: 1.0 + m for dark in (False, True) for c, m in zip(colours(kind, dark), more)}


def key(kind: str, dark: bool = False) -> List[Tuple[str, str]]:
    """The map's key for an overlay: (colour, what it means) for each of its colours."""
    if kind == "electric":
        names = [SYSTEM_WORDS[s][:1].upper() + SYSTEM_WORDS[s][1:] for s in SYSTEMS]
    elif kind == "signalling":
        grey, one, _other, both = colours(kind, dark)
        return [(both, "Both ways"), (one, "One way"), (grey, "No numbered signals")]
    elif kind == "spacing":
        names = [f"Up to {SPACING_STEPS[0]:,} m"] + [f"To {s:,} m" for s in SPACING_STEPS[1:]] + ["Further"]
    elif kind == "curves":
        names = [f"Up to {CURVE_STEPS[0]:,} m"] + [f"To {s:,} m" for s in CURVE_STEPS[1:]] + ["Gentler or straight"]
    elif kind in SPEEDS or kind == "gradients":
        names = linespeed.key(kind)
    else:
        return []
    return list(zip(colours(kind, dark), names))


TITLES = {"speedps": "Line speed", "speedmu": "Line speed, EMUs", "speedeps": "Line speed, tilting trains (EPS)",
          "gradients": "Gradient", "electric": "Electrified lines", "signalling": "Signalled", "spacing":
          "Distance to the next signal", "curves": "Curve radius"}      # an overlay's heading in the map's key


def colour_of(kind: str, dark: bool = False) -> Callable[[Piece], Optional[str]]:
    """How an overlay colours a piece (a '#RRGGBB'; None: drawn in the map's own line colour)."""
    shades = colours(kind, dark)
    if kind in SPEEDS:
        profile = linespeed.CHOICES[kind][0]
        sets = linespeed.speed_sets()
        bands = [linespeed.speed_band(linespeed.speed_for(s, profile)) for s in sets]

        def speed(p: Piece) -> Optional[str]:
            band = bands[p.speeds] if 0 <= p.speeds < len(bands) else -1
            return shades[band] if band >= 0 else None
        return speed
    if kind == "gradients":
        return lambda p: shades[linespeed.grade_band(p.grade)]
    if kind == "electric":
        return lambda p: shades[min(p.value, len(shades) - 1)]
    if kind == "signalling":
        return lambda p: shades[p.value if 0 <= p.value < 4 else 0]
    if kind == "spacing":
        return lambda p: shades[_band(p.value, SPACING_STEPS)] if p.value else None
    if kind == "curves":
        return lambda p: shades[_band(p.value, CURVE_STEPS)] if p.value else shades[-1]
    return lambda p: None


def card(kind: str, piece: Piece) -> List[Tuple[str, str]]:
    """A hover card's rows (text, kind) for a piece of an overlay."""
    if kind in SPEEDS or kind == "gradients":
        return linespeed.card_rows(piece)
    if kind == "electric":
        system = SYSTEMS[piece.value] if 0 <= piece.value < len(SYSTEMS) else "?"
        words = SYSTEM_WORDS[system]
        if piece.more:
            current = "AC" if system == "o" and piece.more >= 6000 else "DC"
            words += f", {_volts(piece.more)} {current}"
        return [(words[:1].upper() + words[1:], "title"), ("From OpenStreetMap", "")]
    if kind == "signalling":
        said = {0: "No numbered signals on this stretch", 3: "Signalled both ways"}.get(piece.value,
                                                                                        "Signalled one way")
        return [(said, "title"), ("From Network Rail's TPS model", "")]
    if kind == "spacing":
        rows = [(f"Signal {piece.name}", "title")]
        rows.append((f"Next signal ahead: {piece.value:,} m" if piece.value else
                     "No next signal found within 8 km", ""))
        return rows + [("From Network Rail's TPS model", "")]
    if kind == "curves":
        said = f"Curve of about {piece.value:,} m radius" if piece.value else "Straight or a gentle curve"
        return [(said, "title"), ("Worked out from the track's shape: a guide, not a survey", "")]
    return []


def _volts(v: int) -> str:
    return f"{v / 1000:g} kV" if v >= 1000 and v % 100 == 0 else f"{v:,} V"


def legend(kind: str) -> str:
    """The status line's words for an overlay."""
    if kind in SPEEDS or kind == "gradients":
        return linespeed.legend(kind)
    return {"electric": "Electrified lines (OpenStreetMap). Lines not drawn are not electrified, or OpenStreetMap does "
                        "not say.",
            "signalling": "Lines by the way they are signalled (Network Rail's TPS model).",
            "spacing": "Signals by the distance to the next one ahead (Network Rail's TPS model). Zoom in to see each "
                       "signal.",
            "curves": "Curves by radius, wider where tighter (worked out from the track's shape: a guide, not a "
                      "survey)."}.get(kind, "")
