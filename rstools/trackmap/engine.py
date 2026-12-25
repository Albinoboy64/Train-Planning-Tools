"""Everything the track map view needs, read once: a page of a kept track map, the units standing at the place on a
day (from an Attune XML), which drawn track each platform or road is, and the cars of each fleet. The window asks
for the picture at a time (`View.at`) and draws it."""
from __future__ import annotations

import os
import re
import threading
from collections import Counter
from dataclasses import dataclass, field, replace
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from rstools.plainerror import sentence
from rstools.clock import DAY_SECONDS, clock    # (clock: '05:34', past midnight as the next day's; also imported
#                                                  from here by the window, Side by side and the timetable tools)
from rstools.days import DAY_NAMES

from .direction import by_direction, chosen_by_direction
from .mapnames import holding
from .offmap import neighbours
from .occupancy import END, Stand, place_locations, stands
from .pdfmap import MapPage, TrackMapError, click_map, load_map
from .scene import Road, Scene, anchor_of, match_roads, scene


@dataclass
class View:
    page: MapPage
    place: str
    day: int
    locations: Dict[str, str]           # TIPLOC -> name (the place's own)
    stands: List[Stand]
    roads: Dict[Tuple[str, str], Road]
    cars: Dict[str, int]
    warnings: List[str] = field(default_factory=list)
    metres: Dict[str, float] = field(default_factory=dict)      # fleet -> unit length
    night: bool = False                 # overnight berthing: the units berthed after the day's last train
    map_name: str = ""

    def at(self, t: int) -> Scene:
        return scene(self.stands, self.roads, NIGHT if self.night else t, self.cars, metres=self.metres)

    def events(self) -> List[int]:
        """Every time something arrives or leaves (for stepping train by train)."""
        return sorted({s.start for s in self.stands if s.start >= 0} | {s.end for s in self.stands if s.end < END})

    def focus(self, margin: float = 90.0) -> Optional[Tuple[float, float, float, float]]:
        """The part of the page worth showing: the place's platforms and roads (and where it is named), with a
        margin; None when nothing of it is on the page."""
        pts = [p for r in self.roads.values() for p in (r.pts if not r.depot else r.pts[:1])]
        if not pts:
            return None
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        x0, y0, x1, y1 = min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin
        w, h = max(x1 - x0, 360.0), max(y1 - y0, 220.0)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        return (max(0.0, cx - w / 2), max(0.0, cy - h / 2), min(self.page.width, cx + w / 2),
                min(self.page.height, cy + h / 2))


NIGHT = END - 60                        # the overnight picture: just before the end of the day shown (05:59)


def _read_xml(path: str):
    from rstools.berthing.xmlread import BerthingError, read_xml
    try:
        return read_xml(path)                    # (read_xml remembers the file itself)
    except BerthingError as exc:
        raise TrackMapError(str(exc))


def day_to_show(xml_path: str, wanted: int) -> int:
    """`wanted` (today's weekday, when the user has not picked a day) if the XML has unit diagrams that day, else
    the next day that has some (an XML exported without its Saturday diagrams opens on Sunday, say)."""
    xml = _read_xml(xml_path)
    have = {d for diag in xml.diagrams for d in diag.days}
    return next((d % 7 for d in range(wanted, wanted + 7) if d % 7 in have), wanted)


ALL_MAPS = "All track maps"


def depot_locations(names: Dict[str, str]) -> Dict[str, str]:
    """Which of these locations are depots (Settings > Depots), each with the depot it is part of: only the total
    of units at each depot is shown."""
    from rstools.statspack.units import Depots
    dep = Depots.load(names)
    return {t: dep.depot_of(t) for t in sorted(names) if dep.depot_of(t)}


_CACHE: list = []                       # [(the XML read, its berthing stays, every road used at each location)]


def _of_xml(xml) -> Tuple[list, Dict[str, List[str]]]:
    """The XML's berthing stays and every platform or road it gives at each location, worked out once while the
    same XML is shown."""
    hit = _CACHE[0] if _CACHE else None
    if hit is not None and hit[0] is xml:
        return hit[1], hit[2]
    from rstools.berthing.stays import build as stays_of
    used: Dict[str, set] = {}
    for tr in xml.trains.values():
        for c in tr.calls:
            if c.plat:
                used.setdefault(c.loc, set()).add(c.plat)
    out = (stays_of([xml]).stays, {loc: sorted(p) for loc, p in used.items()})
    _CACHE[:] = [(xml, *out)]
    return out


def roads_used(xml, locs: Sequence[str]) -> Dict[str, List[str]]:
    """Every platform or road the XML gives at these locations (on any day): a numbered road of a siding is found
    by its number among them, the same whichever roads are in use on the day shown."""
    every = _of_xml(xml)[1]
    return {loc: every.get(loc, []) for loc in locs}


