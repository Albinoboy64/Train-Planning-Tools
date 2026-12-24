"""Line speeds and gradients on the network view, from Network Rail's TPS model (rstools.network.tps, rebuilt from
the TPS extract): each stretch of track drawn along its points placed on the map, on its own track across the
railway, coloured by its line speed for the kind of train chosen (or its gradient), and the words for a hover card.

TPS gives each edge a permissible speed for every train and, where they differ, differential speeds for kinds of
train (its velocity profiles): EMU, DMU, HST, the two tilting (EPS) classes, Sprinters and so on."""
from __future__ import annotations

import math
from array import array
from typing import Dict, List, NamedTuple, Optional, Sequence, Set, Tuple, Union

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
# The colours run from red to blue through grey, with no green: neighbours stay apart for someone who confuses red
# with green (5.0.35), and a line is wider the faster it is (the second cue). On the dark map, lighter ones.
SPEED_COLOURS = ("#8E1B1B", "#D95F2B", "#F0B24A", "#8C96A8", "#66B2E8", "#2E6FC4", "#23307F")
SPEED_DARK = ("#BF3A3A", "#EC7F45", "#F7CB6B", "#929CAE", "#86CDF7", "#4B90EA", "#7A5FD6")
GRADE_STEPS = (25, 50, 100, 143)                 # tenths of a per mille: 1 in 400, 1 in 200, 1 in 100, 1 in 70
GRADE_COLOURS = ("#A9B8C6", "#5C9BD5", "#E8A33A", "#C44A2B", "#5E1224")
GRADE_DARK = ("#77838F", "#6FB0E8", "#F7CB6B", "#EC7F45", "#C23B3B")
TRACK_GAP = 0.045                                # network units (4.5 m) between tracks across a railway
UNIT = 100.0                                     # metres in a network unit (rstools.network.model.UNIT)
CELL = 10.0                                      # network units (1 km) a square of the lookup grid
LONGER, SLACK = 1.3, 0.3                         # a piece longer than its run along the rails by this is left out
LONGEST = 15.0                                   # ... or longer than this (1.5 km: its points between not placed)
COARSE = 15.0                                    # network units (1.5 km): the longest stroke zoomed out
REACH = 0.25                                     # network units (25 m): a point this near a stretch is on it
SETTLE_ROUNDS = 200                              # most rounds the points between short stretches are settled in
STILL = 0.001                                    # network units (10 cm): ... stopping once none moves further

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


def key(choice: str) -> List[str]:
    """What each of an overlay's colours means, in their order (a CHOICES key, or 'gradients')."""
    if choice == "gradients":
        return ["Level, to 1 in 400", "To 1 in 200", "To 1 in 100", "To 1 in 70", "Steeper"]
    return [f"Up to {SPEED_STEPS[0]} mph"] + [f"To {s} mph" for s in SPEED_STEPS[1:]] + ["Faster"]


def legend(choice: str) -> str:
    """The status line's words for an overlay (a CHOICES key, or 'gradients'); its colours are in the map's key."""
    if choice == "gradients":
        return "Lines coloured by gradient, wider where steeper (Network Rail's TPS model)."
    words = CHOICES.get(choice, ("", "most trains"))[1]
    return f"Lines coloured by line speed for {words}, wider where faster (Network Rail's TPS model)."


