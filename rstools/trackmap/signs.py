"""The signals, points and level crossings a track diagram page names: each read from the page's own words (a signal's
number, 'TVS1069'; a set of points', '6044' or '364A'; 'Ashurst LC'), placed on the track it is written beside. The
track map shows them when zoomed in, and a train describer's berth (named after its signal) can be found by them."""
from __future__ import annotations

import math
import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

Point = Tuple[float, float]
REACH = 18.0                        # page points: a number further than this from any track names nothing on it
POINTS_REACH = 12.0                 # ... a points number is written this near its crossover's stroke

_SIGNAL = re.compile(r"^([A-Z]{1,4})\s?(\d{2,5})([A-Z]{0,2})$")
_POINTS = re.compile(r"^(\d{2,4})([A-Z]?)$")
_ROUTE_CODE = re.compile(r"^(SO|SW|EA|LN|NW|NE|MD|KS|WX|AR|SE)\d{3,4}[A-Z]?$")   # a line of route, not a signal
_CROSSING = re.compile(r"\b(LC|AHBC|ABCL|AOCL|MCB|MCG|CCTV|UWC|FPS?)\b|level crossing", re.I)
_NOT_SIGNAL = {"P", "PL", "PLAT", "RD", "RA", "ELR", "TP", "TPS", "SB", "PSB", "DC", "AC"}   # (platforms, roads...)


@dataclass(frozen=True)
class Sign:
    kind: str                       # 'signal', 'points' or 'crossing'
    text: str                       # as the page writes it
    at: Point                       # where it is written
    on: Point                       # the point of the track it is beside


def kind_of(text: str) -> Optional[str]:
    """What a word on a page names: 'signal' (letters then two or more figures, not a line of route's code: TVS1069,
    VS283, TL2537BR), 'points' (two to four figures, a letter after: 6044, 364A), 'crossing', or None."""
    t = " ".join(text.split()).strip(" .;:")
    if not t or len(t) > 40:
        return None
    m = _SIGNAL.match(t)
    if m and not _ROUTE_CODE.match(t) and m.group(1) not in _NOT_SIGNAL and m.group(3) in ("", "BR", "R", "A", "B"):
        return "signal"
    if _POINTS.match(t):
        return "points"
    if _CROSSING.search(t) and len(t) <= 36:
        return "crossing"
    return None


_CACHE: Dict[int, Tuple[object, List[Sign]]] = {}


def signs_of(page, graph=None) -> List[Sign]:
    """The page's signals, points and crossings (kept per page while it is unchanged). `graph`: its
    running.TrackGraph, the shared one (running.graph_of) when not given. A points number counts only beside a
    crossover's stroke, a signal's or a crossing's beside any track."""
    got = _CACHE.get(id(page))
    if got is not None and got[0] is page:
        return got[1]
    if graph is None:
        from .running import graph_of
        graph = graph_of(page)
    points = [t.pts for t in page.tracks if t.kind == "points"]
    out: List[Sign] = []
    for lb in page.labels:
        kind = kind_of(lb.text)
        if kind is None:
            continue
        here = (lb.x, lb.y)
        if kind == "points" and not any(_near(here, pts) <= POINTS_REACH for pts in points):
            continue
        hit = graph.snap(here, reach=REACH)
        if hit is None:
            continue
        out.append(Sign(kind, " ".join(lb.text.split()), here, hit[2]))
    if len(_CACHE) > 64:
        _CACHE.clear()
    _CACHE[id(page)] = (page, out)
    return out


WORDS = {"signal": "Signal", "points": "Points", "crossing": "Level crossing"}


def card(sign: Sign, line: Tuple[str, str] = ("", "")) -> List[Tuple[str, str]]:
    """The hover card of a sign (panel.card's (text, kind) rows): what it is and its number, and the line it is on
    where the page names it ('Up Fast')."""
    head = f"{WORDS[sign.kind]} {sign.text}" if sign.kind != "crossing" else sign.text
    rows: List[Tuple[str, str]] = [(head, "title")]
    if any(line):
        rows.append((f"On the {' '.join(x for x in line if x)}", ""))
    return rows


def sign_near(signs: List[Sign], at: Point, reach: float) -> Optional[Sign]:
    """The sign whose mark (on its track) is nearest `at`, within `reach` page points."""
    best = min(signs, key=lambda s: math.dist(s.on, at), default=None)
    return best if best is not None and math.dist(best.on, at) <= reach else None


def find_signal(page, number: str, graph=None) -> Optional[Sign]:
    """The signal a page writes as `number` (a train describer's berth: '1069' finds 'TVS1069'), or None."""
    want = number.strip().upper()
    if not want:
        return None
    for s in signs_of(page, graph):
        if s.kind == "signal":
            m = _SIGNAL.match(s.text.replace(" ", ""))
            if m and (s.text.replace(" ", "").upper() == want or m.group(2) + m.group(3) == want):
                return s
    return None


def signal_index(page, graph=None) -> Dict[str, Sign]:
    """The page's signals by what a train describer's berth may call them: as written ('TVS1069') and by number
    ('1069'); the first of each kept. Made once for a page, for finding many berths quickly."""
    out: Dict[str, Sign] = {}
    for s in signs_of(page, graph):
        if s.kind == "signal":
            text = s.text.replace(" ", "").upper()
            m = _SIGNAL.match(text)
            if m:
                out.setdefault(text, s)
                out.setdefault(m.group(2) + m.group(3), s)
    return out


def _near(p: Point, pts) -> float:
    best = math.inf
    for a, b in zip(pts, pts[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = dx * dx + dy * dy
        u = 0.0 if n == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n))
        best = min(best, math.dist(p, (a[0] + u * dx, a[1] + u * dy)))
    return best
