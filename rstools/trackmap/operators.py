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
    """The colour of another operator's trains, by its code ('XC', 'SE', a file name): a known operator's own
    (NATIONAL), else one of OTHER_COLOURS, the same on every PC and in every run (a sum of the letters, not Python's
    hash, which changes between runs)."""
    known = operator_key(code)
    if known in NATIONAL and known not in ("ZZ", NOT_KNOWN):
        return NATIONAL[known][1]
    key = (code or "").strip().upper()
    return OTHER_COLOURS[sum((i + 1) * ord(ch) for i, ch in enumerate(key)) % len(OTHER_COLOURS)]


def other_colours(codes: Iterable[str]) -> Dict[str, str]:
    """A colour for each of the operators loaded: other_colour, but two codes that would share one get the next
    free colour (in the order given), while there are colours left."""
    out: Dict[str, str] = {}
    for code in codes:
        want = other_colour(code)
        if want in out.values() and want in OTHER_COLOURS:
            free = [c for c in OTHER_COLOURS if c not in out.values()]
            if free:
                start = OTHER_COLOURS.index(want)
                want = min(free, key=lambda c: (OTHER_COLOURS.index(c) - start) % len(OTHER_COLOURS))
        out[code] = want
    return out


# ------------------------------------------------------------------------------------------ every operator of Britain
# Network Rail's timetable names each passenger, charter and heritage operator by its two-letter code; freight
# companies and engineering contractors all share 'ZZ', told apart by the TRUST sector of the train's service code
# (rstools.livefeed.servicecodes, from Network Rail's CORPUS Train Service Codes). Each has one key (its code, or a
# name for the 'ZZ' ones), a name as the industry writes it, a colour (its brand's where it has one, kept apart from
# its neighbours in the key) and a group, the key's order.
GTR, PASSENGER, CHARTER, FREIGHT, ENGINEERING, OTHER = (
    "GTR", "Other passenger operators", "Charter and heritage", "Freight", "Network Rail and engineering", "Other")
GROUPS = (GTR, PASSENGER, CHARTER, FREIGHT, ENGINEERING, OTHER)
NOT_KNOWN = "?"                                     # a train whose operator is not known (no timetable matched)

NATIONAL: Dict[str, Tuple[str, str, str]] = {       # key -> (name, colour, group)
    "SN": (SOUTHERN, COLOURS[SOUTHERN], GTR), "GX": (GATWICK, COLOURS[GATWICK], GTR),
    "TL": (THAMESLINK, COLOURS[THAMESLINK], GTR), "GN": (GREAT_NORTHERN, COLOURS[GREAT_NORTHERN], GTR),
    "SE": ("Southeastern", "#00A3E0", PASSENGER), "SW": ("South Western Railway", "#24398C", PASSENGER),
    "GW": ("Great Western Railway", "#0A493E", PASSENGER), "VT": ("Avanti West Coast", "#004354", PASSENGER),
    "GR": ("LNER", "#FF5A5F", PASSENGER), "XC": ("CrossCountry", "#660F21", PASSENGER),
    "EM": ("East Midlands Railway", "#4C2F48", PASSENGER), "LE": ("Greater Anglia", "#D70428", PASSENGER),
    "NT": ("Northern", "#262262", PASSENGER), "TP": ("TransPennine Express", "#00B5AD", PASSENGER),
    "SR": ("ScotRail", "#1E467D", PASSENGER), "AW": ("Transport for Wales", "#FF0000", PASSENGER),
    "CH": ("Chiltern Railways", "#00BFFF", PASSENGER), "LM": ("West Midlands Trains", "#FF8300", PASSENGER),
    "LO": ("London Overground", "#FF9E1B", PASSENGER), "XR": ("Elizabeth line", "#6950A1", PASSENGER),
    "CC": ("c2c", "#B7007C", PASSENGER), "ME": ("Merseyrail", "#FFCB05", PASSENGER),
    "HX": ("Heathrow Express", "#2D6A8E", PASSENGER), "HT": ("Hull Trains", "#DE005C", PASSENGER),
    "GC": ("Grand Central", "#1D1D1B", PASSENGER), "LD": ("Lumo", "#2B6EF2", PASSENGER),
    "LF": ("Grand Union Trains", "#3D7A6E", PASSENGER), "LN": ("Great North Western Railway", "#4A5D23", PASSENGER),
    "GO": ("Go-op", "#6CA644", PASSENGER), "CS": ("Caledonian Sleeper", "#4F7F7F", PASSENGER),
    "ES": ("Eurostar", "#7A8CA5", PASSENGER), "IL": ("Island Line", "#1E88E5", PASSENGER),
    "LT": ("London Underground", "#0019A8", PASSENGER), "TW": ("Tyne and Wear Metro", "#F2B900", PASSENGER),
    "SJ": ("Sheffield Supertram", "#7CB342", PASSENGER),
    "WR": ("West Coast Railways", "#7B1E2B", CHARTER), "LS": ("Locomotive Services", "#6D4C41", CHARTER),
    "TY": ("Vintage Trains", "#8D6E63", CHARTER), "SO": ("RailAdventure", "#00838F", CHARTER),
    "YG": ("Hanson and Hall", "#A1887F", CHARTER), "NY": ("North Yorkshire Moors Railway", "#33691E", CHARTER),
    "SP": ("Swanage Railway", "#5C6BC0", CHARTER), "DBC charters": ("DB Cargo charters", "#AD1457", CHARTER),
    "DB Cargo": ("DB Cargo", "#B71C1C", FREIGHT), "Freightliner": ("Freightliner", "#00703C", FREIGHT),
    "GB Railfreight": ("GB Railfreight", "#E0C000", FREIGHT), "DRS": ("Direct Rail Services", "#0050A0", FREIGHT),
    "Colas": ("Colas Rail", "#D4A000", FREIGHT), "ROG": ("Rail Operations Group", "#5B2C83", FREIGHT),
    "DCR": ("Devon and Cornwall Railways", "#9CCC65", FREIGHT), "Europorte": ("Europorte", "#1565C0", FREIGHT),
    "PX": ("Europhoenix", "#8E24AA", FREIGHT), "MV": ("Varamis Rail", "#00ACC1", FREIGHT),
    "Tarmac": ("Tarmac", "#546E7A", FREIGHT), "Freight": ("Other freight", "#757575", FREIGHT),
    "NR": ("Network Rail", "#E65100", ENGINEERING), "Balfour Beatty": ("Balfour Beatty", "#1B365D", ENGINEERING),
    "Amey": ("Amey", "#558B2F", ENGINEERING), "VolkerRail": ("VolkerRail", "#F06292", ENGINEERING),
    "SB Rail": ("SB Rail", "#8C6D1F", ENGINEERING), "Harsco": ("Harsco Rail", "#9E9D24", ENGINEERING),
    "LC": ("Loram", "#BF360C", ENGINEERING), "Serco": ("Serco", "#00796B", ENGINEERING),
    "Seco": ("Seco Rail", "#880E4F", ENGINEERING), "Engineering": ("Other engineering", "#B8B060", ENGINEERING),
    "ZZ": ("Freight and other (company not known)", "#8A8A8A", OTHER),
    NOT_KNOWN: ("Operator not known", "#9E9E9E", OTHER),
}
_CODE_ALIASES = {"PE": "GB Railfreight", "XH": "DRS", "RG": "Colas", "PO": "DCR", "DC": "DCR",
                 "TC": "Tarmac", "RM": "NR", "FS": "NR", "LR": "NR"}