def night_stands(xml, locs: Sequence[str], day: int) -> List[Stand]:
    """The units berthed overnight at these locations after `day`'s diagrams (0 = Monday): each with the train it
    arrived on and the working it leaves on next (Attune's next-day notes, as on the berthing charts)."""
    from rstools.berthing.stays import _NOTE
    want = set(locs)
    out: List[Stand] = []
    by_key: Dict[str, list] = {}
    for d in xml.diagrams:
        by_key.setdefault(d.key, []).append(d)
    for st in _of_xml(xml)[0]:
        if st.loc not in want or (st.fleet or "").upper() == "MAINT":
            continue
        if (day - st.first_night) % 7 >= st.nights:
            continue                            # not berthed that night
        form = tuple(st.arrive.coupled) or (st.unit,)
        dep = st.depart
        next_day = ""
        if dep is not None and dep.day != (day + 1) % 7:
            next_day = DAY_NAMES[dep.day][:3]
        nxt_train, nxt_unit, nxt_time = (dep.train, dep.unit, dep.time) if dep else ("", "", -1)
        if dep is None:                             # the next day's diagrams are not in the XML: its note says
            mine = next((d for d in by_key.get(st.unit, []) if st.first_night in d.days), None)   # what and when
            note = next((m for m in (_NOTE.match(n) for n in (getattr(mine, "notes", None) or [])) if m), None)
            if note is not None:
                nxt_unit = note.group(1) + note.group(2)
                nxt_time = int(note.group(3)) * 3600 + int(note.group(4)) * 60
                same = next((d for d in by_key.get(nxt_unit, []) if d.moves and abs(
                    d.moves[0].dep % 86400 - nxt_time) <= 120 and d.moves[0].origin == st.loc), None)
                nxt_train = same.moves[0].train if same is not None else ""      # its headcode on another day
                days = note.group(5)
                if days:
                    from rstools.days import days_of_code
                    run = days_of_code(days)
                    if run and (day + 1) % 7 not in run:
                        next_day = DAY_NAMES[min(run, key=lambda x: (x - day - 1) % 7)][:3]
        plat = st.plat or (dep.plat if dep is not None else "")
        out.append(Stand(st.unit, st.fleet, st.loc, plat, st.arrive.time if st.first_night == day else 0, END,
                         st.arrive.train, "", form, form.index(st.unit) if st.unit in form else 0,
                         next_train=nxt_train, next_unit=nxt_unit, next_time=nxt_time, next_day=next_day,
                         leaves_from=dep.plat if dep is not None and dep.plat and dep.plat != plat else ""))
    out.sort(key=lambda s: (s.loc, s.plat, s.start, s.order))
    return out


def _fleet() -> Tuple[Dict[str, int], Dict[str, float]]:
    from rstools.statspack.fleet import FleetTable
    rows = FleetTable.load().rows
    return {r.cls: r.cars for r in rows if r.cars}, {r.cls: r.length for r in rows if r.length}


def _stands_for(xml, locs: Sequence[str], day: int, night: bool) -> List[Stand]:
    if night:
        return night_stands(xml, locs, day)
    found = stands(xml, locs, day)
    _over_midnight(xml, locs, day, found)
    morning = [s for s in found if s.start == 0 and not s.arrived_as and not s.passing]
    if morning:                                 # there from the start of the day: on the road it was berthed on
        put = {(n.next_unit or n.unit, n.loc): n.plat for n in night_stands(xml, locs, (day - 1) % 7) if n.plat}
        for s in morning:                       # the night before (as the overnight view shows it)
            p = put.get((s.unit, s.loc))
            if p and p != s.plat:
                s.leaves_from = s.leaves_from or s.plat
                s.plat = p
        found.sort(key=lambda s: (s.loc, s.plat, s.start, s.order))
    return found


def _over_midnight(xml, locs: Sequence[str], day: int, found: List[Stand]) -> None:
    """`found` (a day's stands) with the day before's trains still running after midnight taken in: a unit there
    from the start of the day is there from when its train arrives, not from 00:00 as well as on the train, and one
    that calls or turns round here after midnight stands here until it goes."""
    before = (day - 1) % 7
    night = night_stands(xml, locs, before)
    known = {(n.next_unit, n.loc): n for n in night if n.next_unit and not n.next_day}
    morning = [s for s in found if s.start == 0 and not s.arrived_as and not s.passing]
    _hold_back([s for s in morning if (s.unit, s.loc) not in known], [n for n in night if not n.next_unit])
    for s in morning:
        n = known.get((s.unit, s.loc))
        if n is not None and DAY_SECONDS < n.start < s.end + DAY_SECONDS:
            s.start, s.arrived_as, s.formation, s.order = n.start - DAY_SECONDS, n.arrived_as, n.formation, n.order
            if n.unit != s.unit:
                s.was = n.unit
            if n.plat and n.plat != s.plat:                # on the road it came in on, until it leaves
                s.leaves_from = s.leaves_from or s.plat
                s.plat = n.plat
    found += [replace(s, start=s.start - DAY_SECONDS, end=s.end - DAY_SECONDS) for s in stands(xml, locs, before)
              if s.leaves_as and s.end > DAY_SECONDS]
    found.sort(key=lambda s: (s.loc, s.plat, s.start, s.order))


def _hold_back(morning: List[Stand], night: List[Stand]) -> None:
    """The units there in the morning (`morning`) and those that came in the night before (`night`) that the XML does
    not join up: where more of a type are there than had come in by midnight, that many wait for the trains that
    bring them in after it. Which unit came on which train is not known, so none says what it came in as."""
    units: Dict[Tuple[str, str], List[Stand]] = {}
    for s in morning:
        units.setdefault((s.loc, s.fleet), []).append(s)
    for key, there in units.items():
        came = [n for n in night if (n.loc, n.fleet) == key]
        late = sorted((n for n in came if n.start > DAY_SECONDS), key=lambda n: n.start)
        for n in late[:max(0, len(there) - (len(came) - len(late)))]:
            at = n.start - DAY_SECONDS
            free = [s for s in there if s.start == 0 and s.end > at]
            if free:                                       # (the same diagram, else the same road, else the last to go)
                max(free, key=lambda s: (s.unit == n.unit, s.plat == n.plat, s.end)).start = at


def _names_of(xml, locs: Sequence[str], extra: Optional[Mapping[str, str]]) -> Dict[str, str]:
    """The locations' names: the XML's, else those of the trains shown (`extra`), else the TIPLOC."""
    names = {**dict(extra or {}), **(xml.locations if xml is not None else {})}
    return {tip: names.get(tip, tip) for tip in locs}


