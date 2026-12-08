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
ELECTRIC_COLOURS = ("#2F7FC1", "#E07B39", "#8E5BC0", "#9AA5B8")
SIGNALLED_COLOURS = ("#9AA5B8", "#3F7CB8", "#3F7CB8", "#E0902F")   # none, one way (either), both ways
SPACING_STEPS = (600, 1000, 1600, 2500)          # metres to the next signal: a band is up to its step
SPACING_COLOURS = ("#B03A2E", "#E6B33C", "#8DBF4A", "#3FA27A", "#2F7FC1")
CURVE_STEPS = (300, 600, 1000, 1600)             # metres of radius: a band is up to its step (the last: gentler)
CURVE_COLOURS = ("#B03A2E", "#E07B39", "#E6B33C", "#8DBF4A", "#B9C4CF")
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


def layer(source: str, north: float) -> Optional[Lookup]:
    """The pieces of one of SOURCE's sources for a network whose grid starts at `north` (made once; None when its
    data is not shipped)."""
    key = (source, north)
    if key not in _LAYERS:
        found: List[Piece] = []
        if source == "tps":
            _LAYERS[key] = linespeed.lookup(north)
            return _LAYERS[key]
        if source == "electric":
            from rstools.network import osm
            found = electric_pieces(osm.load(), north)
        elif source == "curves":
            from rstools.network import tracks
            found = curve_pieces(tracks.load(), north)
        elif source == "signals":
            from rstools.network import tps
            found = signal_pieces(tps.load_model(), north)
        _LAYERS[key] = Lookup(found) if found else None
    return _LAYERS[key]


def ready(source: str, north: float) -> Optional[Lookup]:
    """A source's pieces if already made (never makes them: for a card on the window's thread)."""
    if source == "tps":
        return linespeed._LOOKUP.get(north)
    return _LAYERS.get((source, north))


# ------------------------------------------------------------------------------------------- colours and words
def _band(value: float, steps: Sequence[float]) -> int:
    return sum(1 for s in steps if value > s)


def colour_of(kind: str) -> Callable[[Piece], Optional[str]]:
    """How an overlay colours a piece (a '#RRGGBB'; None: drawn in the map's own line colour)."""
    if kind in SPEEDS:
        profile = linespeed.CHOICES[kind][0]
        sets = linespeed.speed_sets()
        bands = [linespeed.speed_band(linespeed.speed_for(s, profile)) for s in sets]

        def speed(p: Piece) -> Optional[str]:
            band = bands[p.speeds] if 0 <= p.speeds < len(bands) else -1
            return linespeed.SPEED_COLOURS[band] if band >= 0 else None
        return speed
    if kind == "gradients":
        return lambda p: linespeed.GRADE_COLOURS[linespeed.grade_band(p.grade)]
    if kind == "electric":
        return lambda p: ELECTRIC_COLOURS[min(p.value, len(ELECTRIC_COLOURS) - 1)]
    if kind == "signalling":
        return lambda p: SIGNALLED_COLOURS[p.value if 0 <= p.value < 4 else 0]
    if kind == "spacing":
        return lambda p: SPACING_COLOURS[_band(p.value, SPACING_STEPS)] if p.value else None
    if kind == "curves":
        return lambda p: CURVE_COLOURS[_band(p.value, CURVE_STEPS)] if p.value else CURVE_COLOURS[-1]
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
    if kind == "electric":
        return ("Electrified lines: blue overhead line, orange third rail, purple fourth rail, grey not said "
                "(OpenStreetMap). Lines not drawn are not electrified, or OpenStreetMap does not say.")
    if kind == "signalling":
        return ("Lines by their signals: orange signalled both ways, blue one way, grey no numbered signals "
                "(Network Rail's TPS model).")
    if kind == "spacing":
        return ("Signals by the distance to the next one ahead: red up to 600 m, yellow to 1,000 m, green to "
                "1,600 m, teal to 2,500 m, blue further (Network Rail's TPS model). Zoom in to see each signal.")
    if kind == "curves":
        return ("Curves by radius: red up to 300 m, orange to 600 m, yellow to 1,000 m, green to 1,600 m, grey "
                "gentler or straight (worked out from the track's shape: a guide, not a survey).")
    return ""