def pieces(model, north: float) -> List[Piece]:
    """Every stretch of track in the TPS model as pieces between its points placed on the map, each moved across
    the railway to its own track (by how far across TPS has it), reaching out to its ends. A stretch with fewer
    than two points placed (junction throats, short stretches through stations) is drawn from the ends its
    neighbours reach out to (_place_points)."""
    out: List[Piece] = []
    ends: Dict[int, List[Tuple[float, float]]] = {}     # a point between stretches -> where its stretches reach it
    short: List = []
    for c in model.chains:
        marks = c.marks
        if not c.sets:
            continue
        if len(marks) < 2:
            short.append(c)
            continue
        pts = [_on_map(m, north) for m in marks]
        moved = [_across(m, p, pts[max(i - 1, 0)], pts[min(i + 1, len(pts) - 1)])
                 for i, (m, p) in enumerate(zip(marks, pts))]
        ats = [m.at for m in marks]
        run = c.run
        (ax, ay), (bx, by) = moved[0], moved[1]
        d = math.hypot(bx - ax, by - ay)
        if d:                                          # (out to its first point, the way it was going)
            k = ats[0] / UNIT / d
            moved.insert(0, (ax - (bx - ax) * k, ay - (by - ay) * k))
            ats.insert(0, 0.0)
            if _fits(moved[0], moved[1], 0.0, ats[1]):
                ends.setdefault(c.nodes[0], []).append(moved[0])
        (ax, ay), (bx, by) = moved[-2], moved[-1]
        d = math.hypot(bx - ax, by - ay)
        if d:                                          # (... and on to its last)
            k = (run[-1] - ats[-1]) / UNIT / d
            moved.append((bx + (bx - ax) * k, by + (by - ay) * k))
            ats.append(run[-1])
            if _fits(moved[-2], moved[-1], ats[-2], run[-1]):
                ends.setdefault(c.nodes[-1], []).append(moved[-1])
        _add(out, c, moved, ats)
    place = _place_points({n: _mean(got) for n, got in ends.items()}, short, north)
    for c in short:
        moved, ats = _short(c, place, north)
        if moved:
            _add(out, c, moved, ats, short=True)
    return out


CANDIDATES = 4                                   # places on the tracks kept for each point between stretches


def fitted(model, north: float, rail) -> List[Piece]:
    """pieces(), laid on the shipped tracks (rail: a paths.Railway made for `north`; rstools.network.fit): each
    point of a stretch put on its own track, the stretch drawn along that track from point to point and on to its
    ends, and the short stretches between (junctions, stations) along the tracks joining their ends. A stretch whose
    points cannot be joined along the tracks in about its own length is left out there, not drawn across."""
    from rstools.network import fit
    tracks = fit.Tracks(rail)
    out: List[Piece] = []
    spots: Dict[int, List[Tuple[float, float]]] = {}    # a point between stretches -> where it is on the tracks
    at_node: Dict[int, List[Tuple[int, float]]] = {}
    reach: Dict[int, List[Tuple[float, float]]] = {}    # ... and where its stretches' points, roughly, reach it
    short: List = []

    def keep(node: int, spot: Tuple[int, float]) -> None:
        p = tracks.point(spot)
        got = spots.setdefault(node, [])
        if all(math.dist(p, q) > fit.SAME for q in got):
            got.append(p)
            at_node.setdefault(node, []).append(spot)

    for c in model.chains:
        if not c.sets:
            continue
        if len(c.marks) < 2:
            short.append(c)
            continue
        pts = [_on_map(m, north) for m in c.marks]
        put: List[Tuple[float, Tuple[int, float]]] = []
        for i, m in enumerate(c.marks):
            a, b = pts[max(i - 1, 0)], pts[min(i + 1, len(pts) - 1)]
            options = tracks.put(pts[i], (b[0] - a[0], b[1] - a[1]), m.frac, m.of)
            if not options:
                continue
            chosen = options[0]
            if put:                                   # (on from the last along its track, if one of these is)
                was, last_spot = put[-1]
                for spot in options:
                    joined = tracks.run(last_spot, spot, (m.at - was) / UNIT * fit.LONGER + fit.SLACK)
                    if joined is not None and fit.fits(fit.length(joined), m.at - was, UNIT):
                        _laid(out, c, joined, was, m.at)
                        chosen = spot
                        break
            put.append((m.at, chosen))
        first, last = _reached(pts, [m.at for m in c.marks], c.run[-1])
        reach.setdefault(c.nodes[0], []).append(first)
        reach.setdefault(c.nodes[-1], []).append(last)
        if not put:
            continue
        for (at, spot), (other, _o), far, aim, node, outward in (
                (put[0], put[min(1, len(put) - 1)], put[0][0], first, c.nodes[0], False),
                (put[-1], put[max(len(put) - 2, 0)], c.run[-1] - put[-1][0], last, c.nodes[-1], True)):
            here = tracks.point(spot)
            away = (aim[0] - here[0], aim[1] - here[1]) if other == at else \
                (here[0] - tracks.point(_o)[0], here[1] - tracks.point(_o)[1])
            if far <= 0:
                keep(node, spot)
                continue
            walked = tracks.walk(spot, away, far / UNIT, aim)
            if walked is None:
                continue
            end, along = walked
            if outward:
                _laid(out, c, along, at, c.run[-1])
            else:
                _laid(out, c, along[::-1], 0.0, at)
            keep(node, end)
    rough = _place_points({n: _mean(seen) for n, seen in reach.items()}, short, north)
    todo = short
    for _round in range(6):                             # (a stretch placed gives the next its end)
        later = []
        for c in todo:
            a, b, run = c.nodes[0], c.nodes[-1], c.run[-1]
            if a == b or run <= 0:
                continue
            ca, cb = _nearest(at_node.get(a, []), tracks, rough.get(a)), _nearest(at_node.get(b, []), tracks,
                                                                                    rough.get(b))
            if c.marks and _round == 0 and _through(out, c, tracks, ca, cb, rough, north, keep):
                continue
            if ca and cb:
                best: Optional[Tuple[float, List[Tuple[float, float]]]] = None
                for sa in ca:
                    for sb in cb:
                        joined = tracks.run(sa, sb, run / UNIT * fit.LONGER + fit.JOIN_SLACK)
                        if joined is None:
                            continue
                        miss = abs(fit.length(joined) - run / UNIT)
                        if best is None or miss < best[0]:
                            best = (miss, joined)
                if best is None:                       # (a crossover: the shipped tracks leave them out)
                    pair = fit.crossover(tracks, ca, cb, run / UNIT)
                    if pair is not None:
                        best = (0.0, list(pair))
                if best is not None:
                    _laid(out, c, best[1], 0.0, run)
                continue
            known, other, flip = (ca, b, False) if ca else (cb, a, True)
            target = rough.get(other)
            if not known or target is None:
                later.append(c)
                continue
            start = known[0]
            here = tracks.point(start)
            walked = tracks.walk(start, (target[0] - here[0], target[1] - here[1]), run / UNIT, target)
            if walked is None or math.dist(tracks.point(walked[0]), target) > run / UNIT + fit.REACH:
                continue
            end, along = walked
            _laid(out, c, along[::-1] if flip else along, 0.0, run)
            keep(other, end)
        if len(later) == len(todo):
            break
        todo = later
    _BOUNDS.clear()
    return out