def _place_of(xml_path: str, place: str, day: int, night: bool, extra: Optional[Mapping[str, str]]):
    """(the XML or None, the place's locations, the units standing there): from the XML; with no XML (`extra`: the
    TIPLOC -> name of trains shown without one, such as two train prints compared), its locations only."""
    if not xml_path and extra:
        locs = place_locations(dict(extra), place)
        if not locs:
            raise TrackMapError(f"'{place}' is not a location the train calls at or passes.")
        return None, locs, []
    if not os.path.isfile(xml_path):
        from rstools.fsutil import no_file
        raise TrackMapError(no_file(xml_path))
    xml = _read_xml(xml_path)
    locs = place_locations(xml.locations, place)
    if not locs and extra:                      # (a place on the train followed that the XML gives no name)
        locs = place_locations(dict(extra), place)
    if not locs:
        raise TrackMapError(f"'{place}' is not a location in {os.path.basename(xml_path)}.")
    return xml, locs, _stands_for(xml, locs, day, night)


_JOINS: Dict[str, Tuple[tuple, MapPage]] = {}     # joined view's map name -> (its pages, the page joining them)
_JOINS_LOCK = threading.Lock()


def page_of(map_name: str, page_index: int) -> MapPage:
    """Page `page_index` of a kept map, or a view joining pages (map name join.JOINED...: its pages lined up and
    joined, made once while those pages are unchanged)."""
    from .join import join, offset, parts_of
    parts = parts_of(map_name)
    if not parts:
        page = next((p for p in load_map(map_name) if p.index == page_index), None)
        if page is None:
            raise TrackMapError(f"The track map '{map_name}' has no page {page_index + 1}.")
        return page
    pages = [page_of(n, i) for n, i in parts]
    with _JOINS_LOCK:                # the very same pages (kept, not their ids: a freed page's id is used again)
        got = _JOINS.get(map_name)
        if got is not None and len(got[0]) == len(pages) and all(a is b for a, b in zip(got[0], pages)):
            return got[1]
    page = pages[0]
    for p in pages[1:]:
        shift = offset(page, p)
        if shift is None:
            raise TrackMapError("These pages of the track maps can no longer be lined up: "
                                + " + ".join(q.title or f"page {q.index + 1}" for q in pages) + ".")
        page = join(page, p, shift)
    _keep_join(map_name, tuple(pages), page)
    return page


def _keep_join(map_name: str, pages: tuple, page: MapPage) -> None:
    """Keep a joined view with the very pages it was made from (at most 16 views)."""
    with _JOINS_LOCK:
        if len(_JOINS) > 16:
            _JOINS.clear()
        _JOINS[map_name] = (pages, page)


@holding
def build(map_name: str, page_index: int, xml_path: str, place: str, day: int, night: bool = False,
          extra: Optional[Mapping[str, str]] = None, extra_keys: Sequence[Tuple[str, str]] = ()) -> View:
    """The view of `place` (a station or siding name, e.g. 'Brighton') on page `page_index` of the kept map, from the
    XML's diagrams running on `day` (0 = Monday) - through the day, or (night) the units berthed overnight after it.
    With no XML (`xml_path` ''), the place's locations from `extra` and no units; `extra_keys`: platforms and roads
    to find on the page as well (those of a train shown on it)."""
    from .lengths import berth_cars, chart_cars, road_length, stored
    page = page_of(map_name, page_index)
    xml, locs, found = _place_of(xml_path, place, day, night, extra)
    names = _names_of(xml, locs, extra)
    if xml is not None:                         # no platform in the XML: the one its train runs in on (direction)
        by_direction(page, map_name, xml_path, day, found, place, names)
    keys = sorted({(s.loc, s.plat) for s in found} | {k for k in extra_keys if k[0] in locs})
    depots = depot_locations(names)
    roads = match_roads(page, keys, names, place, tiplocs=locs, depots=depots,
                        used=roads_used(xml, locs) if xml is not None else None, map_name=map_name)
    if xml is not None and keys and not roads:  # none of the place on this page: marked beside a neighbour drawn
        from .offmap import markers             # here, where the page marks it (a place no page draws)
        roads = markers(page, map_name, keys, names, neighbours(xml, locs))
    table, chart = stored(), berth_cars()
    for r in roads.values():                    # a road's length: the TPR's, else the berthing chart's capacity,
        if not r.depot:                         # else what its name on the map says ('8 CARS')
            got = road_length(place, names.get(r.key[0], r.key[0]), r.key[1], table)
            if got.metres or got.cars:
                r.metres, r.cars, r.length_from = got.metres, got.cars, "TPR"
            elif chart_cars(r.key[0], r.key[1], chart):
                r.metres, r.cars, r.length_from = None, chart_cars(r.key[0], r.key[1], chart), "berthing chart"
    cars, metres = _fleet()
    warnings = []
    missing = sorted({s.fleet for s in found if s.fleet not in cars})
    if missing:
        warnings.append("No car count in the fleet data for " + ", ".join(missing) + ": drawn as 4 cars.")
    off = sorted({k for k in keys if k not in roads})
    if off:
        warnings.append("Not on this page (listed beside the map, with the page they are on): "
                        + ", ".join(dict.fromkeys(f"{names.get(k[0], k[0])}{' ' + k[1] if k[1] else ''}" for k in off)))
    counted = sorted({r.label for r in roads.values() if r.counted})
    if counted:
        warnings.append("Roads numbered from the running line (road 1 nearest; the map has no numbers): "
                        + ", ".join(counted))
    split = sorted({f"{names.get(s.loc, s.loc)} {s.plat} (leaves from {s.leaves_from})" for s in found
                    if s.leaves_from and not s.passing})
    if split:
        warnings.append("Shown on the road they came in on, though the XML has them leave from another: "
                        + ", ".join(split[:6]) + (f" and {len(split) - 6} more" if len(split) > 6 else ""))
    if depots:
        warnings.append("Depots show only how many units are there: "
                        + ", ".join(sorted(set(depots.values()))))
    if night and not found:
        warnings.append(f"No unit is berthed at {place} overnight after {DAY_NAMES[day]}'s diagrams.")
    if night and any(not s.next_unit for s in found):
        warnings.append("The XML does not say what some units work next (no next-day note): shown as '?'.")
    return View(page, place, day, names, found, roads, cars, warnings, metres, night, map_name)


