"""Putting the units on the track map: which drawn track each platform or road of the XML is (by its label: 'Plat 7',
'WALL SIDING'), which end of it is the stop end, and where each unit is drawn along it at a given time."""
from __future__ import annotations

import math
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Dict, List, Mapping, Optional, Sequence, Tuple

from rstools.clock import clock as plain_clock

from .occupancy import Stand, present
from .pdfmap import STABLING_TAIL, Label, MapPage, Point, Track, name_codes, norm_place, place_variants

CAR = 9.0                           # page points per car (the diagrams are not to scale: a 12-car platform ~110 pt)
CAR_M = 20.4                        # metres per car, when the fleet data has no unit length
NEAR = 30.0                         # a label names a track within this distance
FAN = 70.0                          # ... and a siding label the roads of its fan of sidings within this


@dataclass
class Road:
    """A platform or road of the XML ((location, platform) key) on the map."""
    key: Tuple[str, str]
    label: str                      # the map's label it was matched by
    pts: List[Point]                # the track, from its stop end
    guessed_end: bool = False       # the stop end could not be told from the drawing
    depot: bool = False             # a depot: only how many units are there is shown, at pts[0]
    extent: Tuple[float, float] = (0.0, 0.0)     # where trains stand along pts: the platform ((0, 0): all of it)
    platform: bool = False          # a platform (else a siding or road)
    metres: Optional[float] = None  # its usable length (TPR)
    cars: Optional[int] = None      # the cars it can berth (TPR)
    spares: List[List[Point]] = field(default_factory=list)  # the other roads of a siding named without its road
    buffers: Optional[bool] = None  # pts[0] is a buffer stop, trains standing against it (None: when terminal)
    drawn: bool = True              # its extent is the platform as drawn (else the stretch beside its label)
    label_at: float = 0.0           # where its label is along pts
    signal: bool = False            # a signal ('Horsham T1401'): units stand at it, drawn either side of its label
    track: Optional[Track] = field(default=None, repr=False, compare=False)    # the drawn track it is
    number: str = ""                # the road's number in its sidings ('CARRIAGE SIDINGS' road 3) ...
    counted: bool = False           # ... counted across the sidings, not read from a number on the map
    hand: bool = False              # its track was picked by hand on the map (rstools.trackmap.mapnames)
    length_from: str = ""           # where its length came from ('TPR', 'berthing chart', 'its name on the map')

    @property
    def name(self) -> str:
        """How the road is written: its label, with its number in the sidings ('CARRIAGE SIDINGS road 3')."""
        return self.label + (f" road {self.number}" if self.number else "")

    @property
    def capacity(self) -> Optional[float]:
        """Its usable length in metres (TPR: a platform's length, or a siding's cars), None when not known."""
        return self.metres or (self.cars * CAR_M if self.cars else None)

    @property
    def terminal(self) -> bool:
        return not self.guessed_end and not self.depot

    @property
    def at_buffers(self) -> bool:
        """Trains stand from pts[0], against the buffer stop, whatever their length."""
        return self.terminal if self.buffers is None else self.buffers and not self.depot


@dataclass
class UnitDraw:
    stand: Stand
    a: Point                        # from (the end nearer the stop end) ...
    b: Point                        # ... to
    beyond: bool = False            # past the end of the track as drawn (longer than the road on the map)
    path: List[Point] = field(default_factory=list)     # a to b along the track (round its curves)


@dataclass
class TrainDraw:
    """The units standing together on a road as one train (arrived together, or there from the start of the day
    and leaving together): one label for all of them."""
    key: Tuple[str, str]
    stands: List[Stand]
    a: Point                        # from its end nearer the stop end ...
    b: Point                        # ... to its other end
    metres: float                   # its length
    cars: int
    over: bool = False              # longer than the platform or siding (TPR), or than it is drawn
    path: List[Point] = field(default_factory=list)     # a to b along the track (round its curves)


@dataclass
class Scene:
    t: int
    units: List[UnitDraw] = field(default_factory=list)
    trains: List[TrainDraw] = field(default_factory=list)
    unplaced: Dict[Tuple[str, str], List[Stand]] = field(default_factory=dict)   # not on this page / not matched
    counts: List[Tuple[str, Point, int]] = field(default_factory=list)          # depots: (name, where, units)
    warnings: List[str] = field(default_factory=list)


