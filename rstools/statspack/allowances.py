"""The unit diagrams' attach, detach and change-ends times checked against the crew diagram compendium's allowances
(rstools.crew.compendium: 'attach_detach' and 'prep' lists, read into the data folder by the planner). A unit's
time at a place is from its train in arriving to its train out leaving. Change ends is a reversal: the train out's
next calling point is the train in's last one. Prep and dispose are crew work, in the crew prints, not the unit
diagrams."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple, cast

ATTACHES = {"ATTACH", "ATTTT"}
DETACHES = {"DETACH", "DETTT"}
REVERSAL_MAX = 60 * 60          # longer at a place than this is not a quick turn round


@dataclass
class Short:
    days: Tuple[int, ...]
    diagram: str
    fleet: str
    place: str
    what: str                   # 'Attach', 'Detach', 'Change ends'
    train_in: str
    arrives: int
    train_out: str
    departs: int
    secs: int                   # the time it has
    allowed: int                # the allowance, minutes
    cars: int = 0               # change ends: the train's cars


def _int(text: str) -> Optional[int]:
    try:
        return int(str(text).strip())
    except ValueError:
        return None


def allowances(lists: Dict[str, List[Dict[str, str]]]):
    """(attach or detach: (traction, passenger?) -> minutes, change ends: traction -> [(cars, minutes)])."""
    joins: Dict[Tuple[str, bool], int] = {}
    for r in lists.get("attach_detach", []):
        t = r.get("Traction", "").strip()
        for col, passenger in (("Passenger", True), ("Empty", False)):
            n = _int(r.get(col, ""))
            if t and n is not None:
                joins[(t, passenger)] = n
    ends: Dict[str, List[Tuple[int, int]]] = defaultdict(list)
    for r in lists.get("prep", []):
        cars, n = _int(r.get("Cars", "")), _int(r.get("Change ends", ""))
        if r.get("Traction", "").strip() and cars and n is not None:
            ends[r["Traction"].strip()].append((cars, n))
    return joins, {t: sorted(v) for t, v in ends.items()}


def known() -> bool:
    """Whether a compendium's allowances have been read on this PC (without them the report says nothing)."""
    from rstools.crew import compendium
    joins, ends = allowances(compendium.load())
    return bool(joins or ends)


def _passenger(headcode: str) -> bool:
    return headcode[:1] in ("1", "2", "9")


def check(xml_path: str, days: Sequence[int], lists: Dict[str, List[Dict[str, str]]],
          cars_of: Callable[[str], Optional[int]], wanted: Callable[[str, str], bool] = lambda key, fleet: True,
          ) -> List[Short]:
    """Every attach, detach and change of ends in the XML's unit diagrams on `days` shorter than its allowance.
    `cars_of(fleet)`: a unit's cars; `wanted(diagram key, fleet)`: the diagrams to check."""
    from rstools import attune_xml, coupling
    from rstools.days import days_of_mask
    joins, ends = allowances(lists)
    if not joins and not ends:
        return []
    calls: Dict[str, Tuple[str, str]] = {}           # train key -> (its first call after leaving, last before arriving)
    diagrams: List[attune_xml.RawDiagram] = []
    for kind, rec in attune_xml.records(xml_path):
        if kind == "train":
            legs = rec.legs                                                  # type: ignore[attr-defined]
            if legs:
                calls[rec.attrib.get("trainKey", "")] = (legs[0].get("dest", ""),   # type: ignore[attr-defined]
                                                         legs[-1].get("origin", ""))
        elif kind == "diagram":
            diagrams.append(cast(attune_xml.RawDiagram, rec))
    found: Dict[Tuple, Set[int]] = defaultdict(set)
    want = set(days)
    # (17 Dec 2026) the units that really run together on a coupled train: Attune lists a date split's alternates
    ranges = coupling.day_ranges(diagrams, days_of=lambda r: days_of_mask(r.days_mask))
    for raw in diagrams:
        on = sorted(set(days_of_mask(raw.days_mask)) & want)
        key = attune_xml.diagram_key(raw.depot, raw.number)
        if not on or not wanted(key, raw.fleet):
            continue
        traction = raw.fleet.split("/")[0].strip()
        acts: Dict[int, Set[str]] = defaultdict(set)
        for (_loc, _t, codes_here), after in zip(raw.stops, raw.stop_after):
            acts[after] |= set(codes_here)
        for i in range(1, len(raw.moves)):
            a, b = raw.moves[i - 1], raw.moves[i]
            if a.dest != b.origin or a.arr is None or b.dep is None or not a.dest:
                continue
            secs = (b.dep - a.arr) % 86400
            ids = acts.get(i, set())
            checks: List[Tuple[str, int, int]] = []
            passenger = _passenger(a.train) or _passenger(b.train)
            for what, codes in (("Attach", ATTACHES), ("Detach", DETACHES)):
                n = joins.get((traction, passenger))
                if ids & codes and n is not None:
                    checks.append((what, n, 0))
            if not checks and secs < REVERSAL_MAX:
                came, goes = calls.get(a.key), calls.get(b.key)
                if came and goes and came[1] and came[1] == goes[0] and traction in ends:
                    units = max(len(coupling.together(b.coupled, d, key, b.train, ranges)) for d in on)
                    cars = (cars_of(raw.fleet) or 0) * max(1, units)        # (coupled: itself included)
                    fits = [n for c, n in ends[traction] if c >= cars] or [ends[traction][-1][1]]
                    checks.append(("Change ends", fits[0], cars))
            for what, n, cars in checks:
                if secs < n * 60:
                    found[(key, raw.fleet, a.dest, what, a.train, a.arr, b.train, b.dep, secs, n, cars)] |= set(on)
    out = [Short(tuple(sorted(d)), k[0], k[1], k[2], k[3], k[4], k[5], k[6], k[7], k[8], k[9], k[10])
           for k, d in found.items()]
    return sorted(out, key=lambda s: (s.days, s.diagram, s.arrives))