@holding
def places_in(xml_path: str, day: int) -> List[Tuple[str, int]]:
    """The places units stand at on `day`, as (name, unit stands between trains), busiest first; places only
    called at on the way come last."""
    if not os.path.isfile(xml_path):
        from rstools.fsutil import no_file
        raise TrackMapError(no_file(xml_path))
    xml = _read_xml(xml_path)
    found = stands(xml, list(xml.locations), day)
    places = _places(xml.locations, sorted({s.loc for s in found}))
    head_of = {tip: head for head, tips in places.items() for tip in tips}
    count: Counter = Counter({head: 0 for head in places})
    count.update(head_of[s.loc] for s in found if not s.passing and s.loc in head_of)
    return sorted(((p, n) for p, n in count.items()), key=lambda x: (-x[1], x[0]))


@dataclass
class PageChoice:
    """A page that may show a place: the platforms and roads of it found there."""
    map_name: str
    page: MapPage
    found: frozenset                    # the (location, platform) keys drawn on it
    total: int                          # of the place's keys used on the day
    named: bool                         # the page names the place itself (not just a 'P 5' of another station)
    head: str = ""                      # how the page names the place ('HORSHAM'), else its largest heading

    @property
    def name(self) -> str:
        """'Sussex 39 – HORSHAM' ('Sussex 25 + Sussex 27 – BRIGHTON' for pages joined)."""
        p = self.page
        return (p.title or f"Page {p.index + 1}") + (f" – {self.head}" if self.head else "")

    @property
    def book(self) -> str:
        """The map (book) it is in, as shown: the books of pages joined once each ('Sussex + Kent')."""
        from .join import books_of
        return books_of(self.map_name)


def _head(p: MapPage, where: Optional[Tuple[float, float]], place: str = "") -> str:
    """How the page names the place ('HORSHAM'); its own name where the page gives it by code (strip books), else
    the page's largest heading."""
    from .pdfmap import map_text, norm_place, place_variants, useful_label
    if where is not None:
        lb = min(p.labels, key=lambda lb: (lb.x - where[0]) ** 2 + (lb.y - where[1]) ** 2, default=None)
        variants = place_variants(place) if place else []
        if lb is not None and (lb.x, lb.y) == where and (not variants or any(
                norm_place(lb.text).startswith(v) for v in variants)):
            return map_text(lb.text)
        if place:
            return place
    return next((map_text(h) for h in p.headings if useful_label(h, p.title)), "")


OVERVIEW_LABELS = 280                   # a page with more labels than this, and over 50 to each drawn line, is an
                                        # overview map or index of the book (every station named, no track)


def overview(p: MapPage) -> bool:
    """The book's overview map or index page (Kent's page 3, Sussex's page 3): many names and next to no track, so
    never the page of a place. Or a map of the book's pages to click on (the EM and LNE books' page 4: its roads and
    rivers read as lines). Worked out once per page read (a kept map's pages are not changed)."""
    got = p.__dict__.get("_overview")
    if got is None:
        lines = sum(1 for t in p.tracks if t.kind in ("running", "siding") and t.length >= 20)
        got = (click_map([lb.text for lb in p.labels])
               or (len(p.labels) > OVERVIEW_LABELS and len(p.labels) > 50 * max(lines, 1)))
        p.__dict__["_overview"] = got
    return bool(got)


def warm_up(stop: Optional[threading.Event] = None) -> int:
    """Read the kept maps into memory and work out what every search of them needs (each page's place names), so
    the first place looked for is shown as quickly as the next. Stops early when `stop` is set; returns the pages
    made ready. Run off the window's thread."""
    from .copies import groups
    from .pdfmap import stored_maps
    done = 0
    maps: Dict[str, List[MapPage]] = {}
    for name in stored_maps():
        try:
            pages = maps[name] = load_map(name)
        except TrackMapError:
            continue                             # (said when the map is opened)
        for p in pages:
            if stop is not None and stop.is_set():
                return done
            if not overview(p) and len(p.tracks) >= 4:
                _ = (p.headings, p.blob)          # cached on the page (its texts and panels with them)
            done += 1
    if maps and not (stop is not None and stop.is_set()):
        groups(maps)                             # (which pages are copies of others: worked out once)
    return done


def _candidates(maps: Dict[str, List[MapPage]], place: str, locs: Sequence[str]) -> List[Tuple[float, str, MapPage]]:
    """The pages naming the place (by a label or its TIPLOC code), and the pages next to the place's own pages (its
    sidings are often over the page: 'Go to Cambridge Sidings'), surest first."""
    from .pdfmap import page_rank
    ranked: List[Tuple[float, str, MapPage]] = []
    for n, pages in maps.items():
        index = [overview(p) for p in pages]
        ranks = [9 if index[i] else page_rank(p, place, locs) for i, p in enumerate(pages)]
        for i, (p, r) in enumerate(zip(pages, ranks)):
            if r < 9:
                ranked.append((r, n, p))
            elif not index[i] and any(0 <= j < len(pages) and ranks[j] <= 1 and len(p.tracks) >= 4
                                      for j in (i - 1, i + 1)):
                ranked.append((1.5, n, p))
    ranked.sort(key=lambda x: (x[0], x[1], x[2].index))
    return ranked