# --------------------------------------------------------------------------- geometry
def _nearest(pts: Sequence[Point], p: Point) -> Tuple[float, Point]:
    best = (math.inf, pts[0])
    for a, b in zip(pts, pts[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = dx * dx + dy * dy
        u = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
        q = (a[0] + u * dx, a[1] + u * dy)
        d = math.dist(p, q)
        if d < best[0]:
            best = (d, q)
    return best


def _along(pts: Sequence[Point], dist: float) -> Point:
    """The point `dist` along the line from its first point (straight on past its end)."""
    left = dist
    for a, b in zip(pts, pts[1:]):
        seg = math.dist(a, b)
        if left <= seg and seg > 0:
            u = left / seg
            return (a[0] + u * (b[0] - a[0]), a[1] + u * (b[1] - a[1]))
        left -= seg
    a, b = pts[-2], pts[-1]
    seg = math.dist(a, b) or 1.0
    return (b[0] + left * (b[0] - a[0]) / seg, b[1] + left * (b[1] - a[1]) / seg)


def _project(pts: Sequence[Point], p: Point) -> Tuple[float, float]:
    """(distance from the line, distance along it from its first point) of the point nearest p."""
    best = (math.inf, 0.0)
    done = 0.0
    for a, b in zip(pts, pts[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = dx * dx + dy * dy
        u = 0.0 if L == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L))
        d = math.dist(p, (a[0] + u * dx, a[1] + u * dy))
        if d < best[0]:
            best = (d, done + u * math.sqrt(L))
        done += math.sqrt(L)
    return best


def platform_extent(pts: Sequence[Point], shapes: Sequence[Track], near: Point) -> Optional[Tuple[float, float]]:
    """Where along the track (from pts[0]) the platform beside it runs: the platform drawing nearest the label (its
    points within 18 pt of the track); None when the page draws no platform there."""
    def gap(sh: Track) -> float:
        xs, ys = [q[0] for q in sh.pts], [q[1] for q in sh.pts]
        dx = max(min(xs) - near[0], 0.0, near[0] - max(xs))
        dy = max(min(ys) - near[1], 0.0, near[1] - max(ys))
        return math.hypot(dx, dy)
    best: Optional[Tuple[float, float]] = None
    for sh in sorted((sh for sh in shapes if gap(sh) <= 40), key=gap):
        along = [a for d, a in (_project(pts, q) for q in sh.pts) if d <= 18]
        if len(along) >= 2 and max(along) - min(along) >= 15:
            best = (min(along), max(along))
            break
    return best


def _diagonal(t: Track) -> bool:
    """A track running across the others (a ladder or crossover between sidings), not along them."""
    dx, dy = abs(t.pts[-1][0] - t.pts[0][0]), abs(t.pts[-1][1] - t.pts[0][1])
    return dy > 0.35 * dx and dx > 0.35 * dy


def _orient(track: Track, lines: Sequence[Track], here: Point) -> Tuple[List[Point], bool]:
    """The track's points from its stop end (the end joining no other track), else from the end nearer `here`
    (True: guessed)."""
    end = _free_end(track, lines)
    guessed = end is None
    if end is None:
        end = 0 if math.dist(track.pts[0], here) <= math.dist(track.pts[-1], here) else -1
    return (list(track.pts) if end == 0 else list(reversed(track.pts))), guessed


def _between(pts: Sequence[Point], start: float, stop: float) -> List[Point]:
    """The line from `start` to `stop` along the track (from its first point), with its bends."""
    out = [_along(pts, start)]
    done = 0.0
    for a, b in zip(pts, pts[1:]):
        done += math.dist(a, b)
        if start < done < stop:
            out.append(b)
    out.append(_along(pts, stop))
    return out


def _length(pts: Sequence[Point]) -> float:
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def _free_end(track: Track, others: Sequence[Track]) -> Optional[int]:
    """0 or -1: the end of the track that joins no other track (a buffer stop), when exactly one does not."""
    free = []
    for i in (0, -1):
        p = track.pts[i]
        joined = any(o is not track and any(math.dist(p, q) < 2.5 for q in (o.pts[0], o.pts[-1])) or
                     (o is not track and _nearest(o.pts, p)[0] < 1.5) for o in others)
        if not joined:
            free.append(i)
    return free[0] if len(free) == 1 else None


# --------------------------------------------------------------------------- matching the XML's roads to the map
_PLAT = re.compile(r"^(?:p|plat|platform)\.?\s*(\d{1,2}|[a-z]\b)\s*([a-z]?)$", re.I)  # 'P1', 'Plat 7', 'Platform A'
AREA = 340.0                        # a station's platform labels are within this distance of its name


_ABBREV = {"sdg": "siding", "sdgs": "siding", "sidings": "siding", "dn": "down", "nth": "north", "sth": "south",
           "rd": "road", "roads": "road", "rec": "reception", "rev": "reversing", "chs": "siding", "csd": "siding",
           "cs": "siding", "no": "", "the": "", "and": "", "w": "west", "e": "east", "n": "north", "s": "south"}
GENERIC = {"siding", "road", "line", "loop", "up", "down", "north", "south", "east", "west", "shed", "yard", "depot",
           "carriage", "fast", "slow", "main"}             # words many roads' names share


def _words(text: str) -> List[str]:
    """A name's words as compared: abbreviations written out ('Dn Sdgs' -> 'down siding'), 'C.H.S.' as one word."""
    text = re.sub(r"\b([a-z])\.(?=[a-z]\.)", r"\1", text.casefold())          # c.h.s. -> chs.
    text = re.sub(r"\b([a-z])\s(?=[a-z]\b)", r"\1", text) if re.search(r"\b[a-z] [a-z] [a-z]\b", text) else text
    out = []
    for w in re.split(r"[^a-z0-9]+", text):
        w = _ABBREV.get(w, w)
        if w:
            out.append(w)
    return out


def anchor_of(page: MapPage, place: str, tiplocs: Sequence[str] = ()) -> Optional[Point]:
    """Where the page names the place: its TIPLOC code (strip-diagram books), else its name - the largest label
    reading as the place (a heading such as 'BRIGHTON', or 'Moorgate')."""
    for tip in list(tiplocs) + name_codes(place):
        if tip in page.codes:
            return page.codes[tip]
    best = None
    m = re.search(r"\(\s*([A-Za-z])\s*\)", place or "")
    side = _SIDE_WORDS.get(m.group(1).upper(), "") if m else ""
    for rank, lb in _naming(page, place):
        rank = (_beside(page, lb, side),) + rank     # 'London Victoria (C)': the 'VICTORIA' by 'SOUTH CENTRAL SIDE'
        if best is None or rank > best[0]:
            best = (rank, lb)                       # the most particular name ('LONDON BRIDGE CTL'), then the largest
    return (best[1].x, best[1].y) if best is not None else None


_SIDE_WORDS = {"C": "CENTRAL", "E": "EASTERN"}      # a station's side the XML names apart: London Victoria (C)
SIDE_REACH = (250.0, 12.0)                          # its side's word written this near the name, along its line


def _beside(page: MapPage, lb: Label, word: str) -> int:
    """1 when the side's word ('CENTRAL') is written just along from the label (Kent 1: 'VICTORIA' 'SOUTH CENTRAL
    SIDE'), so a station drawn as two sides is found on the right one; else 0."""
    if not word:
        return 0
    return int(any(o is not lb and abs(o.y - lb.y) <= SIDE_REACH[1] and abs(o.x - lb.x) <= SIDE_REACH[0]
                   and re.search(rf"\b{word}\b", o.text.upper()) for o in page.labels))


def named_at(page: MapPage, place: str) -> List[Point]:
    """Every label naming the place, as anchor_of reads them (Sussex 6 writes 'Streatham North Jn (Slows)' and
    'Streatham North Jn (Fast)': one junction, a label for each pair of lines)."""
    return [(lb.x, lb.y) for _rank, lb in _naming(page, place)]


def _naming(page: MapPage, place: str):
    """(rank, label) of each label reading as the place, not a signalling panel's name nor where a line goes."""
    variants = place_variants(place)
    for lb, text, panel in zip(page.labels, page.texts, page.panels):
        if text in variants or any(text in (v + " station", v + " stn") for v in variants) or \
                STABLING_TAIL.sub("", text).strip(" -") in variants:       # 'BATTERSEA PIER SIDINGS'
            if panel or _pointer(page, lb):
                continue                            # a signalling panel's name, or where a line goes
            if lb.text.count(")") > lb.text.count("("):
                continue                            # inside another's brackets ('Norwood Jn (Dn' / 'Crystal Palace)')
            yield (-next((i for i, v in enumerate(variants) if text.startswith(v)), len(variants)), lb.size), lb


_SEE = re.compile(r"^\s*(?:to|see\s+\d+[a-z]?|see\s+page\s+\d+)\s*$", re.I)


def _pointer(page: MapPage, lb: Label) -> bool:
    """A name written as where a line goes ('To / Horsham / See 39' at the edge of another station's page), not the
    station drawn there."""
    return any(o is not lb and abs(o.x - lb.x) < 45 and abs(o.y - lb.y) < 4 * max(lb.size, 4.0) and _SEE.match(o.text)
               for o in page.labels)


CHAIN = 60.0                        # a platform label this near another of the place's is the place's too


def own_platforms(labels: Sequence[Label], anchor: Optional[Point]) -> Dict[Tuple[str, str], Label]:
    """The place's platform labels, by (number, letter): for each, the one nearest where the page names the place
    (within AREA), then any further on in the same row of labels ('Platform 3' to 'Platform 0' below King's Cross's
    'Platform 4', each within CHAIN of the last)."""
    if anchor is None:
        return {}
    plats = []
    for lb in labels:
        m = _PLAT.match(lb.text.strip())
        if m:
            plats.append((math.dist((lb.x, lb.y), anchor), (m.group(1).upper(), m.group(2).upper()), lb))
    plats.sort(key=lambda x: x[0])
    own: Dict[Tuple[str, str], Label] = {}
    for d, k, lb in plats:
        if d <= AREA:
            own.setdefault(k, lb)
    if not own:                     # none so near: a strip-diagram page naming the station at the top of its strip
        for _d, k, lb in plats:     # (Bowes Park, LNE 66: 380 pt above its platforms) - those straight below or above
            if abs(lb.x - anchor[0]) <= AREA / 3 and abs(lb.y - anchor[1]) <= 1.5 * AREA:
                own.setdefault(k, lb)
    grow = bool(own)
    while grow:
        grow = False
        for d, k, lb in plats:
            if k not in own and d <= 2 * AREA and any(math.dist((lb.x, lb.y), (o.x, o.y)) <= CHAIN
                                                       for o in own.values()):
                own[k] = lb
                grow = True
    return own


def _base_plat(plat: str) -> str:
    """Platform 7 for '7F' / '7R' (its front or rear part) or '2A'."""
    return re.sub(r"(?<=\d)[A-Z]$", "", (plat or "").upper())


def _in_order(need: List[str], words: List[str]) -> bool:
    it = iter(words)
    return all(w in it for w in need)


def _alias_label(alias: str, labels: Sequence[Label], anchor: Optional[Point],
                 tracks: Sequence[Track] = ()) -> Optional[Label]:
    """The label the Map names list gives for a location ('UP SIDINGS', 'NO. 3 ROAD'): beside a siding track before
    one that is not (a standage table's 'UP SIDINGS'), then the one reading just that, then its words in that order
    ('UP SIDING NO. 1', not 'No. 1 UP SIDING'), the nearest where the page names the place first."""
    need = _words(alias)
    if not need:
        return None
    hits = [lb for lb in labels if not _PLAT.match(lb.text.strip()) and all(w in _words(lb.text) for w in need)]
    if anchor is not None:
        hits = [lb for lb in hits if math.dist((lb.x, lb.y), anchor) <= 3 * AREA]
        hits.sort(key=lambda lb: math.dist((lb.x, lb.y), anchor))
    sidings = [t for t in tracks if t.kind == "siding"]
    if sidings:
        beside = [lb for lb in hits if any(_nearest(t.pts, (lb.x, lb.y))[0] <= FAN for t in sidings)]
        hits = beside + [lb for lb in hits if lb not in beside]
    for keep in (lambda w: w == need, lambda w: _in_order(need, w), lambda w: True):
        best = [lb for lb in hits if keep(_words(lb.text))]
        if best:
            return best[0]
    return None


def _whole_last(want: List[str], loc_name: str, words: set) -> List[str]:
    """A name the XML cut short at its length limit ('Selhurst Depot Field Sidin'): its last word as the map writes
    it in full ('siding')."""
    if not want or len((loc_name or "").strip()) < 24 or want[-1] in words or len(want[-1]) < 3 or \
            any(c.isdecimal() for c in want[-1]):
        return want
    full = sorted(w for w in words if w.startswith(want[-1]))
    if not full and "siding".startswith(want[-1]):
        full = ["siding"]
    return want[:-1] + full[:1] if full else want


def label_for(key: Tuple[str, str], loc_name: str, place: str, labels: Sequence[Label],
              anchor: Optional[Point] = None, alias: str = "", tracks: Sequence[Track] = ()) -> Optional[Label]:
    """The map label a platform or road of the XML is: 'Plat 7' for platform 7 (or 7F / 7R, its front or rear
    part; 'Plat 4a' for 4A, never for 4) of the place itself - the one nearest where the page names the place, when
    a page shows several stations; for a siding location ('Brighton Wall Siding'), the label naming it ('WALL
    SIDING'), the one naming nothing else first ('Spital Sidings', not 'Spital Tamper Sidings')."""
    loc, plat = key
    if alias:                                       # Settings > Track map names: the map's own name for it
        got = _alias_label(alias, labels, anchor, tracks)
        if got is not None:
            return got
    own = norm_place(loc_name) in place_variants(place)
    m = re.match(r"^(\d+|[A-Z]$)([A-Z]?)$", (plat or "").upper())     # 7, 7F / 7R, 4A, A
    if own and m:
        if anchor is None:
            return None                             # a page not naming the place: its platforms are another station's
        mine = own_platforms(labels, anchor)
        return mine.get((m.group(1), m.group(2))) or mine.get((m.group(1), ""))
    if own and not plat:                            # the station with no platform given (Uckfield): only where that
        if anchor is None:                          # is clear - its one platform, or its name where none is drawn
            return None
        from .route import is_junction
        if is_junction(loc_name):                   # a junction has no platforms (those near are a station's):
            return next((lb for lb in labels if (lb.x, lb.y) == anchor), None)     # its name (Highbury Vale Jn)
        mine = own_platforms(labels, anchor)
        if len(mine) == 1:
            return next(iter(mine.values()))
        if not mine:
            return next((lb for lb in labels if (lb.x, lb.y) == anchor), None)
        return None
    base = set(_words(min(place_variants(place) or [""], key=len)))     # 'Bognor Sidings' is at 'bognor'
    name = re.sub(r"\b(\d+|[a-z])\s*(?:-|&|and|to)\s*(\d+|[a-z])\b", " ", norm_place(loc_name))  # 'Sidings 3-6'
    want = [w for w in _words(name) if w not in base]
    if not want:
        return None
    number = re.findall(r"\d+", plat or "")[:1]     # road 'S3' of 'Littlehampton Shed': 'NO. 3 Shed Road'
    named = [(lb, set(_words(lb.text))) for lb in labels if not _PLAT.match(lb.text.strip())]
    if anchor is not None:
        named = [n for n in named if math.dist((n[0].x, n[0].y), anchor) <= 2 * AREA]
        named.sort(key=lambda n: math.dist((n[0].x, n[0].y), anchor))
    on_page = set().union(*(w for _lb, w in named)) if named else set()
    want = _whole_last(want, loc_name, on_page)
    plain = [w for w in want if not any(c.isdecimal() for c in w)]
    special = [w for w in plain if w not in GENERIC]
    tries = [want + number] if number and number[0] not in want else []
    tries += [want, plain]                          # 'Down Siding 2': 'DOWN SIDING'
    if number:                                      # 'Hove Yard Sidings 3-6' road 3: 'No.3 Siding'
        tries.append([w for w in plain if w in on_page or w not in GENERIC] + number)
        tries.append(special + number)
    tries.append(special)                           # 'Cambridge Reception Sdgs': 'Reception'
    if want and set(plain) <= _STABLING:            # 'Streatham Hill Shed', 'Eastbourne C.S.': the map's own
        tries += [w for w in _SAME_AS if w != plain]                # word for where units stable there
    if anchor is None:                              # a page not naming the place (another station's): only a label
        tries = [t for t in tries if set(plain) <= set(t) and any(w in special for w in t)]   # with its whole name,
        # a word of its own among it (never 'Brighton Down Siding 1' by '1 DOWN', nor 'St. Albans Centre Sidings'
        # by another place's 'Distribution Centre')
    for need in tries:
        if not need or all(w.isdecimal() for w in need) or (len(need) == 1 and need[0] in GENERIC and need != want):
            continue                                # never just '2', nor just 'siding' unless that is its name
        hits = [(lb, words) for lb, words in named if all(w in words for w in need)]
        if hits:                                    # (nearest first: min keeps the first of equals)
            exact = [lb for lb, words in hits if not _extra(words, need, base)]
            return (exact or [hits[0][0]])[0]
    for w in want if anchor is not None else ():    # a signal the map writes by its number only ('Crystal Palace
        m = re.fullmatch(r"[a-z]{1,3}(\d{2,4})", w)   # Vc167' is '167' on the map): that number, written alone
        if m:
            got = next((lb for lb, _w in named if lb.text.strip() == m.group(1)), None)
            if got is not None:
                return got
    return None


_STABLING = {"shed", "carriage", "siding", "depot", "stabling"}
_SAME_AS = (["carriage", "siding"], ["carriage", "shed"], ["shed"], ["stabling", "siding"])


def _extra(words: set, need: Sequence[str], base: set) -> bool:
    """A label naming more than the road ('Spital Tamper Sidings' for 'Spital Sidings')."""
    return bool({w for w in words - set(need) - base if not re.search(r"\d|^(?:cars?|yds?|m)$", w)})


_DEPOT = re.compile(r"depot|t\s*&?\s*r\.?\s*s\.?\s*m\.?\s*d|\btmd\b|e\.?m\.?u\.?d|traincare|\bshed\b|\bc\.?s\.?d\b",
                    re.I)


def depot_label(labels: Sequence[Label], depot: str, place: str, anchor: Optional[Point]) -> Optional[Label]:
    """The label naming a depot: one with its own name ('Cauldwell Depot' for Bedford Cauldwell), else one saying
    'depot' / 'T&RSMD' nearest where the page names its place."""
    base = set(_words(min(place_variants(place) or [""], key=len)))
    own = [w for w in _words(norm_place(depot)) if w not in base and not _DEPOT.fullmatch(w)]
    if own:
        hit = [lb for lb in labels if all(w in _words(lb.text) for w in own)]
        if anchor is not None:
            hit.sort(key=lambda lb: math.dist((lb.x, lb.y), anchor))
        if hit:
            return hit[0]
    found = [lb for lb in labels if _DEPOT.search(lb.text)]
    if anchor is None:
        return found[0] if len(found) == 1 else None
    found = [lb for lb in found if math.dist((lb.x, lb.y), anchor) <= 2 * AREA]
    return min(found, key=lambda lb: math.dist((lb.x, lb.y), anchor)) if found else None


_SIGNAL = re.compile(r"^[A-Z]{1,3}\d{1,4}[A-Z]?$")

# '1', 'No. 2', 'NO. 1 Shed Road (12 CARS)', 'NO. 4 12 CARS', 'NO.1 12 CARS 390yds elec.', 'Road 3'
_ROAD_NO = re.compile(r"^(?:no\.?\s*)?(\d{1,2})(?:\s*(?:(?:shed|yard|up|down)\s+)?(?:road|rd|siding|sdg))?"
                      r"(?:\s*\(?\d{1,2}\s*cars?\)?)?(?:\s+\d{2,4}\s*(?:yds|yards|m)\.?(?:\s+elec\.?)?)?$"
                      r"|^(?:road|rd)\s*(\d{1,2})$", re.I)
_ROAD_IN = re.compile(r"\bno\.?\s*(\d{1,2})\s+(?:(?:shed|yard|up|down)\s+)?(?:road|rd|siding|sdg)\b", re.I)
_ROAD_NAME = re.compile(r"\b(?:sid(?:ing)?s?|sdgs?|road|rd|shed|loop|headshunt|neck|yard|dock|bay|chs|c\.?s\.?d?)\b",
                        re.I)
ROAD_GAP = 28.0                     # the roads of one siding are drawn within this of each other
ON_LINE = 2.0                       # a road's name written this near a running line is written on it

Line = Tuple[str, str]              # (direction, kind): ('Up', 'Fast'); '' where not said


class RouteLine(Tuple[str, str]):
    """A line as (direction, kind) - compared, hashed and kept as just those two - with the first letter of its
    route where its name or line code gives one ('B': 'DOWN BRIGHTON FAST', or a VPT's 'DBF'), so a train booked on
    the Brighton lines is not put on the Chatham lines beside them (Victoria)."""
    route: str
    guess: bool                         # only BPLAN's likely line (rstools.network.bplan), not the plan's own

    def __new__(cls, direction: str, kind: str, route: str = "", guess: bool = False) -> "RouteLine":
        self = super().__new__(cls, (direction, kind))
        self.route, self.guess = route, guess
        return self


def route_of(line: Line) -> str:
    """A line's route letter (RouteLine), '' where not known."""
    return getattr(line, "route", "")


_NOT_A_ROUTE = {"LINE", "LINES", "PASS", "PASSENGER", "GOODS", "PLATFORM", "PLAT", "SPUR", "RELIEF", "FAST",
                "SLOW", "MAIN", "LOCAL", "LOOP", "SUBURBAN"}
_LINE_LABEL = re.compile(r"^(UP|DOWN|DN)\b(.*)$")
_LINE_KINDS = (("FAST", "Fast"), ("SLOW", "Slow"), ("MAIN", "Main"), ("RELIEF", "Relief"), ("LOCAL", "Local"),
               ("LOOP", "Loop"), ("SUBURBAN", "Suburban"))


def label_line(text: str) -> Line:
    """The line a label names: ('Up', 'Fast') for 'UP BRIGHTON FAST', ('Down', 'Main') for 'DN MAIN'; ('', '')
    for anything else (a siding, 'UP SIDINGS', a station)."""
    t = " ".join((text or "").upper().replace(".", " ").split())
    t = re.sub(r"^\d{1,4}[A-Z]? (?=[A-Z]{2})", "", t)   # a points number run into it ('835 UP CHATHAM SLOW', Kent 5)
    m = _LINE_LABEL.match(t)
    if not m or len(t) > 40 or re.search(r"\b(?:SIDINGS?|SDGS?|YARD|DEPOT|SHED|PLATFORM \d+)\b", t):
        return "", ""
    kind = next((k for w, k in _LINE_KINDS if re.search(rf"\b{w}\b", m.group(2))), "")
    if not kind and not re.search(r"\bLINE\b", m.group(2)):
        return "", ""
    first = next((w for w in m.group(2).split() if w.isalpha()), "")
    return RouteLine("Up" if m.group(1) == "UP" else "Down", kind,
                     first[0] if first and first not in _NOT_A_ROUTE else "")




DEPOT_ROAD_WORDS = {"ARR": "Arrival Road", "DEP": "Departure Road", "GUL": "Gullet Road", "YD": "Yard Road",
                    "WR": "Washer Road", "IN": "In Road", "OUT": "Out Road"}   # a depot road's code in the XML


def depot_road_names(name: str, depot: str, plat: str) -> List[str]:
    """The names a depot's road is looked for by on the page ('Selhurst Depot Yard Roads' road YD1: 'Selhurst Yard
    Road', found as 'NO.1 YARD ROAD'; 'Selhurst Depot Selhurst Ex' road ARR: 'Selhurst Arrival Road'), then its
    own name. Its road's code says which road (DEPOT_ROAD_WORDS); none when the code names none."""
    m = re.fullmatch(r"([A-Z]+)\s*\d*", (plat or "").upper().strip())
    words = DEPOT_ROAD_WORDS.get(m.group(1)) if m else None
    out = [f"{depot} {words}"] if words and depot else []
    return out + [name] if name else out


def road_number(plat: str) -> Optional[int]:
    """The number of a road the XML gives ('3', 'S3', 'No.3', '1N'), None when it has none."""
    m = re.search(r"\d+", plat or "")
    return int(m.group()) if m else None


def _direction(t: Track) -> Point:
    (x0, y0), (x1, y1) = t.pts[0], t.pts[-1]
    L = math.hypot(x1 - x0, y1 - y0) or 1.0
    return (x1 - x0) / L, (y1 - y0) / L


def _parallel(a: Track, b: Track) -> bool:
    (ax, ay), (bx, by) = _direction(a), _direction(b)
    return abs(ax * by - ay * bx) < 0.2                     # within about 12 degrees


def _centre(t: Track) -> Point:
    return _along(t.pts, t.length / 2)


@dataclass
class Sidings:
    """The roads of a siding named without them on the map ('CARRIAGE SIDINGS'), in order across, and their
    numbers: read from the map's own road numbers where it writes them ('1', 'No. 2'), else counted from the road
    nearest the running line."""
    roads: List[Track]
    numbers: Dict[int, int]         # road number -> index in roads (the map's numbers; empty when counted)

    def track(self, number: int, used: Sequence[int]) -> Optional[Tuple[Track, bool]]:
        """The drawn road of road `number` (and True when counted, not read from the map); None when there is
        no such road on the page. `used`: every road number the XML gives at this siding."""
        if self.numbers:
            i = self.numbers.get(number)
            if i is not None:
                return self.roads[i], False
            known = sorted(self.numbers.items())     # a road the map does not number: counted from the nearest
            step = 1 if known[-1][1] > known[0][1] else -1      # numbered one, the way the numbers run
            n0, i0 = min(known, key=lambda kv: abs(kv[0] - number))
            i = i0 + (number - n0) * step
            ok = 0 <= i < len(self.roads) and i not in self.numbers.values()
            return (self.roads[i], True) if ok else None
        n = len(self.roads)
        if n == 1:
            return self.roads[0], True              # sidings drawn as one line ('FIELD SIDINGS'): every road on it
        nums = sorted(set(used) | {number})
        if nums[-1] <= n:
            i = number - 1                          # road 3 is the third road
        elif nums[-1] - nums[0] < n:
            i = number - nums[0]                    # roads 11 to 16: the first to the sixth
        else:
            i = nums.index(number)
        return (self.roads[i], True) if 0 <= i < n else None


def sidings_of(page: MapPage, lb: Label, tracks: Sequence[Track], loc_name: str = "") -> Sidings:
    """The roads of the sidings a label names without their numbers: the siding tracks near it, and those beside
    them (each within ROAD_GAP of the next), but not a road another siding's label names (nearer to it; a label
    with no word of its own - 'SIDINGS' under 'CARRIAGE' - is part of this name, not another siding's, and a
    running line's name - 'DOWN LOOP' - names no siding). Sidings all drawn at a slant keep the roads running
    their own way (only what runs across them is a ladder)."""
    here = (lb.x, lb.y)
    sidings = [t for t in tracks if t.kind == "siding"]
    close = [t for t in sidings if _nearest(t.pts, here)[0] <= FAN]
    if close and all(_diagonal(t) for t in close):      # sidings drawn at a slant (Horsham's Down Branch Sidings):
        main = max(close, key=lambda t: (sum(_parallel(t, o) for o in close), t.length))   # their own way: the
                                                         # one most of them run along; a ladder runs across it
        pool = [t for t in sidings if _parallel(t, main)]
    else:
        pool = [t for t in sidings if not _diagonal(t)]
    group = [t for t in pool if _nearest(t.pts, here)[0] <= FAN]
    grow = True
    while grow and len(group) < 16:
        grow = False
        for t in pool:
            if t in group or _nearest(t.pts, here)[0] > 3 * FAN:
                continue
            c = _centre(t)
            if any(_parallel(t, g) and _nearest(g.pts, c)[0] <= ROAD_GAP for g in group):
                group.append(t)
                grow = True
    mine = set(_words(lb.text)) | set(_words(norm_place(loc_name)))
    others = [o for o in page.labels if o is not lb and _ROAD_NAME.search(o.text) and set(_words(o.text)) - mine
              and not _PLAT.match(o.text.strip()) and not _ROAD_NO.match(o.text.strip())
              and label_line(o.text) == ("", "")]      # ('DOWN LOOP' names a running line, not these roads)
    keep, left = [], []
    for t in group:
        d_own = _nearest(t.pts, here)[0]
        if not any(_nearest(t.pts, (o.x, o.y))[0] < min(NEAR, d_own) for o in others):
            keep.append(t)
        else:
            left.append(t)
    if not keep:
        return Sidings([], {})
    roads, numbers = _across(page, keep)
    if numbers and left:                            # a road left out as another siding's that the map numbers as
        extra = _numbered_next(page, roads, numbers, left, others)     # this one's missing next road: this one's
        if extra:                                   # too (Streatham Hill's Up Sidings NO.1 is also the line of
            roads, numbers = _across(page, keep + extra)               # Up Siding West's NO. 2 SIDING)
    if not numbers and len(roads) > 1:              # road 1 nearest the running line (else the label)
        running = [t for t in tracks if t.kind == "running"]

        def gap(t: Track) -> float:
            c = _centre(t)
            return min((_nearest(r.pts, c)[0] for r in running), default=_nearest(t.pts, here)[0])
        if gap(roads[-1]) < gap(roads[0]) or (gap(roads[-1]) == gap(roads[0]) and
                                              _nearest(roads[-1].pts, here)[0] < _nearest(roads[0].pts, here)[0]):
            roads.reverse()
    return Sidings(roads, numbers)


def _across(page: MapPage, keep: Sequence[Track]) -> Tuple[List[Track], Dict[int, int]]:
    """Sidings' roads in order across (one road drawn in pieces: its longest piece), and the map's numbers on them."""
    dx, dy = _direction(max(keep, key=lambda t: t.length))
    nx, ny = -dy, dx
    across = sorted(keep, key=lambda t: _centre(t)[0] * nx + _centre(t)[1] * ny)
    roads: List[Track] = []
    for t in across:                                # one road drawn in pieces (through its points): the longest
        off = _centre(t)[0] * nx + _centre(t)[1] * ny
        if roads and abs(off - (_centre(roads[-1])[0] * nx + _centre(roads[-1])[1] * ny)) < 2.5:
            if t.length > roads[-1].length:
                roads[-1] = t
            continue
        roads.append(t)
    return roads, _map_numbers(page, roads)


def _numbered_next(page: MapPage, roads: Sequence[Track], numbers: Dict[int, int], left: Sequence[Track],
                   others: Sequence[Label]) -> List[Track]:
    """Of the tracks `left` out as another siding's, those the map writes a road number on ('NO.1 12 CARS', not a
    siding's own name) that the numbered roads lack, next to one of them in number: their roads too."""
    out: List[Track] = []
    for lb in page.labels:
        m = _ROAD_NO.match(lb.text.strip())
        if not m or lb in others:
            continue
        n = int(m.group(1) or m.group(2))
        if n in numbers or (n - 1 not in numbers and n + 1 not in numbers):
            continue
        here = (lb.x, lb.y)
        gaps = sorted((_nearest(t.pts, here)[0], i) for i, t in enumerate(list(roads) + list(left)))
        if not gaps or gaps[0][0] > 10 or (len(gaps) > 1 and gaps[1][0] < 1.6 * gaps[0][0] + 1):
            continue
        i = gaps[0][1] - len(roads)
        if i >= 0 and left[i] not in out:
            out.append(left[i])
    return out


def _map_numbers(page: MapPage, roads: Sequence[Track]) -> Dict[int, int]:
    """The road numbers the map writes on these roads ('1', '2', 'No. 3'), by the road each is nearest (and clearly
    nearer than any other); only when at least two are found and they run in order across the sidings."""
    if len(roads) < 2:
        return {}
    found: Dict[int, int] = {}
    clash = set()
    for lb in page.labels:
        m = _ROAD_NO.match(lb.text.strip())
        inside = _ROAD_IN.findall(lb.text) if not m else []
        if not m and len(inside) != 1:
            continue                                # (one written inside a longer label: '220yds (Electrified)
        n = int(m.group(1) or m.group(2)) if m else int(inside[0])      # NO.1 SIDING 8 CARS', Victoria)
        gaps = sorted((_nearest(t.pts, (lb.x, lb.y))[0], i) for i, t in enumerate(roads))
        if gaps[0][0] > 10 or (len(gaps) > 1 and gaps[1][0] < 1.6 * gaps[0][0] + 1):
            continue
        i = gaps[0][1]
        if n in found and found[n] != i:
            clash.add(n)
        found[n] = i
    for n in clash:
        found.pop(n, None)
    if len(set(found.values())) != len(found) or len(found) < 2:
        return {}
    order = [i for _n, i in sorted(found.items())]
    if not (order == sorted(order) or order == sorted(order, reverse=True)):
        return {}                                   # not in order across: not road numbers
    return found


def match_roads(page: MapPage, keys: Sequence[Tuple[str, str]], names: Dict[str, str], place: str,
                tiplocs: Sequence[str] = (), depots: Optional[Dict[str, str]] = None,
                used: Optional[Mapping[str, Sequence[str]]] = None, map_name: str = "") -> Dict[Tuple[str, str], Road]:
    """The drawn track of each (location, platform) key that the page names. A depot (`depots`: TIPLOC -> the depot
    it is part of) is one spot - its label, else the place's name - where only the number of units is shown. Each
    track is one road: two roads or sidings, or two platforms along the same stretch of it, never share one (the
    platforms first, then the label nearest its track; the other takes its next nearest) - but two locations' roads
    labelled far apart along one line each take their own stretch of it (Streatham Hill). A numbered road of
    sidings the map names without their numbers ('Streatham Hill Sidings' road 3, 'CARRIAGE SIDINGS') is that road
    of them - by the map's road numbers, else counted across from the running line - whatever other roads are in
    use, so it is always drawn on the same track (`used`: every platform or road the XML gives at each location).
    A road whose track was picked by hand on this page of `map_name` is on that track, and a location the Map names
    list names is found by the map's label given there (rstools.trackmap.mapnames)."""
    from .mapnames import hand_matches, map_label, map_place, road_platform
    hand = hand_matches(map_name, page.index) if map_name else {}
    depots = depots or {}
    used = used or {}
    tracks = [t for t in page.tracks if t.kind in ("running", "siding") and t.length >= 20]
    lines = [t for t in page.tracks if t.kind in ("running", "siding", "points")]
    plat_labels = [lb for lb in page.labels if _PLAT.match(lb.text.strip())]
    shapes = [t for t in page.tracks if t.kind == "platform"]
    anchor = anchor_of(page, place, tiplocs)
    out: Dict[Tuple[str, str], Road] = {}
    wanted = []
    numbered: List[Tuple[Tuple[str, str], Label, int]] = []
    for key in sorted(keys):
        name = names.get(key[0], key[0])
        if key in hand:
            continue                                # picked by hand: placed first, below
        if key[0] in depots:
            group = depots[key[0]] or name
            alias = map_label(key[0], name, key[1])    # (the Map names list's label for it first: 'Letchworth C.S.D'
            spot = (_alias_label(alias, page.labels, anchor) if alias else None) or \
                depot_label(page.labels, group, place, anchor)                  # is the 'Letchworth EMU Sidings')
            where = (spot.x, spot.y) if spot is not None else page.codes.get(key[0]) or anchor
            if where is not None:
                out[key] = Road(key, group, [where], depot=True)
            continue
        on = road_platform(key[0], name, key[1])       # a road the list puts on a platform ('REIGATE DPL': 2)
        alias = "" if on else map_label(key[0], name, key[1])
        station = "" if alias else map_place(key[0], name)     # a row of '@ station' alone: that station's own
        lb = label_for((key[0], on) if on else key, station or name, place, page.labels, anchor,   # platforms
                       alias=alias, tracks=tracks)                                  # ('Ashford International ASHF')
        if lb is None:
            continue
        number = road_number(key[1]) if lb not in plat_labels else None
        if number is not None and not re.search(rf"(?<!\d)0*{number}(?!\d)", lb.text):
            numbered.append((key, lb, number))      # a road of sidings named without it: by its number
            continue
        here = (lb.x, lb.y)
        found = sorted(((_nearest(t.pts, here), t) for t in tracks), key=lambda x: x[0][0])
        near: List[Tuple[float, Point, Track]] = [(d, q, t) for (d, q), t in found if d <= NEAR]
        fan: List[Tuple[float, Point, Track]] = []
        is_plat = lb in plat_labels
        if not near and anchor is not None and (lb.x, lb.y) == anchor:   # the station's name (no platform given):
            near = [(d, q, t) for (d, q), t in found if d <= 2 * FAN and t.kind == "running"][:1]   # nearest line
        if not is_plat:                             # a siding or road by name: its own (green) tracks first, each
            fan = [(d, q, t) for (d, q), t in found if d <= FAN and t.kind == "siding"]       # road of it on the
            fan.sort(key=lambda n: (_diagonal(n[2]), n[0]))                # next one; never the ladder joining them
            lined = [n for n in near if n[0] <= ON_LINE and n[2].kind == "running"]   # named on its own line
            near = lined + fan + [n for n in near if n not in fan and n not in lined]   # (Depot Exit Road) first
        if not near:
            if alias and not is_plat and set(_words(alias)) <= set(_words(lb.text)):
                out[key] = Road(key, lb.text, [(lb.x, lb.y)], depot=True)   # its row's label, with no track the
            continue                                # page reads beside it: a marker there (Bedford's Run Round)
        partner = next((o for o in plat_labels if o is not lb and abs(o.x - lb.x) < 35 and abs(o.y - lb.y) < 8),
                       None) if is_plat else None
        if partner is not None:                     # two platforms named in one island: the upper label is the
            above = lb.y < partner.y                # track above it, the lower the track below (when about as near)
            side = [n for n in near if (n[1][1] < lb.y) == above]
            if side and side[0][0] <= max(2 * near[0][0], near[0][0] + 8):
                near = side + [n for n in near if n not in side]
        wanted.append((near[0][0], key, lb, near, fan))

    def make(key: Tuple[str, str], lb: Label, track: Track) -> Road:
        here = (lb.x, lb.y)
        pts, guessed = _orient(track, lines, here)
        is_plat = lb in plat_labels
        span = platform_extent(pts, shapes, here) if is_plat else None
        _d, mid = _project(pts, here)
        drawn = span is not None
        if span is None and is_plat and (guessed or mid > LABEL_END):   # no platform drawn: the stretch beside its
            span = (max(0.0, mid - 60), min(_length(pts), mid + 60))      # label (a bay's label is at its end)
        text, full = lb.text.strip().upper(), names.get(key[0], key[0]).upper()
        signal = not is_plat and ((bool(_SIGNAL.match(text)) and full.endswith(text))
                                  or (text.isdecimal() and bool(re.search(rf"\b[A-Z]{{1,3}}{text}$", full))))
        cars, metres = (None, None) if is_plat else label_capacity(lb.text)    # (a TPR length, if any, wins)
        return Road(key, lb.text, pts, guessed, extent=span or (0.0, 0.0), platform=is_plat, drawn=drawn,
                    label_at=mid, signal=signal, track=track, cars=cars, metres=metres,
                    length_from="its name on the map" if cars or metres else "")

    taken: List[Road] = []
    for key in sorted(k for k in keys if k in hand):  # tracks picked by hand on the map first
        at = hand[key]
        near_hand = sorted(((_nearest(t.pts, at)[0], i, t) for i, t in enumerate(tracks)), key=lambda x: x[:2])
        if not near_hand or near_hand[0][0] > NEAR:
            continue                                # the track is no longer drawn there: found as usual
        mark = Label(f"{names.get(key[0], key[0])} {key[1]}".strip(), at[0], at[1])
        picked = make(key, mark, near_hand[0][2])
        picked.hand = True
        taken.append(picked)
        out[key] = picked
    order = sorted(wanted, key=lambda w: (w[2] not in plat_labels, w[0], w[1]))      # platforms first
    plats_first = [w for w in order if w[2] in plat_labels]
    for _d, key, lb, near, _fan in plats_first:
        _claim(key, lb, near, taken, out, make, plat_labels)
    groups: Dict[int, Sidings] = {}
    for key, lb, number in numbered:                # then numbered roads of sidings, each on its own road
        sid = groups.get(id(lb)) or groups.setdefault(id(lb), sidings_of(page, lb, tracks,
                                                                         names.get(key[0], key[0])))
        nums = [n for n in (road_number(p) for p in used.get(key[0], ())) if n is not None]
        got = sid.track(number, nums or [n for n in (road_number(k[1]) for k in keys if k[0] == key[0])
                                           if n is not None])
        if got is None and not sid.roads:           # no sidings by the label: the line it names, a running line
            line = min(((_nearest(t.pts, (lb.x, lb.y))[0], i) for i, t in enumerate(tracks)), default=None)
            if line is not None and line[0] <= NEAR:           # ('Letchworth Arrival / Departure Road'), roads
                got = (tracks[line[1]], True)                  # 1 and 2 of it on it
        if got is None:
            continue                                # no such road drawn: listed as not on this page
        cand = make(key, lb, got[0])
        cand.number, cand.counted = str(number), got[1]
        if any(o.track is got[0] and o.label != lb.text for o in taken):
            continue                                # another siding's road (by its own label)
        taken.append(cand)
        out[key] = cand
    for _d, key, lb, near, _fan in order[len(plats_first):]:
        _claim(key, lb, near, taken, out, make, plat_labels)
    for _d, key, lb, _near, fan in wanted:          # no road given: the units may stand on any road of the sidings
        road = out.get(key)
        if road is not None and fan and not road.platform and not re.search(r"\d", key[1] or ""):
            free = [n[2] for n in fan if n[2] is not road.track and not _diagonal(n[2])
                    and not any(o.track is n[2] for o in taken)]
            road.spares = [_orient(t, lines, (lb.x, lb.y))[0] for t in free]
    _share([r for r in out.values() if r.platform])
    _share_sidings(list(out.values()))
    _ends_of_sidings(list(out.values()))
    _find_buffers([r for r in out.values() if r.platform], lines)
    return out


def _claim(key, lb, near, taken: List[Road], out: Dict[Tuple[str, str], Road], make, plat_labels) -> None:
    """Put a road on the nearest of its tracks that no other road is on (along the same stretch of it)."""
    road = None
    for _dd, _q, t in near:
        cand = make(key, lb, t)
        if not any(o.track is t and _clash(cand, o) for o in taken):
            road = cand
            break
    if road is None:                                # every track of it taken: with the other roads of its sidings
        mates = [t for _dd, _q, t in near if all(o.label == lb.text and not o.number for o in taken if o.track is t)]
        if not mates and lb not in plat_labels:
            return                                  # not a siding on a platform's track: not found on this page
        road = make(key, lb, (mates or [near[0][2]])[0])     # (a platform: on the nearest, as its label says)
    taken.append(road)
    out[key] = road


_HALF = re.compile(r"^\d+([NS])$", re.I)


def _half(road: str) -> str:
    """'N' or 'S' for a road that is the north or south end of a numbered siding ('1N': siding 1's north end, as
    Brighton Down Siding 1N and 1S, the two 12-car berths of Brighton's Down Main Siding No. 1), else ''."""
    m = _HALF.match((road or "").strip())
    return m.group(1).upper() if m else ""


def _ends_of_sidings(roads: Sequence[Road]) -> None:
    """A siding's north or south end (1N, 1S) is that half of its track: the north end the half to the left, as
    the Sussex and Kent books draw London (Brighton's Down Main Sidings, Sussex 24)."""
    for r in roads:
        half = _half(r.key[1])
        if not half or r.platform or len(r.pts) < 2:
            continue
        full = _length(r.pts)
        left_first = r.pts[0][0] <= r.pts[-1][0]
        first_half = (half == "N") == left_first
        r.extent = (0.0, full / 2) if first_half else (full / 2, full)


def _measured(a: Road, b: Road, x: float) -> float:
    """b's distance x along its track, measured as a's (from a's pts[0])."""
    return x if a.pts[0] == b.pts[0] else _length(a.pts) - x


def _share(plats: Sequence[Road]) -> None:
    """Two platforms along one track with no platform drawn (Cambridge's 1 and 4): each its own side of the point
    halfway between their labels, so their trains are not drawn over each other."""
    for i, a in enumerate(plats):
        for b in plats[i + 1:]:
            if a.track is not b.track or a.drawn or b.drawn or _base_plat(a.key[1]) == _base_plat(b.key[1]):
                continue
            mid = (a.label_at + _measured(a, b, b.label_at)) / 2
            for r, other_at in ((a, _measured(a, b, b.label_at)), (b, _measured(b, a, a.label_at))):
                cut = mid if r is a else _measured(b, a, mid)
                full = _length(r.pts)
                lo, hi = r.extent if r.extent != (0.0, 0.0) else (0.0, full)
                r.extent = (max(lo, cut), hi) if r.label_at > other_at else (lo, min(hi, cut))


_LINE = re.compile(r"\b(?:loop|line|main|fast|slow|branch)\b", re.I)
SHARE_GAP = 60.0                    # two locations' roads labelled this far apart along one drawn line share it


def _share_sidings(roads: Sequence[Road]) -> None:
    """Two locations' roads on one drawn line, labelled far apart along it (Streatham Hill's Up Siding W S2 is the
    NO. 2 SIDING head shunt, Up Sidings NO.1 the same line on past the fan's ladder; both are used at once): each
    its own side of the point halfway between their labels."""
    for i, a in enumerate(roads):
        for b in roads[i + 1:]:
            if a.track is not b.track or a.platform or b.platform or a.key[0] == b.key[0] or a.track is None:
                continue
            b_at = _measured(a, b, b.label_at)
            if abs(a.label_at - b_at) < SHARE_GAP:
                continue
            mid = (a.label_at + b_at) / 2
            for r, r_at, o_at, cut in ((a, a.label_at, b_at, mid),
                                       (b, b.label_at, _measured(b, a, a.label_at), _measured(b, a, mid))):
                lo, hi = r.extent if r.extent != (0.0, 0.0) else (0.0, _length(r.pts))
                r.extent = (lo, min(hi, cut)) if r_at < o_at else (max(lo, cut), hi)


def _clash(a: Road, b: Road) -> bool:
    """Two roads on one track that would draw their units over each other: two roads or sidings, or two platforms
    along the same stretch of it (Cambridge's platforms 1 and 4 are the two ends of one; 7F is part of 7)."""
    if a.platform != b.platform:                    # a platform on a named loop ('Plat 3', 'DOWN ROCHESTER LOOP'),
        road = b if a.platform else a               # never a siding's ('Nene C.S', 'Reception')
        return not _LINE.search(road.label)
    if not a.platform:
        if a.key[0] != b.key[0] and abs(a.label_at - _measured(a, b, b.label_at)) >= SHARE_GAP:
            return False                            # two locations' roads along one line (Streatham Hill)
        if a.key[0] == b.key[0] and not re.search(r"\d", a.key[1] + b.key[1]):
            return False                            # one siding given with no road and as 'SDG' (Epsom Down Siding)
        return not (a.key[0] == b.key[0] and _half(a.key[1]) and _half(b.key[1]) and _half(a.key[1]) != _half(b.key[1])
                    and a.key[1][:-1] == b.key[1][:-1])       # the two ends of one siding (1N, 1S)
    if a.key[0] == b.key[0] and _base_plat(a.key[1]) == _base_plat(b.key[1]):
        return False
    if not (a.drawn and b.drawn):                   # labelled at about the same place along it
        return abs(a.label_at - _measured(a, b, b.label_at)) < 40
    full = _length(a.pts)
    lo_a, hi_a = a.extent if a.extent != (0.0, 0.0) else (0.0, full)
    lo_b, hi_b = b.extent if b.extent != (0.0, 0.0) else (0.0, full)
    if a.pts[0] != b.pts[0]:                        # measured from the other end
        lo_b, hi_b = full - hi_b, full - lo_b
    return min(hi_a, hi_b) - max(lo_a, lo_b) > 10


END_GAP = 25.0                      # a platform drawn within this of the end of its track ends at that end
BAY_GAP = 45.0                      # ... or, on a track with one loose end, within this of that end
LABEL_END = 60.0                    # ... or, with no platform drawn, one labelled within this of the end


def _loose(p: Point, pts: Sequence[Point], lines: Sequence[Track]) -> bool:
    """No other track joins the line `pts` at its end `p`."""
    ends = {pts[0], pts[-1]}
    return not any({o.pts[0], o.pts[-1]} != ends and (min(math.dist(p, o.pts[0]), math.dist(p, o.pts[-1])) < 2.5
                                                      or _nearest(o.pts, p)[0] < 1.5) for o in lines)


def _flip(r: Road) -> None:
    full = _length(r.pts)
    r.pts.reverse()
    r.label_at = full - r.label_at
    if r.extent != (0.0, 0.0):
        r.extent = (full - r.extent[1], full - r.extent[0])


def _heading(r: Road) -> Point:
    q = _along(r.pts, min(_length(r.pts), 100.0))
    return (q[0] - r.pts[0][0], q[1] - r.pts[0][1])


def _find_buffers(plats: Sequence[Road], lines: Sequence[Track]) -> None:
    """Which platforms end at buffer stops, so their trains are drawn against them (as trains stand at a terminus,
    whatever their length) and not in the middle of the platform. A platform whose track's only loose end is at
    the end of the platform is a bay. The diagrams often draw a terminus's platform roads apart from the throat,
    loose at both ends: those end at the buffers only at a terminus - when at least half of the place's platforms
    end there, loose - and the rest of its platforms that end with their track take the buffers' side from them."""
    bays, one, rest = [], [], []
    for r in plats:
        r.buffers = False
        full = _length(r.pts)
        lo, hi = r.extent if r.extent != (0.0, 0.0) else (0.0, full)
        near0, near1 = ((lo < (BAY_GAP if not r.guessed_end else END_GAP), full - hi < END_GAP) if r.drawn else
                        (r.label_at <= LABEL_END, full - r.label_at <= LABEL_END))
        if not r.guessed_end:                   # its one loose end is pts[0]
            if near0:
                bays.append(r)
            continue
        at0 = near0 and _loose(r.pts[0], r.pts, lines)
        at1 = near1 and _loose(r.pts[-1], r.pts, lines)
        if at0 != at1:
            if at1:
                _flip(r)
            one.append(r)
        elif near0 or near1:                    # both ends loose (or neither): the side is the others'
            rest.append((r, near0, near1))
    for r in bays:
        r.buffers = True
    if len({r.label for r in bays + one}) * 2 < len({r.label for r in plats}):
        return                                  # not a terminus: only its bays
    dx = sum(_heading(r)[0] for r in bays + one)
    dy = sum(_heading(r)[1] for r in bays + one)
    ends = list(one)
    for r, near0, near1 in rest:
        h = _heading(r)
        if h[0] * dx + h[1] * dy < 0:           # pts[-1] is on the buffers' side
            if not near1:
                continue
            _flip(r)
        elif not near0:
            continue
        ends.append(r)
    for r in ends:
        r.buffers = True
        if not r.drawn:                         # no platform drawn: the whole road, from the buffers
            r.extent = (0.0, 0.0)


def road_order(key: Tuple[str, str]) -> Tuple[str, int, str]:
    """A (location, platform) key's place in a list: platform 9 before platform 10, roads by name after them."""
    m = re.match(r"(\d+)(.*)", key[1])
    return (key[0], int(m.group(1)) if m else 10 ** 6, m.group(2) if m else key[1])


_LABEL_CARS = re.compile(r"(?i)(?<![\d.])(\d{1,2})\s*cars?(?![a-z])")
_LABEL_YARDS = re.compile(r"(?i)(?<![\d.])(\d{2,4})\s*(?:yds|yards)(?![a-z])")
YARD_M = 0.9144


def label_capacity(text: str) -> Tuple[Optional[int], Optional[float]]:
    """A siding's length as its name on the map gives it: (cars, None) for 'NO.2 SIDING 8 CARS' or '(12 CARS)
    340yds' (the cars first), (None, metres) for '220yds' alone; (None, None) when it gives neither."""
    m = _LABEL_CARS.search(text or "")
    if m and 1 <= int(m.group(1)) <= 30:
        return int(m.group(1)), None
    m = _LABEL_YARDS.search(text or "")
    if m and int(m.group(1)) >= 20:
        return None, round(int(m.group(1)) * YARD_M, 1)
    return None, None


FOUL_GAP = 6.0                      # page points left clear before the points at a siding's far end (never fouling)


# --------------------------------------------------------------------------- the picture at one time
def unit_metres(s: Stand, cars: Dict[str, int], metres: Optional[Dict[str, float]] = None) -> float:
    """A unit's length: the fleet data's, else its cars at 20.4 m (4 cars when not known)."""
    return (metres or {}).get(s.fleet) or (cars.get(s.fleet) or 4) * CAR_M


def _trains(group: Sequence[Stand]) -> List[List[Stand]]:
    """The units on a road (in standing order) as trains: those that arrived on one train, or were there from the
    start of the day and leave on one."""
    out: List[List[Stand]] = []

    def key(s: Stand):
        return (s.start, s.arrived_as) if s.arrived_as else (-1, s.end, s.leaves_as)
    for s in group:
        if out and key(out[-1][0]) == key(s) and s.formation == out[-1][0].formation and \
                (s.loc, s.plat) == (out[-1][0].loc, out[-1][0].plat):
            out[-1].append(s)
        else:
            out.append([s])
    return out


def scene(stands: Sequence[Stand], roads: Dict[Tuple[str, str], Road], t: int, cars: Dict[str, int],
          car: float = CAR, metres: Optional[Dict[str, float]] = None) -> Scene:
    """Where each unit present at time t is drawn: along its road from the stop end (a through platform: in the
    middle of the platform), in the order units stand. With the road's length known (TPR), each unit takes its true
    share of it; otherwise a car is `car` page points, squeezed so a train never runs off the drawn platform."""
    out = Scene(t)
    depot_units: Dict[Tuple[str, Point], int] = {}
    on: Dict[int, Tuple[Road, List[Tuple[Tuple[str, str], List[Stand]]]]] = {}
    for key, group in present(stands, t).items():
        road = roads.get(key) or (roads.get((key[0], _base_plat(key[1]))) if key[1] else None)   # 7F / 7R: 7
        if road is None:
            out.unplaced[key] = group
            continue
        if road.depot:                              # depots are not planned road by road: a total only
            spot = (road.label, road.pts[0])
            depot_units[spot] = depot_units.get(spot, 0) + len(group)
            continue
        on.setdefault(id(road), (road, []))[1].append((key, group))
    for road, parts in on.values():                 # a platform's front part (7F) first, then 7, then its rear (7R)
        parts.sort(key=lambda p: ({"F": 0, "R": 2}.get(p[0][1][-1:].upper(), 1) if p[0][1] != _base_plat(p[0][1])
                                  else 1, p[0][1]))
        group = [s for _k, g in parts for s in g]
        part_of = {id(s): k for k, g in parts for s in g}
        lanes = [road.pts] + ([] if road.platform else road.spares)
        full = _length(road.pts)
        lo, hi = road.extent if road.extent != (0.0, 0.0) else (0.0, full)
        span = max(hi - lo, 1.0)
        need = {id(s): unit_metres(s, cars, metres) for s in group}
        total = sum(need.values())
        cap = road.capacity
        fill = (bool(cap) and not road.platform and not road.signal and road.track is not None
                and road.track.kind == "siding")    # a siding of known length: drawn to it, whatever its scale
        if fill:                                    # (a 12-car siding's 12-car train fills it, short of its points)
            k = max(span - FOUL_GAP, span / 2) / cap    # type: ignore[operator]
        elif cap:                                   # page points per metre: the platform drawn is its TPR length
            k = span / cap if road.drawn else min(car / CAR_M, span / cap)    # (none drawn: a car is `car`)
        else:
            k = min(car / CAR_M, span / max(total / len(lanes), 1.0))
        if road.signal:                             # standing at a signal: either side of it
            k = car / CAR_M if not cap else min(car / CAR_M, k)
            first = max(1.0, road.label_at - total * k / 2)
        elif fill and road.guessed_end:             # which end it stops at not known: clear of both ends
            first = lo + max(FOUL_GAP / 2, (span - total * k) / 2)
        elif road.at_buffers:
            first = 1.0 if lo < END_GAP else lo     # against the buffer stop, whatever the train's length
        elif road.platform:
            first = lo + max(0.0, (span - total * k) / 2)     # a through platform: in its middle
        else:
            first = lo + 1.0
        over = bool(cap) and total > cap + 0.5 and len(lanes) == 1      # type: ignore[operator]
        lane, pos = 0, first
        for train in _trains(group):
            m = sum(need[id(s)] for s in train)
            if pos > first + 0.5 and lane + 1 < len(lanes) and pos + m * k > _length(lanes[lane]) + 0.5:
                lane, pos = lane + 1, 1.0           # this road is full: the next road of the sidings
            pts = lanes[lane]
            at = pos
            for s in train:
                stop = pos + need[id(s)] * k - 1.0
                end_of = (lo + span) if lane == 0 else _length(pts)
                out.units.append(UnitDraw(s, _along(pts, pos), _along(pts, stop),
                                          beyond=over and pos + need[id(s)] * k > end_of + 0.5,
                                          path=_between(pts, pos, stop)))
                pos += need[id(s)] * k
            n = sum(cars.get(s.fleet) or 4 for s in train)
            out.trains.append(TrainDraw(part_of[id(train[0])], train, _along(pts, at), _along(pts, pos - 1.0), m, n,
                                        over, path=_between(pts, at, pos - 1.0)))
        if over:
            n_all = sum(cars.get(s.fleet) or 4 for s in group)
            room = f"{road.metres:.0f} m platform" if road.metres else f"{road.cars}-car road"
            out.warnings.append(f"{road.name}: {n_all} cars ({total:.0f} m) - longer than the {room}"
                                + (f" ({road.length_from})" if road.length_from else ""))
    out.counts = [(name, where, n) for (name, where), n in sorted(depot_units.items())]
    return out


# --------------------------------------------------------------------------- what is written beside each train
def train_text(tr: TrainDraw, show: Dict[str, bool], clock=None, night: bool = False) -> List[str]:
    """The lines written beside a train: its headcodes once for the whole formation (arrived as > leaves as, or the
    next day's working when berthed overnight), then its units ('377/4 BI19 + 377/4 BI20') or only its length
    ('8 cars'). `show`: headcodes, diagrams, types, times, length (the train's length only, not its units)."""
    def hhmm(x: int) -> str:
        return clock(x) if clock else plain_clock(x)
    first = tr.stands[0]
    lines: List[str] = []
    night = night or any(s.next_train or s.next_unit for s in tr.stands)
    if show.get("headcodes", True):
        outs = list(dict.fromkeys((s.next_train or s.next_unit) if night else s.leaves_as for s in tr.stands
                                  if ((s.next_train or s.next_unit) if night else s.leaves_as)))
        came = first.arrived_as or ("" if night else "start")
        went = "/".join(outs) or ("?" if night else "end")
        if night:
            when = list(dict.fromkeys(hhmm(s.next_time) + (f" {s.next_day}" if s.next_day else "")
                                      for s in tr.stands if s.next_time >= 0))
            lines.append(f"{came} > {went}" + (f" {'/'.join(when)}" if show.get("times", True) and when else ""))
        else:
            text = f"{came} > {went}"
            if show.get("times", False):
                text += f"  {hhmm(first.start) if first.arrived_as else '..'}-" \
                        f"{hhmm(max(s.end for s in tr.stands)) if outs else '..'}"
            lines.append(text)
    if show.get("length", False):
        types = Counter(s.fleet for s in tr.stands)
        kinds = " + ".join((f"{n}x" if n > 1 else "") + f for f, n in types.items()) if show.get("types", True) \
            else ""
        from rstools.naming import plural
        lines.append(plural(tr.cars, "car") + (f" ({kinds})" if kinds else ""))
    else:
        runs: List[Tuple[str, List[str]]] = []     # units of one type together: '377/4 BI141+BI142'
        for s in tr.stands:
            diag = s.unit + (f">{s.next_unit}" if night and s.next_unit and s.next_unit != s.unit else "")
            fleet = s.fleet if show.get("types", True) else ""
            if runs and runs[-1][0] == fleet:
                runs[-1][1].append(diag)
            else:
                runs.append((fleet, [diag]))
        parts = []
        for fleet, diags in runs:
            if show.get("diagrams", True):
                parts.append((fleet + " " if fleet else "") + "+".join(diags))
            elif fleet:
                parts.append(fleet if len(diags) == 1 else f"{len(diags)}x{fleet}")
        if parts:
            lines.append(" + ".join(parts))
    if tr.over:                                 # said in words, not only by the red edge (IMP-15)
        if lines:
            lines[-1] += " (too long)"
        else:
            lines.append("(too long)")
    return lines


Rect = Tuple[float, float, float, float]


def _overlap(a: Rect, b: Rect) -> float:
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    return w * h if w > 0 and h > 0 else 0.0


def _to_segment(p: Point, a: Point, b: Point) -> float:
    dx, dy = b[0] - a[0], b[1] - a[1]
    d2 = dx * dx + dy * dy
    f = 0.0 if d2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / d2))
    return math.hypot(p[0] - a[0] - f * dx, p[1] - a[1] - f * dy)