def _through(out: List[Piece], c, tracks, ca, cb, rough, north: float, keep) -> bool:
    """A short stretch with one point placed, drawn through it: from the place of its first end on the tracks (or,
    not known yet, back along the track from the point) to the point, and on to its last end the same way. False
    when the point is not by a track."""
    from rstools.network import fit
    a, b, run = c.nodes[0], c.nodes[-1], c.run[-1]
    m = c.marks[0]
    p = _on_map(m, north)
    ra, rb = rough.get(a), rough.get(b)
    if ra is None and rb is None:
        return False
    if ra is None or rb is None:                       # (a dead end: on past the point as far as the stretch goes)
        known = rb if ra is None else ra
        d = math.dist(known, p)
        if not d:
            return False
        k = (m.at if ra is None else run - m.at) / UNIT / d
        far = (p[0] + (p[0] - known[0]) * k, p[1] + (p[1] - known[1]) * k)
        ra, rb = (far, rb) if ra is None else (ra, far)
    assert ra is not None and rb is not None
    go = (rb[0] - ra[0], rb[1] - ra[1])
    options = tracks.put(p, go, m.frac, m.of)
    if not options:
        return False
    spot, first = options[0], None
    for sa in ca:
        for o in options:
            way = tracks.run(sa, o, m.at / UNIT * fit.LONGER + fit.SLACK)
            if way is not None and fit.fits(fit.length(way), m.at, UNIT):
                spot, first = o, way
                break
        if first is not None:
            break
    here = tracks.point(spot)
    if first is not None:
        _laid(out, c, first, 0.0, m.at)
    else:
        got = tracks.walk(spot, (ra[0] - here[0], ra[1] - here[1]), m.at / UNIT, ra)
        if got is not None:
            _laid(out, c, got[1][::-1], 0.0, m.at)
            keep(a, got[0])
    for sb in cb:
        way = tracks.run(spot, sb, (run - m.at) / UNIT * fit.LONGER + fit.SLACK)
        if way is not None and fit.fits(fit.length(way), run - m.at, UNIT):
            _laid(out, c, way, m.at, run)
            return True
    got = tracks.walk(spot, (rb[0] - here[0], rb[1] - here[1]), (run - m.at) / UNIT, rb)
    if got is not None:
        _laid(out, c, got[1], m.at, run)
        keep(b, got[0])
    return True