def _labelled(maps: Dict[str, List[MapPage]], labels, have, place: str = "") -> List[Tuple[float, str, MapPage]]:
    """The pages (not in `have`) writing one of a place's Map names labels exactly, as words (`labels`), for a place
    no page names: Stewarts Lane's BERTHING SIDING No. 1 and No. 2 (Kent 3), on a page naming Stewarts Lane only in
    its lines' names. Ranked after every page that mentions the place. Where several pages write it (DOWN GOODS LOOP),
    those also writing the place's other words, or words starting with them (Coldham Lane Down Goods Loop: Anglia's
    Cambridge Sidings page, 'Coldhams Lane'), when any do."""
    from .scene import _words
    want = {tuple(w) for w in labels}
    out: List[Tuple[float, str, MapPage]] = []
    for n, pages in maps.items():
        for p in pages:
            if (n, p.index) in have or len(p.tracks) < 4 or overview(p):
                continue
            if any(tuple(_words(lb.text)) in want for lb in p.labels):
                out.append((3.0, n, p))
    rest = [w for w in _words(place) if len(w) >= 3 and not any(w in t for t in want)]
    if len(out) > 1 and rest:
        def names_it(p: MapPage) -> bool:
            words = {w for lb in p.labels for w in _words(lb.text)}
            return all(any(v.startswith(w) for v in words) for w in rest)
        out = [c for c in out if names_it(c[2])] or out
    return out


def choose_pages(maps: Dict[str, List[MapPage]], place: str, keys: Sequence[Tuple[str, str]], names: Dict[str, str],
                 locs: Sequence[str], depots: Dict[str, str], limit: int = 40,
                 used: Optional[Mapping[str, Sequence[str]]] = None,
                 near: Optional[Mapping[str, Sequence[Tuple[str, str]]]] = None) -> List[PageChoice]:
    """The pages that may show a place, best first: most of its platforms and roads found, then a page naming the
    place itself, then the surest mention. Pages showing none of them are left out when some page shows any."""
    from .mapnames import map_label
    from .scene import GENERIC, _words
    alias = {k: map_label(k[0], names.get(k[0], k[0]), k[1]) for k in keys}
    own = {k: _words(a) for k, a in alias.items()
           if a and any(w not in GENERIC and not w.isdecimal() for w in _words(a))}
    out = []
    cands = _candidates(maps, place, locs)[:limit]
    if own and not any(r < 2 for r, _n, _p in cands):
        cands += _labelled(maps, own.values(), {(n, p.index) for _r, n, p in cands}, place)
    for i, (r, n, p) in enumerate(cands):
        where = anchor_of(p, place, locs)
        named = where is not None
        if r >= 2 and not named:        # the place only in a line's name ('DOWN BRIGHTON SLOW'): another place's
            written = {tuple(_words(lb.text)) for lb in p.labels}       # page - but for a location whose Map names
            mine = [k for k, w in own.items() if tuple(w) in written]   # label (one with a word of its own) it writes
            got = {k: v for k, v in match_roads(p, mine, names, place, tiplocs=locs, depots=depots, used=used,
                                                map_name=n).items() if k in mine} if mine else {}
            #                             as such: Bedford's EMU Stabling Siding, the next page on
        else:
            got = match_roads(p, keys, names, place, tiplocs=locs, depots=depots, used=used, map_name=n)
        choice = PageChoice(n, p, frozenset(got), len(keys), named, _head(p, where, place))
        out.append((len(got), named, -r, -i, choice))
    out.sort(key=lambda x: x[:4], reverse=True)
    choices = _one_copy(maps, [c for *_k, c in out])
    shown = [c for c in choices if c.found]
    if not shown and near and not any(c.named for c in choices):
        shown = _beside(maps, keys, names, locs, near)    # drawn on no page: marked beside a neighbour
    joined = _joined_choice(shown, place, keys, names, locs, depots, used)
    return ([joined] if joined is not None else []) + (shown or choices[:8])


def _one_copy(maps: Dict[str, List[MapPage]], choices: List[PageChoice]) -> List[PageChoice]:
    """The pages chosen with one copy of each drawing (copies.groups): the one finding most of the place's platforms
    and roads, the place named on it, else the one reading best (copies.quality), in the first copy's place."""
    from .copies import groups, quality
    group = groups(maps)
    if not group:
        return choices
    out: List[PageChoice] = []
    kept: Dict[int, int] = {}                       # group of copies -> its copy's place in `out`
    for c in choices:
        g = group.get((c.map_name, c.page.index))
        j = kept.get(g) if g is not None else None
        if g is None or j is None:
            if g is not None:
                kept[g] = len(out)
            out.append(c)
        elif (len(c.found), c.named) == (len(out[j].found), out[j].named) and (
                quality(c.map_name, c.page) > quality(out[j].map_name, out[j].page)):
            out[j] = c
    return out


def _beside(maps: Dict[str, List[MapPage]], keys: Sequence[Tuple[str, str]], names: Dict[str, str],
            locs: Sequence[str], near: Mapping[str, Sequence[Tuple[str, str]]]) -> List[PageChoice]:
    """For a place no page draws or names: the pages of the places its trains call at either side that mark it
    (offmap.mark) - the surest marks first (between two neighbours drawn, then at the line leaving the page towards
    it), then the page found for most of its neighbours, the commonest neighbour's first."""
    from .offmap import mark, markers
    found: Dict[Tuple[str, int], list] = {}         # page -> [how sure, neighbours finding it, first neighbour, order]
    for loc in locs:
        for k, (n, nm) in enumerate(list(near.get(loc, ()))[:3]):
            for _r, mn, p in _candidates(maps, nm, [n])[:10]:
                key = (mn, p.index)
                if key in found:
                    found[key][1] += 1
                    continue
                got = mark(p, mn, loc, names.get(loc, loc), near.get(loc, ()))
                if got is not None:
                    found[key] = [got[0], 1, k, len(found), mn, p, nm]
    out = []
    for _sure, _votes, _k, _i, mn, p, nm in sorted(found.values(), key=lambda f: (-f[0], -f[1], f[2], f[3]))[:4]:
        roads = markers(p, mn, keys, names, near)
        if roads:
            out.append(PageChoice(mn, p, frozenset(roads), len(keys), False, _head(p, None, nm)))
    return out


