"""Which GTR operator works a train or unit - Southern, Gatwick Express, Thameslink or Great Northern - and each one's
colour, for the track map view and the Live View's route pane. Worked out from the unit type first (700 Thameslink,
717 Great Northern, 387/2 Gatwick Express, 377 / 171 Southern ...), then the diagram's depot (Brighton, Selhurst,
Stewarts Lane: Southern; Three Bridges: Thameslink; Hornsey: Great Northern), then the fleet data's operator code."""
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


def _by_fleet(fleet: str) -> Optional[str]:
    words = (fleet or "").strip().upper().split()
    f = words[-1] if words else ""                  # '3 377Q' (a count first) -> '377Q'
    best = max((k for k in _FLEETS if f.startswith(k)), key=len, default="")
    return _FLEETS.get(best)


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