def _reached(pts: List[Tuple[float, float]], ats: List[float], run: float
             ) -> Tuple[Tuple[float, float], Tuple[float, float]]:
    """Roughly where a stretch's ends are on the map: on from its first and last points placed, the way it runs."""
    (ax, ay), (bx, by) = pts[0], pts[1]
    d = (ats[1] - ats[0]) or 1.0
    first = (ax - (bx - ax) * ats[0] / d, ay - (by - ay) * ats[0] / d)
    (ax, ay), (bx, by) = pts[-2], pts[-1]
    d = (ats[-1] - ats[-2]) or 1.0
    last = (bx + (bx - ax) * (run - ats[-1]) / d, by + (by - ay) * (run - ats[-1]) / d)
    return first, last


def _nearest(found: List[Tuple[int, float]], tracks, rough: Optional[Tuple[float, float]]
             ) -> List[Tuple[int, float]]:
    """The CANDIDATES places of a point on the tracks nearest where it roughly is."""
    if rough is None or len(found) <= CANDIDATES:
        return found[:CANDIDATES]
    return sorted(found, key=lambda s: math.dist(tracks.point(s), rough))[:CANDIDATES]


_BOUNDS: Dict[int, Tuple[object, List[float]]] = {}   # (while pieces are laid) a stretch -> where its figures change


def _laid(out: List[Piece], c, way: List[Tuple[float, float]], s: float, t: float) -> None:
    """A stretch's run along the tracks (s to t metres along it) as pieces, each with its own edge's figures."""
    from rstools.network import fit
    bounds = _BOUNDS.get(id(c))
    if bounds is None or bounds[0] is not c:           # (cut only where its figures change)
        sets, grades = c.sets, c.grades
        bounds = _BOUNDS[id(c)] = (c, [c.run[i + 1] for i in range(len(sets) - 1)
                                       if sets[i] != sets[i + 1] or grades[i] != grades[i + 1]])
    from rstools.network.tracks import _simplify
    for p, q, mid in fit.cut(_simplify(way, fit.KEEP_WITHIN) if len(way) > 2 else way, s, t, bounds[1]):
        i = _edge_at(c.run, mid)
        out.append(Piece(p[0], p[1], q[0], q[1], c.sets[i] if i < len(c.sets) else -1,
                         c.grades[i] if i < len(c.grades) else 0, c.signalled))