JOIN_MOST = 3                           # pages joined into one view at most
JOIN_TRY = 6                            # of the pages showing a place, the best few tried for joining


def _joined_choice(shown: Sequence[PageChoice], place: str, keys: Sequence[Tuple[str, str]], names: Dict[str, str],
                   locs: Sequence[str], depots: Dict[str, str],
                   used: Optional[Mapping[str, Sequence[str]]]) -> Optional[PageChoice]:
    """Where no one page shows every platform and road of the place used, the best page joined with the next pages
    that add some and can be lined up on it (join.offset), when together they show more: one view of the pages
    joined (best first). None when the best page shows them all or nothing can be joined."""
    from .join import join, joined_name, offset
    if not shown or len(shown[0].found) >= len(keys):
        return None
    best = shown[0]
    page, found, parts = best.page, best.found, [(best.map_name, best.page.index)]
    for c in shown[1:JOIN_TRY]:
        if len(parts) >= JOIN_MOST or len(found) >= len(keys):
            break
        if not (c.found - found) or (c.map_name, c.page.index) in parts:
            continue
        shift = offset(page, c.page)
        if shift is None:
            continue
        both = join(page, c.page, shift)
        name = joined_name(parts + [(c.map_name, c.page.index)])
        got = frozenset(match_roads(both, keys, names, place, tiplocs=locs, depots=depots, used=used,
                                    map_name=name))
        if len(got) > len(found):
            page, found, parts = both, got, parts + [(c.map_name, c.page.index)]
    if len(parts) < 2:
        return None
    name = joined_name(parts)
    _keep_join(name, tuple(page_of(n, i) for n, i in parts), page)     # (page_of uses it: not joined again)
    return PageChoice(name, page, found, len(keys), best.named, best.head)


@holding
def best_pages(map_name: str, place: str, xml_path: str, day: int, night: bool = False,
               extra: Optional[Mapping[str, str]] = None,
               extra_keys: Sequence[Tuple[str, str]] = ()) -> List[PageChoice]:
    """The pages that may show a place (in one kept map, or every one: ALL_MAPS), the page showing most of its
    platforms and roads used on the day (or overnight) first."""
    from .pdfmap import stored_maps
    names = stored_maps() if map_name == ALL_MAPS else [map_name]
    if not names:
        raise TrackMapError("No track map has been added yet: drop the route's track diagram PDF on this window "
                            "(or Add PDFs...).")
    xml, locs, found = _place_of(xml_path, place, day, night, extra)
    keys = sorted({(s.loc, s.plat) for s in found} | {k for k in extra_keys if k[0] in locs})
    lnames = _names_of(xml, locs, extra)
    return choose_pages({n: load_map(n) for n in names}, place, keys, lnames, locs, depot_locations(lnames),
                        used=roads_used(xml, locs) if xml is not None else None,
                        near=neighbours(xml, locs) if xml is not None else None)


def clock_day(t: int) -> str:
    """The time the map or route is at: '05:34', and '01:10 +1' once it has run on past midnight (IMP-17), so the
    small hours of the next day are not taken for those of the day shown."""
    return clock(t) + (" +1" if t >= DAY_SECONDS else "")


def describe(s: Stand, names: Optional[Dict[str, str]] = None) -> str:
    """A unit's stand in words, for the details beside the map."""
    name = (names or {}).get(s.loc, s.loc)
    kind = "road" if re.search(r"sid|sdg|road|\brd\b|shed|yard|depot|c\.?h\.?s|c\.?s\.?d|loop", name, re.I) else \
        "platform"
    where = name + (f" {kind} {s.plat}" if s.plat else "")
    if s.leaves_from:
        where += f" (leaves from {s.leaves_from})"
    came = f"arrived as {s.arrived_as}" if s.arrived_as else "there from the start of the day"
    goes = f"leaves as {s.leaves_as}" if s.leaves_as else "still there at the end of the day"
    with_ = (" with " + " + ".join(u for u in s.formation if u not in (s.unit, s.was))
             if len(s.formation) > 1 else "")
    was = f" (arrived on diagram {s.was})" if s.was else ""
    return (f"{s.fleet} {s.unit}{was}{with_}: {where}, {clock(s.start)}-{clock(s.end)}; {came}, {goes}")


# --------------------------------------------------------------------------- how much of a timetable the maps show
@dataclass
class Cover:
    place: str
    stands: int                         # unit stands at the place on the day
    roads: int                          # its platforms and roads used
    placed: int                         # of those, found on the best page
    map_name: str = ""
    page: str = ""                      # that page's title
    missing: List[str] = field(default_factory=list)       # not on that page ('Cambridge Carriage Sidings (on
    elsewhere: int = 0                  # Page 47)' when another page shows it); of those, how many another page shows