def near_paths(points: Sequence[Point], paths: Sequence[Sequence[Point]], gap: float = 12.0) -> List[int]:
    """Which points (label centres) are within `gap` page points of a path (the stretch of road a train stands
    on, its ends included): the signal and points numbers on the trains' way."""
    segs = [(a, b) for path in paths for a, b in zip(path, path[1:])] + \
        [(path[0], path[0]) for path in paths if len(path) == 1]
    if not segs:
        return []
    boxes = [(min(a[0], b[0]) - gap, min(a[1], b[1]) - gap, max(a[0], b[0]) + gap, max(a[1], b[1]) + gap)
             for a, b in segs]
    out = []
    for i, p in enumerate(points):
        if any(x0 <= p[0] <= x1 and y0 <= p[1] <= y1 and _to_segment(p, a, b) <= gap
               for (a, b), (x0, y0, x1, y1) in zip(segs, boxes)):
            out.append(i)
    return out


def place_labels(items: Sequence[Tuple[Point, Point, float, float]], obstacles: Sequence[Rect] = (),
                 bounds: Optional[Rect] = None, soft: Sequence[Rect] = (),
                 prefer: Sequence[Optional[Tuple[Point, bool]]] = ()) -> List[Tuple[Point, bool]]:
    """Where to write each train's label (on screen): beside the train, above or below it and further out until it
    overlaps no label already placed nor any train (nor, where it can, the map's names: `soft`); when nowhere is
    clear, the least crowded place, with a line back to the train (True). `items`: (train's one end, other end,
    label width, height) in screen pixels. `prefer`: for each item, the spot its label had last time (its centre
    and whether it needed a line), kept while it is still clear and partly in `bounds`, so a label stays put as
    the map moves or zooms. A label is kept inside `bounds` only while its train is in them."""
    placed: List[Rect] = []
    out: List[Tuple[Point, bool]] = []
    for n, (a, b, w, h) in enumerate(items):
        mx, my = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
        L = math.dist(a, b) or 1.0
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        nx, ny = -uy, ux
        if ny > 0 or (ny == 0 and nx > 0):
            nx, ny = -nx, -ny                       # 'above' first
        inside = bounds is None or (bounds[0] <= mx <= bounds[2] and bounds[1] <= my <= bounds[3])
        cands = []
        was = prefer[n] if n < len(prefer) else None
        if was is not None:
            (px, py), pfar = was
            if bounds is None or (px + w / 2 > bounds[0] and px - w / 2 < bounds[2] and py + h / 2 > bounds[1]
                                  and py - h / 2 < bounds[3]) or not inside:
                cands.append(((px, py), pfar))
        for gap in (6.0, 40.0):                     # past the train's far end, along its road (a terminus)
            d = gap + abs(ux) * w / 2 + abs(uy) * h / 2
            cands.append(((b[0] + ux * d, b[1] + uy * d), gap > 6))
        for off in (7, 20, 34, 50, 68):
            for sign in (1, -1):
                for slide in (0.0, -0.3, 0.3):
                    d = off + abs(nx) * w / 2 + abs(ny) * h / 2
                    cx = mx + sign * nx * d + slide * L * ux
                    cy = my + sign * ny * d + slide * L * uy
                    cands.append(((cx, cy), off >= 34))
        x0 = min(c[0][0] for c in cands) - w / 2     # (only what lies where one of them could be counts: the same
        x1 = max(c[0][0] for c in cands) + w / 2     # costs, without measuring every label on the page each time)
        y0 = min(c[0][1] for c in cands) - h / 2
        y1 = max(c[0][1] for c in cands) + h / 2
        near_placed = [o for o in placed if o[0] < x1 and x0 < o[2] and o[1] < y1 and y0 < o[3]]
        near_obst = [o for o in obstacles if o[0] < x1 and x0 < o[2] and o[1] < y1 and y0 < o[3]]
        near_soft = [o for o in soft if o[0] < x1 and x0 < o[2] and o[1] < y1 and y0 < o[3]]
        best, best_cost = cands[0], math.inf
        for (cx, cy), far in cands:
            r = (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)
            cost = sum(_overlap(r, o) for o in near_placed) * 3 + sum(_overlap(r, o) for o in near_obst)
            kept = was is not None and (cx, cy) == was[0]
            if near_soft and not kept:                  # (a label kept where it was may lie over a name)
                cost += 0.3 * sum(_overlap(r, o) for o in near_soft)
            if inside and bounds is not None and not kept and (r[0] < bounds[0] or r[1] < bounds[1]
                                                               or r[2] > bounds[2] or r[3] > bounds[3]):
                cost += w * h * 0.5
            if cost < best_cost - 1e-6:
                best, best_cost = ((cx, cy), far), cost
                if cost == 0:
                    break
        (cx, cy), far = best
        placed.append((cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2))
        out.append(((cx, cy), far))
    return out
