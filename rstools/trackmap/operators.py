"""Which GTR operator works a train or unit - Southern, Gatwick Express, Thameslink or Great Northern - and each one's
colour, for the track map view and the Live View's route pane. Worked out from the unit type first (700 Thameslink,
717 Great Northern, 387/2 Gatwick Express, 377 / 171 Southern ...), then the diagram's depot (Brighton, Selhurst,
Stewarts Lane: Southern; Three Bridges: Thameslink; Hornsey: Great Northern), then the fleet data's operator code.
The unit type's brand is the fleet data's GTR Brand column (Settings > Fleet data, so a new unit type needs no new
release; IMP-31), else the built-in table below (which also has types not in the fleet data, e.g. 365 and 455)."""
from __future__ import annotations

from typing import Dict, Iterable, Optional, Tuple

SOUTHERN, GATWICK, THAMESLINK, GREAT_NORTHERN = "Southern", "Gatwick Express", "Thameslink", "Great Northern"
COLOURS: Dict[str, str] = {SOUTHERN: "#3A8A2E", GATWICK: "#C8102E", THAMESLINK: "#C4167E", GREAT_NORTHERN: "#2E2A7C"}
ORDER = (SOUTHERN, GATWICK, THAMESLINK, GREAT_NORTHERN)

# unit type (as the XML and fleet data write it) -> operator; the longest matching start wins ('387/2' over '387')
_FLEETS = {"700": THAMESLINK, "717": GREAT_NORTHERN, "365": GREAT_NORTHERN, "313/0": GREAT_NORTHERN,
           "313/1": GREAT_NORTHERN, "313/2": SOUTHERN, "387/2": GATWICK, "377": SOUTHERN, "171": SOUTHERN,
           "455": SOUTHERN}
_DEPOTS = {"BI": SOUTHERN, "SU": SOUTHERN, "SL": SOUTHERN, "TB": THAMESLINK, "HE": GREAT_NORTHERN}


def _longest(fleet: str, table: Dict[str, str]) -> Optional[str]:
    """The brand of the longest key `fleet`'s type starts with ('387/2' over '387'); a count first is skipped
    ('3 377Q' -> '377Q')."""
    words = (fleet or "").strip().upper().split()
    f = words[-1] if words else ""
    best = max((k for k in table if f.startswith(k)), key=len, default="")
    return table.get(best) if best else None


def _builtin_fleet(fleet: str) -> Optional[str]:
    return _longest(fleet, _FLEETS)


_LISTED: Dict[str, object] = {"at": None, "table": None, "brands": {}}
RECHECK = 2.0                                       # seconds between looks at the fleet data (drawing asks often)


def _listed_brands() -> Dict[str, str]:
    """The fleet data's GTR Brand column: unit type (its last word, upper case) -> brand, for known brands only.
    Kept between calls: the fleet file is looked at again at most every RECHECK seconds (an edit in Settings shows
    at once after that), and the brands worked out again only when the file has changed."""
    import time
    now = time.monotonic()
    at = _LISTED["at"]
    if isinstance(at, float) and now - at < RECHECK:
        return _LISTED["brands"]                    # type: ignore[return-value]
    _LISTED["at"] = now
    try:
        from rstools.statspack.fleet import FleetTable
        table = FleetTable.load()
    except Exception as exc:                        # the fleet data is a help only
        from rstools import errorlog
        errorlog.note_once("Track map operator: the fleet data could not be read", exc)
        _LISTED.update(table=None, brands={})
        return {}
    if table is not _LISTED["table"]:               # FleetTable.load gives the same table while the file is unchanged
        names = {b.casefold(): b for b in ORDER}
        _LISTED.update(table=table, brands={
            cls.strip().upper().split()[-1]: names[b.strip().casefold()]
            for cls, b in table.brands().items() if cls.strip() and b.strip().casefold() in names})
    return _LISTED["brands"]                        # type: ignore[return-value]


