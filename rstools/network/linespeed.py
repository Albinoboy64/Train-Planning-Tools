"""Line speeds and gradients on the network view, from Network Rail's TPS model (rstools.network.tps, rebuilt from
the TPS extract): each stretch of track drawn along its points placed on the map, on its own track across the
railway, coloured by its line speed for the kind of train chosen (or its gradient), and the words for a hover card.

TPS gives each edge a permissible speed for every train and, where they differ, differential speeds for kinds of
train (its velocity profiles): EMU, DMU, HST, the two tilting (EPS) classes, Sprinters and so on."""
from __future__ import annotations

import math
from typing import Dict, List, NamedTuple, Optional, Sequence, Tuple

MPH = 1.609344
PROFILES: Dict[str, str] = {"16": "EMU", "17": "DMU", "18": "HST", "19": "EPS (Class 221)",
                            "20": "EPS (Class 390)", "21": "Sprinter", "22": "Turbo", "23": "Metro",
                            "24": "London Underground", "25": "Steam", "26": "Freight", "27": "Passenger"}
PASSENGER = frozenset(PROFILES) - {"26"}
CHOICES: Dict[str, Tuple[str, str]] = {          # Show tick -> (TPS profile, '' the permissible speed; its words)
    "speedps": ("", "most trains"),
    "speedmu": ("16", "EMU"),
    "speedeps": ("20", "tilting trains (EPS)"),
}
SPEED_STEPS = (30, 50, 70, 90, 100, 110)          # mph: a band is up to its step (the last band beyond)
SPEED_COLOURS = ("#B03A2E", "#E07B39", "#E6B33C", "#8DBF4A", "#3FA27A", "#2F7FC1", "#6A4BB5")
GRADE_STEPS = (25, 50, 100, 143)                 # tenths of a per mille: 1 in 400, 1 in 200, 1 in 100, 1 in 70
GRADE_COLOURS = ("#B9C4CF", "#8DBF4A", "#E6B33C", "#E07B39", "#B03A2E")
TRACK_GAP = 0.045                                # network units (4.5 m) between tracks across a railway
UNIT = 100.0                                     # metres in a network unit (rstools.network.model.UNIT)
CELL = 10.0                                      # network units (1 km) a square of the lookup grid
LONGER, SLACK = 1.3, 0.3                         # a piece longer than its run along the rails by this is left out
LONGEST = 15.0                                   # ... or longer than this (1.5 km: its points between not placed)
COARSE = 15.0                                    # network units (1.5 km): the longest stroke zoomed out
REACH = 0.25                                     # network units (25 m): a point this near a stretch is on it

SpeedSet = Tuple[int, Tuple[Tuple[str, int], ...]]


class Piece(NamedTuple):
    """A short piece of one stretch of track as drawn: its ends (network units), its line speeds (an index into
    the model's speed_sets, -1 not known) and gradient (tenths of a per mille, along the piece)."""
    x0: float
    y0: float
    x1: float
    y1: float
    speeds: int
    grade: int
    value: int = 0                  # another overlay's figure (rstools.network.overlays: how it is signalled ...)
    more: int = 0                   # ... and a second (an electrified line's voltage)
    name: str = ""                  # ... and a name (a signal's plate)


def mph(kmh: float) -> int:
    """km/h as mph, to the nearest 5 (as line speeds are signed)."""
    return int(5 * round(kmh / MPH / 5)) if kmh > 0 else 0


def base_speed(sset: SpeedSet) -> int:
    """An edge's line speed (km/h) as a planner means it: where TPS gives speeds for most kinds of passenger train,
    the one most of them have (TPS's general figure is often lower, a default for trains with no profile); else its
    general figure."""
    general, other = sset
    counts: Dict[int, int] = {}
    for p, v in other:
        if p in PASSENGER and v > 0:
            counts[v] = counts.get(v, 0) + 1
    if sum(counts.values()) * 2 >= len(PASSENGER):    # (given for most kinds of passenger train)
        return max(counts, key=lambda v: (counts[v], -v))      # (of equals, the lower)
    return general


def speed_for(sset: SpeedSet, profile: str) -> int:
    """An edge's line speed (km/h) for a kind of train (TPS profile id; '' for its line speed), 0 unknown."""
    if profile:
        for p, v in sset[1]:
            if p == profile and v > 0:
                return v
    return base_speed(sset)


def speed_band(kmh: float) -> int:
    """Which of SPEED_COLOURS a line speed is drawn in (-1 when not known)."""
    if kmh <= 0:
        return -1
    v = mph(kmh)
    return sum(1 for s in SPEED_STEPS if v > s)


def grade_band(grade: int) -> int:
    """Which of GRADE_COLOURS a gradient is drawn in (0 level or nearly)."""
    return sum(1 for s in GRADE_STEPS if abs(grade) > s)


