"""Trim the kept track maps to the pages a timetable uses, to save space and time: the pages drawing or naming a place
the XML's trains (and the VPT's) call at on any day, the pages the page search finds for each place they stand at,
pages with a track picked by hand, and the next page each way (a train runs off the page's edge there). Of pages two
books draw the same, only the copy finding most of the places' platforms and roads is kept. Every page comes back by
reading the PDFs again (untrim_all)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from .pdfmap import MapPage, TrackMapError, kept_pages, load_map, stored_maps



@dataclass
class TrimPlan:
    """The pages to keep of each kept map (indexes), and of how many."""
    keep: Dict[str, Set[int]] = field(default_factory=dict)
    total: Dict[str, int] = field(default_factory=dict)
    copies: int = 0                     # duplicate pages dropped for a better copy

    @property
    def kept(self) -> int:
        return sum(len(v) for v in self.keep.values())

    @property
    def pages(self) -> int:
        return sum(self.total.values())


def _texts_of(p: MapPage) -> Tuple[set, set]:
    """A page's own names (not a panel's) and its headings, as compared (pdfmap.norm_place)."""
    from .pdfmap import norm_place
    texts = {t for t, panel in zip(p.texts, p.panels) if not panel}
    heads = {norm_place(h) for h in p.headings}
    return texts, heads


def _names_page(p: MapPage, codes: Sequence[str], variants: Sequence[str], texts: set, heads: set) -> bool:
    """The page shows the place: its TIPLOC code, a heading of it, or a label naming it (pdfmap.page_rank < 2)."""
    if any(c in p.codes for c in codes):
        return True
    if any(h == v or h.startswith(v + " ") for h in heads for v in variants):
        return True
    return any(v in texts for v in variants)


def called_at(xml_path: str, vpt_paths: Sequence[str] = ()) -> Dict[str, str]:
    """TIPLOC -> name of every place the XML's trains, and the VPT's (the operator's own running lines), call at or
    pass on any day."""
    from .engine import _read_xml
    xml = _read_xml(xml_path)
    names = {c.loc: xml.locations.get(c.loc, c.loc) for tr in xml.trains.values() for c in tr.calls}
    if vpt_paths:
        from .otherops import routes_on
        for day in range(7):
            for r in routes_on(vpt_paths, day):
                for pt in r.points:
                    names.setdefault(pt.loc, pt.name)
    return names


def plan_trim(xml_path: str, vpt_paths: Sequence[str] = (),
              progress: Optional[Callable[[float, str], None]] = None,
              stop: Optional[Callable[[], bool]] = None) -> TrimPlan:
    """Which pages of the kept maps the XML's (and VPT's) trains use (see the module's note). It only reads: once
    stop() is true it ends at its next step with TrimStopped, and nothing has changed."""
    from .engine import _places, _read_xml, choose_pages, depot_locations, roads_used, stands
    from .join import parts_of
    from .mapnames import hand_pages
    from .pdfmap import name_codes, place_variants
    told = progress or (lambda _f, _m: None)

    def say(fraction: float, message: str) -> None:
        if stop is not None and stop():
            raise TrimStopped()
        told(fraction, message)
    names = stored_maps()
    if not names:
        raise TrackMapError("No track map has been added yet.")
    maps = {n: load_map(n) for n in names}
    say(0.05, "Finding the locations the trains call at...")
    calls = called_at(xml_path, vpt_paths)
    wanted = [(t, [t] + name_codes(nm), place_variants(nm)) for t, nm in calls.items()]
    use: Set[Tuple[str, int]] = set()
    for k, (n, pages) in enumerate(maps.items()):
        say(0.1 + 0.4 * k / len(maps), f"Looking through {n}...")
        for p in pages:
            texts, heads = _texts_of(p)
            if len(p.tracks) >= 4 and any(_names_page(p, codes, var, texts, heads) for _t, codes, var in wanted):
                use.add((n, p.index))
    say(0.5, "Finding the pages each location is shown on...")
    xml = _read_xml(xml_path)
    found = [s for day in range(7) for s in stands(xml, list(xml.locations), day) if not s.passing]
    used = sorted({s.loc for s in found})
    places = _places(xml.locations, used)
    depots = depot_locations({t: xml.locations.get(t, t) for t in used})
    finds: Dict[Tuple[str, int], int] = {}          # page -> the platforms and roads found there, all places
    for i, (place, tips) in enumerate(sorted(places.items())):
        say(0.5 + 0.4 * i / max(len(places), 1), f"Finding the pages for {place}...")
        keys = sorted({(s.loc, s.plat) for s in found if s.loc in tips})
        lnames = {t: xml.locations.get(t, t) for t in tips}
        for c in choose_pages(maps, place, keys, lnames, tips, {t: g for t, g in depots.items() if t in tips},
                              used=roads_used(xml, tips)):
            for part in (parts_of(c.map_name) or [(c.map_name, c.page.index)]):
                if c.found:
                    use.add(part)
                    finds[part] = max(finds.get(part, 0), len(c.found))
    for mn, idx in hand_pages():                    # a track picked by hand: its page kept
        if mn in maps:
            use.add((mn, idx))
    near = set()
    for n, pages in maps.items():                   # the next page each way: trains run off the edge there
        order = [p.index for p in pages]
        for j, i in enumerate(order):
            if (n, i) in use:
                near |= {(n, order[x]) for x in (j - 1, j + 1) if 0 <= x < len(order) and len(pages[x].tracks) >= 4}
    use |= near
    plan = TrimPlan()
    plan.copies = _drop_copies(maps, use, finds)
    for n, pages in maps.items():
        plan.keep[n] = {i for m, i in use if m == n}
        plan.total[n] = len(pages)
    say(1.0, "")
    return plan


def _drop_copies(maps: Dict[str, List[MapPage]], use: Set[Tuple[str, int]], finds: Dict[Tuple[str, int], int]) -> int:
    """Of pages in use drawn the same (copies.groups: Kent 56-77 are Sussex 96-106; Kent 4 is in its book twice; the
    East Midlands book's track-circuit copies), keep the copy finding most of the places' platforms and roads, else
    the one reading best (copies.quality); drop the rest from `use`. How many were dropped."""
    from .copies import groups, quality
    found: Dict[int, List[Tuple[str, MapPage]]] = {}
    for (n, idx), g in groups(maps).items():
        if (n, idx) in use:
            found.setdefault(g, []).append((n, next(p for p in maps[n] if p.index == idx)))
    dropped = 0
    for copies in found.values():
        if len(copies) < 2:
            continue
        best = max(copies, key=lambda c: (finds.get((c[0], c[1].index), 0), quality(c[0], c[1]), c[0]))
        for n, p in copies:
            if (n, p.index) != (best[0], best[1].index):
                use.discard((n, p.index))
                dropped += 1
    return dropped


def apply_trim(plan: TrimPlan) -> List[str]:
    """Trim each kept map to its pages in the plan (a map none of whose pages are used is left as it is): one line
    per map trimmed."""
    from .pdfmap import plural_pages, trim_map
    out = []
    for n, keep in plan.keep.items():
        if not keep or len(keep) >= plan.total.get(n, 0):
            continue
        kept, dropped = trim_map(n, keep)
        out.append(f"{n}: {plural_pages(kept)} kept, {dropped} dropped")
    return out


class TrimStopped(Exception):
    """plan_trim was stopped (nothing was changed)."""


def trimmed_maps() -> List[str]:
    return [n for n in stored_maps() if kept_pages(n) is not None]


def untrim_all(progress: Optional[Callable[[float, str], None]] = None,
               stop: Optional[Callable[[], bool]] = None) -> Tuple[List[str], List[str]]:
    """Bring back every page of the trimmed maps by reading their PDFs again: (maps done, problems). Once stop() is
    true no more maps are started (the one being read is finished)."""
    from .pdfmap import untrim_map
    done, problems = [], []
    maps = trimmed_maps()
    for i, n in enumerate(maps):
        if stop is not None and stop():
            break
        if progress:
            progress(i / max(len(maps), 1), f"Reading {n} again...")
        try:
            done.append(untrim_map(n))
        except TrackMapError as exc:
            problems.append(str(exc))
    return done, problems