def _places(locations: Dict[str, str], used: Sequence[str]) -> Dict[str, List[str]]:
    """The places units stand at, each with its locations: a siding named after a station ('Brighton Wall Siding',
    '3Bdgs Down Thameslink Sdgs') is part of that station's place, even when no unit stands at the station itself;
    the sides of a station ('London Victoria (C)') are one place. Junctions and signals are left out."""
    from .occupancy import parent_of, whole_place
    out: Dict[str, List[str]] = {}
    whole: Dict[str, str] = {}
    for tip in used:
        name = locations.get(tip, tip)
        if re.search(r"\bsig(?:nal)?\b", name, re.I):
            continue                                # a signal
        head = parent_of(locations, name)
        if head not in whole:
            whole[head] = whole_place(locations, head)
        out.setdefault(whole[head], []).append(tip)
    return out


@holding
def coverage(xml_path: str, day: int, map_name: str = ALL_MAPS, progress=None) -> List[Cover]:
    """For every place units stand at between trains on `day` (calls on the way are not counted), the kept map page
    that shows most of its platforms and roads, and which of them it does not show (busiest places first)."""
    from .pdfmap import stored_maps
    if not os.path.isfile(xml_path):
        from rstools.fsutil import no_file
        raise TrackMapError(no_file(xml_path))
    xml = _read_xml(xml_path)
    maps = {n: load_map(n) for n in (stored_maps() if map_name == ALL_MAPS else [map_name])}
    if not maps:
        raise TrackMapError("No track map has been added yet: drop the route's track diagram PDF on this window "
                            "(or Add PDFs...).")
    found = [s for s in stands(xml, list(xml.locations), day) if not s.passing]    # standing between trains
    used = sorted({s.loc for s in found})
    places = _places(xml.locations, used)
    depots = depot_locations({t: xml.locations.get(t, t) for t in used})
    near = neighbours(xml, used)
    rows: List[Cover] = []
    for i, (place, tips) in enumerate(sorted(places.items())):
        if progress:
            progress(i / max(len(places), 1))
        mine = [s for s in found if s.loc in tips]
        keys = sorted({(s.loc, s.plat) for s in mine})
        names = {t: xml.locations.get(t, t) for t in tips}
        picks = choose_pages(maps, place, keys, names, tips, {t: g for t, g in depots.items() if t in tips},
                             used=roads_used(xml, tips), near=near)
        best = picks[0] if picks and picks[0].found else None
        got = best.found if best else frozenset()
        named = best or next((c for c in picks[:1] if c.named), None)
        if named is not None:                   # no platform in the XML, at a station whose platforms the page
            got = got | {k for k in keys if not k[1] and k not in got and     # draws: on the one its train runs
                         chosen_by_direction(named.page, place, k[0], names.get(k[0], k[0]))}  # in on (build)
            if got and best is None:
                best = named
        missing, other = [], 0
        for k in keys:
            if k in got:
                continue
            text = f"{names.get(k[0], k[0])}{' ' + k[1] if k[1] else ''}"
            there = next((c for c in picks if k in c.found), None)
            if there is not None:                   # listed beside the map with that page, a click away
                text += f" (on {there.name}" + (f", {there.book}" if best is None or there.book != best.book else "")
                text += ")"
                other += 1
            missing.append(text)
        rows.append(Cover(place, len(mine), len(keys), len(got), best.book if best else "",
                          (best.page.title or f"Page {best.page.index + 1}") if best else "", missing, other))
    rows.sort(key=lambda c: (-c.stands, c.place))
    return rows


def save_coverage(rows: Sequence[Cover], folder: str = "", day: int = 0, name: str = "") -> str:
    """The coverage list as a workbook in the output folder (never over an existing file); its path."""
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from rstools.fsutil import clean_cell, output_folder, save_output, unique_stem
    from rstools.xlsave import save_workbook
    out = output_folder(folder)
    path = os.path.join(out, unique_stem(out, name or f"Track map coverage – {DAY_NAMES[day]}") + ".xlsx")
    wb = Workbook()
    ws = wb.active
    ws.title = "Coverage"
    head = ["Place", "Unit stands", "Platforms / roads", "On the map", "Track map", "Page", "On other pages",
            "Not on this page"]
    ws.append(head)
    for c in ws[1]:
        c.font = Font(bold=True)
    for r in rows:
        ws.append([clean_cell(v) for v in (r.place, r.stands, r.roads, r.placed, r.map_name, r.page, r.elsewhere,
                                           ", ".join(r.missing))])
    for col, width in zip("ABCDEFGH", (30, 12, 16, 12, 34, 22, 14, 80)):
        ws.column_dimensions[col].width = width
    ws.freeze_panes = "A2"
    from rstools import made
    made.add(wb)
    save_output(lambda: save_workbook(wb, path), path, TrackMapError)
    return path


FAILED_FILE = "refresh_failed.json"      # kept maps whose PDF could not be read again, by the PDF's size and time


def _pdf_stamp(src: str) -> List[float]:
    st = os.stat(src)
    return [st.st_mtime, st.st_size]


def _failed() -> dict:
    from rstools.fsutil import read_json
    from .pdfmap import store_dir
    try:
        data = read_json(os.path.join(store_dir(), FAILED_FILE))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def can_refresh() -> List[Tuple[str, str]]:
    """The kept maps an older version read whose PDF is still where it was, and has not already failed to be read
    again unchanged: (name, PDF)."""
    from .pdfmap import outdated_maps
    failed = _failed()
    out = []
    for name, src in outdated_maps():
        try:
            if src and os.path.isfile(src) and failed.get(name) != [src, *_pdf_stamp(src)]:
                out.append((name, src))
        except OSError:
            continue
    return out