def _place_points(place: Dict[int, Tuple[float, float]], short: Sequence, north: float
                  ) -> Dict[int, Tuple[float, float]]:
    """`place` (where the points between long stretches are on the map) with the points between short stretches
    added: each where its neighbours pull it, nearer the nearer (along the rails), its neighbours being the points
    at the stretches' other ends and a short stretch's one point placed on the map. A point with fewer than two
    neighbours (a dead end, or a stub of them) is left out: nothing holds it."""
    near: Dict[int, List[Tuple[Union[int, Tuple[float, float]], float]]] = {}   # point -> (neighbour: a point
    #                                                                               or a place, weight)
    for c in short:
        a, b, run = c.nodes[0], c.nodes[-1], c.run[-1]
        if a == b or run <= 0:
            continue
        if c.marks:
            m = c.marks[0]
            spot = _on_map(m, north)
            if 0 < m.at < run:
                near.setdefault(a, []).append((spot, 1.0 / m.at))
                near.setdefault(b, []).append((spot, 1.0 / (run - m.at)))
        else:
            near.setdefault(a, []).append((b, 1.0 / run))
            near.setdefault(b, []).append((a, 1.0 / run))
    free = {n for n in near if n not in place}
    while True:                                         # (stubs off: a point with fewer than two neighbours)
        gone = {n for n in free if sum(1 for o, _w in near[n] if not isinstance(o, int) or o in place
                                       or o in free) < 2}
        if not gone:
            break
        free -= gone
    got = dict(place)
    order = sorted(free)
    todo = list(order)
    while todo:                                         # (a first place: the mean of its placed neighbours)
        later = []
        for n in todo:
            spots = [o if not isinstance(o, int) else got[o] for o, _w in near[n]
                     if not isinstance(o, int) or o in got]
            if spots:
                got[n] = _mean(spots)
            else:
                later.append(n)
        if len(later) == len(todo):
            for n in later:
                free.discard(n)
            break
        todo = later
    order = [n for n in order if n in free]
    for _ in range(SETTLE_ROUNDS):                      # (then each pulled by all its neighbours, till still)
        stirred: Set[int] = set()
        for n in order:
            sx = sy = sw = 0.0
            for o, w in near[n]:
                if isinstance(o, int):
                    if o not in got:
                        continue
                    q = got[o]
                else:
                    q = o
                sx += q[0] * w
                sy += q[1] * w
                sw += w
            new = (sx / sw, sy / sw)
            if abs(new[0] - got[n][0]) + abs(new[1] - got[n][1]) >= STILL:
                stirred.update(o for o, _w in near[n] if isinstance(o, int) and o in free)
            got[n] = new
        order = sorted(stirred)                         # (next round, only the points next to one that moved)
        if not order:
            break
    return got


def _on_map(m, north: float) -> Tuple[float, float]:
    return m.east / UNIT, (north - m.north) / UNIT