_SECTORS = {"4": "DBC charters", "5": "DB Cargo", "8": "DB Cargo", "9": "Freightliner", "66": "Freightliner",
            "54": "GB Railfreight", "97": "DRS", "42": "Colas", "7": "ROG", "34": "DCR", "13": "Europorte",
            "41": "PX", "63": "Tarmac", "3": "Freight", "12": "Freight", "53": "Freight", "58": "Freight",
            "59": "Freight", "72": "Freight", "2": "NR", "15": "NR", "31": "NR", "60": "NR", "62": "NR", "64": "NR",
            "74": "NR", "75": "NR", "77": "NR", "80": "NR", "82": "NR", "84": "NR", "92": "NR", "98": "NR", "99": "NR",
            "40": "Balfour Beatty", "43": "Amey", "49": "VolkerRail", "46": "SB Rail", "39": "Harsco",
            "10": "Serco", "37": "Seco", "38": "Engineering", "44": "Engineering", "48": "Engineering",
            "50": "WR", "56": "TW", "23": "NT", "90": "LT", "91": "LT", "93": "LT"}
_GTR_CODES = {SOUTHERN: "SN", GATWICK: "GX", THAMESLINK: "TL", GREAT_NORTHERN: "GN"}


def operator_key(code: str, service: str = "") -> str:
    """The key of a train's operator: its two-letter code ('SN'), the company a 'ZZ' train's service code says
    ('GB Railfreight'), 'ZZ' when that is not known, NOT_KNOWN with no code. Another code (one not listed, or a
    file's own name for its trains) is kept as it is."""
    c = (code or "").strip()
    up = c.upper()
    if not c:
        return NOT_KNOWN
    if up == "ZZ":
        sector = ""
        if service:
            from rstools.livefeed.servicecodes import lookup
            found = lookup(service)
            sector = found.sector if found is not None else ""
        return _SECTORS.get(sector, "ZZ")
    if up in NATIONAL:
        return up
    return _CODE_ALIASES.get(up, c)


def brand_key(brand: Optional[str]) -> str:
    """The key of one of GTR's brands ('Southern' -> 'SN'); NOT_KNOWN for none."""
    return _GTR_CODES.get(brand or "", NOT_KNOWN)


def key_name(key: str) -> str:
    return NATIONAL[key][0] if key in NATIONAL else key


def key_colour(key: str, others: Optional[Dict[str, str]] = None) -> str:
    """The key's colour: its own, else the one given it among the loaded files' operators (other_colours), else a
    colour of its own from its letters."""
    if key in NATIONAL:
        return NATIONAL[key][1]
    return (others or {}).get(key) or other_colour(key)


def key_group(key: str) -> str:
    return NATIONAL[key][2] if key in NATIONAL else OTHER


def key_order(keys: Iterable[str], counts: Optional[Dict[str, int]] = None) -> list:
    """Keys in the key's order: by group (GTR's first, in its brands' order), then the most trains first, then by
    name."""
    counts = counts or {}
    gtr = list(_GTR_CODES.values())
    return sorted(set(keys), key=lambda k: (GROUPS.index(key_group(k)), gtr.index(k) if k in gtr else 9,
                                            -counts.get(k, 0), key_name(k).casefold()))


def route_key(route) -> str:
    """The key of a track map train's operator (route.Route): another operator's by its code (and service code), a
    GTR train's by its brand (its units)."""
    op = getattr(route, "operator", "")
    if op:
        return operator_key(op, getattr(route, "service", ""))
    return brand_key(route_operator(route.fleets, route.units, route.headcode))


def live_key(plan) -> str:
    """The key of a real train's operator, from its timetable (rstools.livefeed.schedule.Plan; None: not known)."""
    if plan is None:
        return NOT_KNOWN
    return operator_key(getattr(plan, "operator", ""), getattr(plan, "service", ""))