def grade_text(grade: int) -> str:
    """A gradient as railways write it: 'Level', '1 in 250'."""
    if abs(grade) < 1:
        return "Level"
    return f"1 in {round(10000 / abs(grade)):,}"


def describe(sset: SpeedSet) -> List[Tuple[str, str]]:
    """A hover card's rows for an edge's line speeds: its line speed (base_speed), then each differential speed with
    the kinds of train it is for (fastest first)."""
    base = mph(base_speed(sset))
    rows = [("Line speed", f"{base} mph" if base else "Not given by Network Rail")]
    by: Dict[int, List[str]] = {}
    for p, v in sset[1]:
        if p in PROFILES and v > 0 and mph(v) != base:
            by.setdefault(mph(v), []).append(p)
    for v in sorted(by, reverse=True):
        rows.append(("Differential speed", f"{v} mph: {_kinds(by[v])}"))
    return rows


def _kinds(ids: List[str]) -> str:
    """The kinds of train a differential speed is for, in words (every passenger train said as that)."""
    got = set(ids)
    if PASSENGER <= got:
        return "passenger trains" + (" and freight" if "26" in got else "")
    return ", ".join(PROFILES[p] for p in sorted(got, key=int))


def legend(choice: str) -> str:
    """The status line's words for an overlay (a CHOICES key, or 'gradients')."""
    if choice == "gradients":
        return ("Lines coloured by gradient: grey up to 1 in 400, green to 1 in 200, yellow to 1 in 100, "
                "orange to 1 in 70, red steeper (Network Rail's TPS model).")
    words = CHOICES.get(choice, ("", "most trains"))[1]
    steps = list(SPEED_STEPS)
    names = ("red", "orange", "yellow", "green", "teal", "blue", "purple")
    parts = [f"{names[0]} up to {steps[0]}"] + [f"{names[i]} to {steps[i]}" for i in range(1, len(steps))]
    return (f"Lines coloured by line speed for {words} (mph): " + ", ".join(parts)
            + f", {names[-1]} faster (Network Rail's TPS model).")


def pieces(model, north: float) -> List[Piece]:
    """Every stretch of track in the TPS model as pieces between its points placed on the map, each moved across
    the railway to its own track (by how far across TPS has it), reaching out to its ends."""
    out: List[Piece] = []
    for c in model.chains:
        marks = c.marks
        if len(marks) < 2 or not c.sets:
            continue
        pts: List[Tuple[float, float]] = []
        for m in marks:
            pts.append((m.east / UNIT, (north - m.north) / UNIT))
        moved: List[Tuple[float, float]] = []
        for i, (m, p) in enumerate(zip(marks, pts)):
            a, b = pts[max(i - 1, 0)], pts[min(i + 1, len(pts) - 1)]
            dx, dy = b[0] - a[0], b[1] - a[1]
            d = math.hypot(dx, dy)
            off = (m.frac - 0.5) * (m.of - 1) * TRACK_GAP if m.of > 1 else 0.0
            moved.append((p[0] - dy / d * off, p[1] + dx / d * off) if d else p)
        ats = [m.at for m in marks]
        run = c.run
        (ax, ay), (bx, by) = moved[0], moved[1]
        d = math.hypot(bx - ax, by - ay)
        if d:                                          # (out to its first point, the way it was going)
            k = ats[0] / UNIT / d
            moved.insert(0, (ax - (bx - ax) * k, ay - (by - ay) * k))
            ats.insert(0, 0.0)
        (ax, ay), (bx, by) = moved[-2], moved[-1]
        d = math.hypot(bx - ax, by - ay)
        if d:                                          # (... and on to its last)
            k = (run[-1] - ats[-1]) / UNIT / d
            moved.append((bx + (bx - ax) * k, by + (by - ay) * k))
            ats.append(run[-1])
        for (p, q), (s, t) in zip(zip(moved, moved[1:]), zip(ats, ats[1:])):
            if math.dist(p, q) > min((t - s) / UNIT * LONGER + SLACK, LONGEST):
                continue                               # (a point placed off its line: its mileage is out)
            mid = (s + t) / 2
            i = _edge_at(run, mid)
            out.append(Piece(p[0], p[1], q[0], q[1], c.sets[i] if i < len(c.sets) else -1,
                             c.grades[i] if i < len(c.grades) else 0, c.signalled))
    return out


def _edge_at(run: Sequence[float], where: float) -> int:
    lo, hi = 0, len(run) - 2
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if run[mid] <= where:
            lo = mid
        else:
            hi = mid - 1
    return max(lo, 0)