def _by_fleet(fleet: str) -> Optional[str]:
    return _longest(fleet, _listed_brands()) or _builtin_fleet(fleet)


def _by_depot(unit: str) -> Optional[str]:
    head = "".join(ch for ch in (unit or "").upper()[:2] if ch.isalpha())
    return _DEPOTS.get(head) if len(head) == 2 else None


def _by_code(code: str, headcode: str) -> Optional[str]:
    code = (code or "").upper()
    if code == "SNGX":
        return SOUTHERN
    if code == "TLGN":                              # Thameslink trains run as class 9 headcodes; Great Northern not
        return THAMESLINK if (headcode or "")[:1] == "9" else GREAT_NORTHERN
    return None


def _fleet_code(fleet: str) -> str:
    try:
        from rstools.statspack.fleet import FleetTable
        return FleetTable.load().operator((fleet or "").strip())
    except Exception as exc:                        # the fleet data is a help only
        from rstools import errorlog
        errorlog.note_once("Track map operator: the fleet data could not be read", exc)
        return ""


def operator_of(fleet: str = "", unit: str = "", headcode: str = "") -> Optional[str]:
    """The GTR operator of a unit (its type, its diagram such as 'BI19', the train it works), else None."""
    op = _by_fleet(fleet)
    if op is None:
        op = _by_depot(unit)
    if op == SOUTHERN and _by_fleet(fleet) is None and (headcode or "")[:1] == "9":
        op = GATWICK                                # Southern's class 9 trains are Gatwick Express
    if op is None:
        op = _by_code(_fleet_code(fleet), headcode)
    return op


def route_operator(fleets: Iterable[str], units: Iterable[str], headcode: str) -> Optional[str]:
    """The operator of a train (route.Route's units and fleets): the first unit that tells."""
    fl, un = list(fleets), list(units)
    for i in range(max(len(fl), len(un), 1)):
        op = operator_of(fl[i] if i < len(fl) else (fl[0] if fl else ""), un[i] if i < len(un) else "", headcode)
        if op:
            return op
    return None


def colour(op: Optional[str], default: str) -> str:
    return COLOURS.get(op or "", default)


def shades(op: Optional[str], default: Tuple[str, str]) -> Tuple[str, str]:
    """The operator's colour and a lighter one (the units of one train drawn alternately)."""
    if op not in COLOURS:
        return default
    base = COLOURS[op]
    r, g, b = (int(base[i:i + 2], 16) for i in (1, 3, 5))
    light = tuple(round(v + (255 - v) * 0.35) for v in (r, g, b))
    return base, "#%02X%02X%02X" % light


# other operators' trains (from their own files): a colour each, none of GTR's own, the same for a code every time
OTHER_COLOURS = ("#E07B00", "#0B7A8A", "#7A4E2D", "#5A6E00", "#6A3FB5", "#B8860B", "#00897B", "#A0522D")
OTHER_GREY = "#8A8A8A"                              # every other operator, while operator colours are not shown


def other_colour(code: str) -> str:
    """The colour of another operator's trains, by its code ('XC', 'SE', a file name): the same on every PC and in
    every run (a sum of the letters, not Python's hash, which changes between runs)."""
    key = (code or "").strip().upper()
    return OTHER_COLOURS[sum((i + 1) * ord(ch) for i, ch in enumerate(key)) % len(OTHER_COLOURS)]


def other_colours(codes: Iterable[str]) -> Dict[str, str]:
    """A colour for each of the operators loaded: other_colour, but two codes that would share one get the next
    free colour (in the order given), while there are colours left."""
    out: Dict[str, str] = {}
    for code in codes:
        want = other_colour(code)
        if want in out.values():
            free = [c for c in OTHER_COLOURS if c not in out.values()]
            if free:
                start = OTHER_COLOURS.index(want)
                want = min(free, key=lambda c: (OTHER_COLOURS.index(c) - start) % len(OTHER_COLOURS))
        out[code] = want
    return out