def regenerate_maps(progress: Callable[[float, str], None] = lambda f, m: None,
                    stop: Optional[Callable[[], bool]] = None) -> Tuple[List[str], List[str], List[str]]:
    """Read every kept track map again from its PDF (after an update, or when a map looks wrong), with
    progress(fraction, message) as it goes; the app's stored reads of XMLs are cleared too, so everything is read
    afresh. Returns (the maps read again, those whose PDF is no longer where it was - drop it again, those whose
    PDF could not be read; each in the error log). Once stop() is true no more maps are started: those being read
    are finished, and the rest are kept as they were (in none of the three lists)."""
    from rstools import errorlog, filecache
    from .pdfmap import map_source, stored_maps
    todo: List[Tuple[str, str]] = []
    missing: List[str] = []
    for name in stored_maps():
        try:
            _fmt, src = map_source(name)
        except TrackMapError:
            src = ""
        if src and os.path.isfile(src):
            todo.append((name, src))
        else:
            missing.append(name)
    done: List[str] = []
    failed: List[str] = []
    with _ADD_LOCK:
        for name, src, got in _read_books(todo, progress, stop):
            if got is None:                                     # not started: stopped
                continue
            if isinstance(got, str):
                done.append(got)                                # (kept under its own name, whatever its PDF's)
            else:
                errorlog.write(f"Track map '{name}' could not be read again from {src}: {got}")
                failed.append(name)
    filecache.clear()
    _CACHE.clear()
    progress(1.0, "Done")
    return done, missing, failed


BOOKS_EACH = 4                           # threads for each book read again side by side (their helpers shared:
#                                          pdfmap._readers; 16 threads: 4 books at once, 4 helpers each)


def _read_books(todo: Sequence[Tuple[str, str]], progress: Callable[[float, str], None],
                stop: Optional[Callable[[], bool]] = None) -> List[Tuple[str, str, object]]:
    """Read each (map name, PDF) again, a few books at once, with progress(fraction, message) over them all:
    (name, PDF, the map's name as kept - or the error that stopped it) for each, in order. A book not yet started
    when stop() is true is not read (None): one under way is always finished, so no map is left half read."""
    from concurrent.futures import ThreadPoolExecutor
    from .pdfmap import import_map
    if not todo:
        return []
    parts = [0.0] * len(todo)
    lock = threading.Lock()

    def one(k: int) -> object:
        name, src = todo[k]
        if stop is not None and stop():
            return None

        def part(f: float) -> None:
            with lock:
                parts[k] = f
                ready, busy = sum(1 for x in parts if x >= 1), sum(1 for x in parts if 0 < x < 1)
                progress(sum(parts) / len(todo), f"Reading {len(todo)} track maps again ({ready} done, {busy} under "
                         "way)..." if len(todo) > 1 else f"Reading {name} again...")
        part(0.0)
        try:
            return import_map(src, progress=part, name=name)
        except (TrackMapError, OSError) as exc:
            return exc
        finally:
            part(1.0)
    from rstools import cores
    with ThreadPoolExecutor(max_workers=cores.helpers(len(todo), most=max(1, cores.threads() // BOOKS_EACH))) as pool:
        got = list(pool.map(one, range(len(todo))))
    return [(n, src, g) for (n, src), g in zip(todo, got)]


def refresh_outdated(names: Optional[Iterable[str]] = None,
                     progress: Callable[[float, str], None] = lambda f, m: None,
                     stop: Optional[Callable[[], bool]] = None) -> Tuple[List[str], List[str]]:
    """Read again the kept maps an older version read (it missed track on some pages), from their PDF where it still
    is: (the maps read again, those whose PDF must be dropped again). names: only these maps. A map whose PDF cannot
    be read is remembered and not tried again until its PDF changes; the others are still read."""
    from rstools import errorlog
    from rstools.fsutil import write_json
    from .pdfmap import outdated_maps, store_dir
    wanted = None if names is None else set(names)
    retry = {n for n, _s in can_refresh()}
    failed = _failed()
    before = dict(failed)
    done: List[str] = []
    outdated = outdated_maps()
    todo = [(n, s) for n, s in outdated if (wanted is None or n in wanted) and n in retry]
    left = [n for n, _s in outdated if (n, _s) not in todo and (wanted is None or n in wanted)]
    with _ADD_LOCK:
        for name, src, got in _read_books(todo, progress, stop):
            if got is None:                                     # not started (stopped): still to be read again
                continue
            if got == name:
                done.append(name)
                failed.pop(name, None)
                continue
            if not isinstance(got, str):
                errorlog.write(f"Track map '{name}' could not be read again from {src}: {got}")
                try:
                    failed[name] = [src, *_pdf_stamp(src)]
                except OSError:
                    pass
            left.append(name)
    if failed != before:
        write_json(os.path.join(store_dir(), FAILED_FILE), failed)
    return done, left


_ADD_LOCK = threading.Lock()             # one PDF read at a time (two drops must not lose each other's lengths)


def add_pdf(path: str) -> str:
    """Add a dropped or chosen PDF: a Timetable Planning Rules PDF gives its platform and siding lengths, any other is
    read as a track diagram. What was added, in words."""
    with _ADD_LOCK:
        return _add_pdf(path)


def _add_pdf(path: str) -> str:
    from rstools.isolate import run
    from .lengths import import_tpr, is_tpr
    from .pdfmap import import_map
    name = os.path.basename(path)
    if not path.lower().endswith(".pdf"):
        raise TrackMapError(f"'{name}' is not a PDF.")
    from rstools import limits
    try:
        limits.check_pdf(path)                       # before PDFium opens it to see what it is
    except OSError as exc:
        raise TrackMapError(sentence(exc))
    try:
        tpr = bool(run(is_tpr, path, name=name))
    except Exception as exc:                         # unreadable: import_map says why
        from rstools import errorlog
        errorlog.note_once(f"Track map: '{name}' could not be checked for TPR lengths", exc)
        tpr = False
    if tpr:
        from rstools.naming import plural
        return f"{name}: platform and siding lengths for {plural(import_tpr(path), 'station')}"
    return f"{name}: track map '{import_map(path)}'"