class Lookup:
    """The piece of track nearest a point on the network (for a hover card or a train's line speed)."""

    def __init__(self, found: Sequence[Piece]) -> None:
        self.pieces = list(found)
        self.grid: Dict[Tuple[int, int], List[int]] = {}
        for n, p in enumerate(self.pieces):
            for cx in range(int(min(p.x0, p.x1) // CELL), int(max(p.x0, p.x1) // CELL) + 1):
                for cy in range(int(min(p.y0, p.y1) // CELL), int(max(p.y0, p.y1) // CELL) + 1):
                    self.grid.setdefault((cx, cy), []).append(n)

    def nearest(self, x: float, y: float, reach: float = REACH) -> Optional[Piece]:
        best, got = reach, None
        for cx in range(int((x - reach) // CELL), int((x + reach) // CELL) + 1):
            for cy in range(int((y - reach) // CELL), int((y + reach) // CELL) + 1):
                for n in self.grid.get((cx, cy), ()):
                    p = self.pieces[n]
                    d = _to_segment(x, y, p)
                    if d < best:
                        best, got = d, p
        return got

    def in_box(self, box: Tuple[float, float, float, float]) -> List[Piece]:
        x0, y0, x1, y1 = box
        seen: set = set()
        out: List[Piece] = []
        for cx in range(int(x0 // CELL), int(x1 // CELL) + 1):
            for cy in range(int(y0 // CELL), int(y1 // CELL) + 1):
                for n in self.grid.get((cx, cy), ()):
                    if n not in seen:
                        seen.add(n)
                        out.append(self.pieces[n])
        return out


def coarse(found: Sequence[Piece], colour_of, longest: float = COARSE
           ) -> List[Tuple[float, float, float, float, object]]:
    """Pieces joined end to end where they meet and are drawn alike (colour_of(piece)), each stroke at most
    `longest` network units: for the map zoomed out, where pieces of 250 m are too small to see apart (a third as
    many strokes to draw)."""
    out: List[Tuple[float, float, float, float, object]] = []
    run: Optional[List] = None
    for p in found:
        colour = colour_of(p)
        if (run is not None and run[4] == colour and run[2] == p.x0 and run[3] == p.y0
                and math.hypot(p.x1 - run[0], p.y1 - run[1]) <= longest):
            run[2], run[3] = p.x1, p.y1
            continue
        if run is not None:
            out.append((run[0], run[1], run[2], run[3], run[4]))
        run = [p.x0, p.y0, p.x1, p.y1, colour]
    if run is not None:
        out.append((run[0], run[1], run[2], run[3], run[4]))
    return out


def _to_segment(x: float, y: float, p: Piece) -> float:
    dx, dy = p.x1 - p.x0, p.y1 - p.y0
    d2 = dx * dx + dy * dy
    t = 0.0 if d2 == 0 else max(0.0, min(1.0, ((x - p.x0) * dx + (y - p.y0) * dy) / d2))
    return math.hypot(x - (p.x0 + dx * t), y - (p.y0 + dy * t))


_LOOKUP: Dict[float, Lookup] = {}


def lookup(north: float) -> Optional[Lookup]:
    """The shipped TPS model's pieces of track for a network whose grid starts at `north` (made once; None when
    the model has no line speeds)."""
    if north not in _LOOKUP:
        from rstools.network import tps
        model = tps.load_model()
        if not model.speed_sets:
            return None
        _LOOKUP[north] = Lookup(pieces(model, north))
    return _LOOKUP[north]


def speed_sets() -> List[SpeedSet]:
    from rstools.network import tps
    return tps.load_model().speed_sets


def card_rows(piece: Piece, sets: Optional[List[SpeedSet]] = None) -> List[Tuple[str, str]]:
    """A hover card's rows (text, kind) for a piece of track: its line speeds and gradient (`sets`: the model's
    speed_sets, the shipped model's when None)."""
    sets = speed_sets() if sets is None else sets
    found = describe(sets[piece.speeds]) if 0 <= piece.speeds < len(sets) else [("Line speed", "Not known")]
    rows = [(f"{found[0][0]}: {found[0][1]}", "title")]
    rows += [(f"{label}: {value}", "") for label, value in found[1:]]
    rows.append((f"Gradient: {grade_text(piece.grade)}", ""))
    rows.append(("From Network Rail's TPS model", ""))
    return rows


def line_speed_at(x: float, y: float, north: float, profile: str = "", build: bool = True) -> int:
    """The line speed (mph) for a kind of train ('' its line speed) at a point of the network, 0 when not known
    there (or, with build False, when the pieces of track have not been read yet)."""
    look = lookup(north) if build else _LOOKUP.get(north)
    piece = look.nearest(x, y) if look is not None else None
    sets = speed_sets()
    if piece is None or not 0 <= piece.speeds < len(sets):
        return 0
    return mph(speed_for(sets[piece.speeds], profile))