def _across(m, p: Tuple[float, float], a: Tuple[float, float], b: Tuple[float, float]) -> Tuple[float, float]:
    """Point p (of mark m) moved across the railway to its own track, the railway running from a to b."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = math.hypot(dx, dy)
    off = (m.frac - 0.5) * (m.of - 1) * TRACK_GAP if m.of > 1 else 0.0
    return (p[0] - dy / d * off, p[1] + dx / d * off) if d else p


def _fits(p: Tuple[float, float], q: Tuple[float, float], s: float, t: float) -> bool:
    """Whether a piece from p to q is no longer than its run along the rails (s to t, metres) allows."""
    return math.dist(p, q) <= min((t - s) / UNIT * LONGER + SLACK, LONGEST)


def _mean(got: List[Tuple[float, float]]) -> Tuple[float, float]:
    return sum(p[0] for p in got) / len(got), sum(p[1] for p in got) / len(got)


def _short(c, place: Dict[int, Tuple[float, float]], north: float
           ) -> Tuple[List[Tuple[float, float]], List[float]]:
    """A stretch with fewer than two points placed, as points and how far along it each is: from its two ends where
    both are placed (through its one point, if it has one), or from one end through its one point to its other
    end; ([], []) when it cannot be placed yet."""
    first, last = place.get(c.nodes[0]), place.get(c.nodes[-1])
    run = c.run[-1]
    if first is not None and last is not None:
        if not c.marks:
            return [first, last], [0.0, run]
        m = c.marks[0]
        return [first, _across(m, _on_map(m, north), first, last), last], [0.0, m.at, run]
    if not c.marks or (first is None and last is None):
        return [], []
    m = c.marks[0]
    known, at = (first, m.at) if first is not None else (last, run - m.at)
    assert known is not None
    p = _on_map(m, north)
    p = _across(m, p, known, p) if first is not None else _across(m, p, p, known)
    d = math.dist(known, p)
    if not d or not 0 < at < run:
        return [], []
    k = (run - at) / UNIT / d                   # (on through its point as far again as the rest of its run)
    far = (p[0] + (p[0] - known[0]) * k, p[1] + (p[1] - known[1]) * k)
    return ([known, p, far], [0.0, m.at, run]) if first is not None else ([far, p, known], [0.0, m.at, run])


def _add(out: List[Piece], c, moved: List[Tuple[float, float]], ats: List[float], short: bool = False) -> None:
    """A stretch's pieces between its points `moved` (each `ats` metres along it), leaving out any much longer than
    its run along the rails (or, placed from its neighbours, much shorter)."""
    run = c.run
    for (p, q), (s, t) in zip(zip(moved, moved[1:]), zip(ats, ats[1:])):
        if not _fits(p, q, s, t) or (short and math.dist(p, q) < (t - s) / UNIT / LONGER - SLACK):
            continue                                   # (a point placed off its line: its mileage is out)
        i = _edge_at(run, (s + t) / 2)
        out.append(Piece(p[0], p[1], q[0], q[1], c.sets[i] if i < len(c.sets) else -1,
                         c.grades[i] if i < len(c.grades) else 0, c.signalled))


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


def lookup(north: float, apart: bool = False) -> Optional[Lookup]:
    """The shipped TPS model's pieces of track for a network whose grid starts at `north` (made once; None when
    the model has no line speeds). apart: fitted in a helper process (rstools.isolate), as a window asks: the fit is
    about 7 s of Python, which in a helper thread would take turns with the window and slow the map for as long;
    only its result, as plain arrays of numbers, comes back here."""
    if north not in _LOOKUP:
        from rstools.network import fitted
        ready = fitted.shipped("tps", north)                # (worked out in advance: rstools.network.fitted)
        if ready is not None:
            if not ready:
                return None
            from rstools.network import tps
            tps.load_model()                                # (the model's speed sets, for the cards)
            _LOOKUP[north] = Lookup(ready)
            return _LOOKUP[north]
        packed = None
        if apart:
            from rstools import isolate
            try:
                packed = isolate.run(fitted_packed, north, name="the line speeds")
            except Exception:                           # (no helper process: fitted here instead)
                packed = None
        if packed is None:
            packed = fitted_packed(north)
        from rstools import quietgc
        with quietgc.held():                            # (no collection over its many pieces: rstools.quietgc)
            found = unpack(packed)
            if not found:
                return None
            from rstools.network import tps
            tps.load_model()                            # (the model's speed sets, for the cards: read here too)
            _LOOKUP[north] = Lookup(found)
    return _LOOKUP[north]


def fitted_packed(north: float) -> Tuple[array, array, List[str]]:
    """lookup()'s pieces packed (pack()), as a helper process gives them back (none when the model has no line
    speeds)."""
    from rstools.network import tps
    model = tps.load_model()
    if not model.speed_sets:
        return pack([])
    from rstools.network import model as network, tracks
    graph = tracks.load()
    rail = network._railway(graph, north) if graph.get("edges") else None
    return pack(fitted(model, north, rail) if rail else pieces(model, north))


def pack(found: Sequence[Piece]) -> Tuple[array, array, List[str]]:
    """Pieces as two arrays of numbers (each piece's ends; its four figures) and its names: read back from a
    helper process in a moment, where a list of tuples takes most of a second, all of it holding the window."""
    ends, figures = array("d"), array("q")
    for p in found:
        ends.extend((p.x0, p.y0, p.x1, p.y1))
        figures.extend((p.speeds, p.grade, p.value, p.more))
    return ends, figures, [p.name for p in found] if any(p.name for p in found) else []


def unpack(packed: Tuple[array, array, List[str]]) -> List[Piece]:
    ends, figures, names = packed
    return [Piece(ends[4 * i], ends[4 * i + 1], ends[4 * i + 2], ends[4 * i + 3], figures[4 * i],
                  figures[4 * i + 1], figures[4 * i + 2], figures[4 * i + 3], names[i] if names else "")
            for i in range(len(figures) // 4)]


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
    if piece is None:                       # (before the model is asked for: reading it takes most of a second)
        return 0
    sets = speed_sets()
    if not 0 <= piece.speeds < len(sets):
        return 0
    return mph(speed_for(sets[piece.speeds], profile))
