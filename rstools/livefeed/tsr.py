"""Network Rail's temporary speed restrictions (the TSR feed, topic TSR_ALL_ROUTE): each restriction's place (from
one location to another), line, direction, speeds, dates and reason, as Network Rail publishes them by route group
each week (a new batch for a route group takes the place of the last one).

The JSON (as the Open Rail Data wiki shows it): {"TSRBatchMsgV1": {"TSRBatchMsg": {"routeGroup", "routeGroupCode",
"publishDate", "tsr": [{"TSRID", "RouteGroupName", "RouteCode", "TSRReference", "FromLocation", "ToLocation",
"LineName", "MileageFrom", "SubunitFrom", "MileageTo", "SubunitTo", "PassengerSpeed", "FreightSpeed",
"ValidFromDate", "ValidToDate", "Reason", "Requestor", "Comments", "Direction"}]}}}; dates in milliseconds since
1970. The reader looks for the list of restrictions wherever it is, and takes the fields it finds.

Where one is drawn (5.0.71). The feed names two locations, often the stations or junctions either side, and gives
the mileage of each end, with no route (ELR). A restriction is put at its mileages on the route by its named
locations where the two agree (`placed`); else between the locations named, and said to be so on its card. Where
the feed sends no mileages, the comment is read for them, for the mileage it starts at, or for a place within the
stretch (5.0.76, `noted`)."""
from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass
import math
import re
from typing import Callable, Dict, Iterator, List, Optional, Sequence, Tuple
from rstools.plainerror import because

Point = Tuple[float, float]


@dataclass
class Restriction:
    tsr_id: str
    route: str                      # the route group ('Sussex')
    reference: str                  # Network Rail's reference ('SX/2026/123')
    start: str                      # FromLocation, as Network Rail names it
    end: str                        # ToLocation
    line: str
    direction: str
    passenger: Optional[int]        # mph
    freight: Optional[int]
    valid_from: Optional[float]     # seconds since 1970
    valid_to: Optional[float]
    reason: str = ""
    comments: str = ""
    miles_from: Optional[float] = None      # its ends' mileages, in miles (kept apart in a saved file: MILES)
    miles_to: Optional[float] = None
    route_code: str = ""                    # Network Rail's route code ('SW105')

    def in_force(self, at: Optional[float] = None) -> bool:
        now = at if at is not None else time.time()
        return (self.valid_from is None or self.valid_from <= now) and (self.valid_to is None or now <= self.valid_to)

    @property
    def speed_text(self) -> str:
        a, b = self.passenger, self.freight
        if a is not None and b is not None and a != b:
            return f"{a} mph (freight {b} mph)"
        return f"{a if a is not None else b} mph" if (a is not None or b is not None) else "Speed not given"


def _num(v) -> Optional[int]:
    try:
        return int(float(str(v).strip()))
    except (TypeError, ValueError, OverflowError):
        return None


def _miles(whole, part, kind) -> Optional[float]:
    """A mileage of the feed (whole miles, and chains or yards as `kind` says; chains when it does not) in miles;
    None for one that is no mileage."""
    try:
        miles, sub = float(str(whole).strip()), float(str(part).strip() or 0) if part is not None else 0.0
    except (TypeError, ValueError, OverflowError):
        return None
    each = 1 if str(kind or "").strip().casefold().startswith("y") else 22
    if not (0 <= miles < 1000 and 0 <= sub < 1760):
        return None
    return miles + sub * each / 1760


def _when(v) -> Optional[float]:
    """A time in the feed (milliseconds, or seconds) as seconds since 1970; None for one that is no date."""
    n = _num(v)
    if n is None or not 0 <= n < 10 ** 15:
        return None
    return n / 1000 if n > 10 ** 11 else float(n)


def _sound(r: "Restriction") -> bool:
    """Whether a restriction read back from a file has the values one is made with (audit 5: a date that was text
    stopped the whole layer from being drawn)."""
    texts = (r.tsr_id, r.route, r.reference, r.start, r.end, r.line, r.direction, r.reason, r.comments,
             r.route_code)
    return (all(isinstance(v, str) for v in texts)
            and all(v is None or type(v) is int for v in (r.passenger, r.freight))
            and all(v is None or type(v) in (int, float) and 0 <= v < 1000 for v in (r.miles_from, r.miles_to))
            and all(v is None or type(v) in (int, float) and 0 <= v < OPEN_ENDED
                    for v in (r.valid_from, r.valid_to)))    # (a later date cannot be written as one: the card's)


OPEN_ENDED = 32503680000.0          # seconds (the year 3000): Network Rail writes an open-ended restriction's end as
#                                     the year 3999


def _until(v) -> Optional[float]:
    got = _when(v)
    return None if got is not None and got >= OPEN_ENDED else got


def _lists(obj) -> Iterator[list]:
    """Every list of objects with a TSRID, wherever it is in the message."""
    if isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj) and any("TSRID" in x for x in obj):
            yield obj
        else:
            for x in obj:
                yield from _lists(x)
    elif isinstance(obj, dict):
        for v in obj.values():
            yield from _lists(v)


def _route_of(obj) -> str:
    if isinstance(obj, dict):
        for k in ("routeGroup", "RouteGroupName", "routeGroupName"):
            if isinstance(obj.get(k), str):
                return obj[k]
        for v in obj.values():
            got = _route_of(v)
            if got:
                return got
    return ""


def _kind(r: dict) -> str:
    """'chains' or 'yards' (the wiki's sample writes the key SubunitType, its table SubUnitType)."""
    return str(r.get("SubunitType") or r.get("SubUnitType") or "")


MILES = ("miles_from", "miles_to", "route_code")    # kept under 'miles' in a saved file, by route group and TSRID:
#                                                     a version before 5.0.71 drops a route group whose rows have a
#                                                     field it does not know, and the weekly file is read by all


def _row(r: Restriction) -> dict:
    return {k: v for k, v in vars(r).items() if k not in MILES}


def parse(body: bytes) -> Tuple[str, List[Restriction]]:
    """(the batch's route group, its restrictions) from one message ('' and [] when it holds none)."""
    try:
        data = json.loads(body.decode("utf-8", "replace"))
    except (ValueError, RecursionError):
        return "", []
    try:
        route, found = _route_of(data), list(_lists(data))
    except RecursionError:                               # (a message nested too deep to walk: none read)
        return "", []
    out: List[Restriction] = []
    for rows in found:
        for r in rows:
            out.append(Restriction(str(r.get("TSRID", "")), str(r.get("RouteGroupName") or route),
                                   str(r.get("TSRReference", "")), str(r.get("FromLocation", "")).strip(),
                                   str(r.get("ToLocation", "")).strip(), str(r.get("LineName", "")).strip(),
                                   str(r.get("Direction", "")).strip(), _num(r.get("PassengerSpeed")),
                                   _num(r.get("FreightSpeed")), _when(r.get("ValidFromDate")),
                                   _until(r.get("ValidToDate")), str(r.get("Reason", "")).strip(),
                                   str(r.get("Comments", "")).strip(),
                                   _miles(r.get("MileageFrom"), r.get("SubunitFrom"), kind := _kind(r)),
                                   _miles(r.get("MileageTo"), r.get("SubunitTo"), kind),
                                   str(r.get("RouteCode") or "").strip()))
    return route, out


class Restrictions:
    """The restrictions heard of, by route group (each new batch replaces its group's, with when it came), safe to
    read from another thread."""

    def __init__(self) -> None:
        self.by_route: Dict[str, List[Restriction]] = {}
        self.received: Dict[str, float] = {}             # when each route group's batch came (seconds since 1970)
        self._lock = threading.Lock()

    def take(self, body: bytes, at: Optional[float] = None) -> int:
        route, rows = parse(body)
        if not rows:
            return 0
        with self._lock:
            key = route or rows[0].route
            self.by_route[key] = rows
            self.received[key] = time.time() if at is None else at
        return len(rows)

    def now(self, at: Optional[float] = None) -> List[Restriction]:
        with self._lock:
            return [r for rows in self.by_route.values() for r in rows if r.in_force(at)]

    def as_data(self) -> dict:
        with self._lock:
            return {"routes": {route: [_row(r) for r in rows] for route, rows in self.by_route.items()},
                    "received": dict(self.received),
                    "miles": {route: [[r.miles_from, r.miles_to, r.route_code] for r in rows]
                              for route, rows in self.by_route.items()}}   # (row by row: an ID may come twice)

    def save(self, path: str) -> None:
        """Kept on this PC (Network Rail publishes them weekly, so the last batches are shown at once next time)."""
        from rstools.fsutil import write_json
        write_json(path, self.as_data())

    def load(self, path: str) -> None:
        try:
            from rstools.fsutil import read_json
            data = read_json(path, "SETTINGS_MAX_BYTES", "speed restrictions file")
        except (OSError, ValueError):
            return
        self.merge(data, keep_own=True)

    def merge(self, data, keep_own: bool = False) -> List[str]:
        """Route groups from saved data (a file of this app's, or the weekly file: as_data's form, or the older
        {route: rows}): each taken where it is newer than the one held (`keep_own`: only where none is held).
        Returns the route groups taken."""
        if not isinstance(data, dict):
            return []
        got_routes, got_when = data.get("routes"), data.get("received")
        routes: dict = got_routes if isinstance(got_routes, dict) else data
        when: dict = got_when if isinstance(got_when, dict) else {}
        got_miles = data.get("miles") if isinstance(got_routes, dict) else None
        miles: dict = got_miles if isinstance(got_miles, dict) else {}
        got: Dict[str, Tuple[List[Restriction], float]] = {}
        for route, rows in routes.items():
            if not isinstance(rows, list) or route in ("routes", "received", "miles"):
                continue
            theirs = miles.get(route)
            try:
                kept = [x for x in (Restriction(**{k: v for k, v in r.items() if k not in MILES},
                                                **_kept_miles(theirs, i, r.get("tsr_id")))
                                    for i, r in enumerate(rows) if isinstance(r, dict)) if _sound(x)]
            except (TypeError, ValueError):
                continue
            got[str(route)] = (kept, _stamp(when.get(route)))
        taken: List[str] = []
        with self._lock:
            for route, (rows, at) in got.items():
                held = route in self.by_route
                if (keep_own and held) or (held and at <= self.received.get(route, 0.0)):
                    continue
                self.by_route[route], self.received[route] = rows, at
                taken.append(route)
        return taken


def _kept_miles(group, i: int, tsr_id) -> dict:
    """A saved file's [from, to, route code] of a route group's row i as the fields they fill: the group's are a
    list, row by row (5.0.71 wrote them by TSRID, read where an ID is text). {} for anything else, so a mileage
    that is no mileage costs the restriction its exact place, not its place on the map."""
    got = None
    if isinstance(group, list):
        got = group[i] if i < len(group) else None
    elif isinstance(group, dict) and isinstance(tsr_id, str):
        got = group.get(tsr_id)
    if not (isinstance(got, list) and len(got) == 3):
        return {}
    a, b, code = got
    if not (isinstance(code, str) and all(v is None or type(v) in (int, float) and 0 <= v < 1000 for v in (a, b))):
        return {}
    return {"miles_from": a, "miles_to": b, "route_code": code}


def _stamp(v) -> float:
    """When a saved batch came, as seconds since 1970; 0 (not known) for anything that is no such time."""
    try:
        at = float(v or 0.0)
    except (TypeError, ValueError, OverflowError):
        return 0.0
    return at if math.isfinite(at) and at >= 0 else 0.0


STALE_AFTER = 7 * 86400            # seconds: a route group's batch older than a week is said to be old


def coverage_note(received: Dict[str, float], at: Optional[float] = None) -> str:
    """Live's note on the restrictions held (stage 12 of the plan to 5.0): which route groups they cover, as a
    planner cannot tell from the map that a route group is missing, and which batches are over a week old (or of
    a date not known, kept by an older version). '' with none held."""
    if not received:
        return ""
    from rstools.naming import plural
    now = time.time() if at is None else at
    names = sorted(received)
    said = (f"Note: speed restrictions are held for {names[0]} only" if len(names) == 1 else
            f"Note: speed restrictions are held for {plural(len(names), 'route group')} ({_listed(names)})")
    said += "; other route groups' are not shown."
    old = [n for n in names if received[n] and now - received[n] > STALE_AFTER]
    unknown = [n for n in names if not received[n]]
    if old:
        when = min(received[n] for n in old)
        said += (f" Those for {_listed(old)} are over a week old (received "
                 f"{time.strftime('%d %b', time.localtime(when)).lstrip('0')}).")
    if unknown:
        said += f" Those for {_listed(unknown)} have no date (kept by an older version)."
    return said


def _listed(names: Sequence[str]) -> str:
    """Names in words: 'A and B', 'A, B and C', or with semicolons where a name has 'and' in it."""
    names = list(names)
    if len(names) == 1:
        return names[0]
    if any(" and " in n for n in names):
        return "; ".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


WEEKLY_URL = "https://github.com/Albinoboy64/Train-Planning-Tools/releases/download/tsr-weekly/tsr.json"
WEEKLY_EVERY = 6 * 3600             # seconds: the weekly file is looked for again after this


def fetch_weekly(into: Restrictions, url: str = WEEKLY_URL, limit: str = "SETTINGS_MAX_BYTES") -> List[str]:
    """The week's restrictions as the project's GitHub job heard them at 06:00 on Friday (the tsr-weekly release's
    file, made by packaging/tsr_weekly.py), merged into `into`: the route groups taken (newer than those held).
    None taken while there is no such file yet (the job has not run: error 404). Raises OSError when it cannot be
    fetched. Nothing of the planner's is sent: a plain request for a public file."""
    import http.client
    import urllib.error
    import urllib.request              # (web code, loaded only when Live looks for the weekly file)
    from rstools import limits
    most = limits.get(limit)
    req = urllib.request.Request(url, headers={"User-Agent": "TrainPlanningTools-live"})
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            body = resp.read(most + 1)
    except urllib.error.HTTPError as exc:
        code = exc.code
        exc.close()
        if code == 404:                    # (no weekly file yet: nothing wrong to note in the error log)
            return []
        raise OSError(f"the weekly speed restrictions could not be fetched (HTTP {code})") from None
    except (urllib.error.URLError, ValueError, http.client.HTTPException) as exc:
        # (HTTPException: an answer cut off part way, IncompleteRead, which is not an OSError)
        raise OSError(f"the weekly speed restrictions could not be fetched ({because(exc)})") from None
    if len(body) > most:
        raise OSError(f"the weekly speed restrictions file is {limits.over(limit)}")
    try:
        data = json.loads(body.decode("utf-8"))
    except (ValueError, RecursionError):
        raise OSError("the weekly speed restrictions file could not be read") from None
    return into.merge(data)


def collect(login: str, passcode: str, until: float, quiet: float = 900.0, host: str = "", port: int = 0,
            tls: bool = False, tick: float = 5.0, say: Callable[[str], None] = lambda s: None) -> Restrictions:
    """Listen to the TSR topic alone until `until` (seconds since 1970), or until `quiet` seconds have passed with
    no new batch once one has come; the batches heard. Used by the weekly GitHub job (packaging/tsr_weekly.py), so
    the app has them even when no PC was connected at 06:00 on Friday."""
    from rstools.livefeed import stomp
    got = Restrictions()
    last = [0.0]

    def heard(topic: str, body: bytes) -> None:
        if topic == "TSR_ALL_ROUTE" and got.take(body):
            last[0] = time.time()
            say(f"batch received: {', '.join(sorted(got.by_route))}")
    client = stomp.Client(login, passcode, ["TSR_ALL_ROUTE"], heard, say, host=host, port=port, tls=tls)
    client.start()
    try:
        while True:
            now = time.time()
            if now >= until or (last[0] and now - last[0] >= quiet):
                break
            time.sleep(min(tick, max(0.05, until - now)))
    finally:
        client.stop()
    return got


# What Network Rail's comment adds (5.0.76, the owner) ----------------------------------------------------------
# A comment often says where a restriction really is: its two mileages ('40M 69CH - 40M 73CH, 2100, VTB3'), the one
# mileage it starts at ('commencing at 156 miles 17 chains', or its speed indicator's) or is at ('Actual location is
# ... - 43m 60ch'), a route code beside them, or a place within the stretch ('rail defect at ... Jn'). A sentence
# about a warning, repeater or termination board, or one saying which trains a board applies to, is about the
# boards, which stand well before or after the restriction, so nothing is taken from it.
_MILE = r"(\d{1,3})\s*(?:miles?|mls?|mi|m)\.?\s*(\d{1,4})\s*(chains?|chs?|c|yards?|yds?|y)\b"
_RANGE = re.compile(_MILE + r"\s*(?:-|–|to|until|and)\s*" + _MILE, re.I)
_ONE = re.compile(_MILE, re.I)
_ROUTE = re.compile(r"\b[A-Z]{3}\d?\b")
_BOARDS = re.compile(r"\b(?:warning|repeater|termination|acceleration|cancelling|boards?|magnets?|applies|"
                     r"applicable|indicators)\b", re.I)
_STARTS = re.compile(r"\b(?:commenc\w*|speed indicator|starts?|starting|begins?)\b", re.I)
_IS_AT = re.compile(r"\b(?:actual location|located|location is)\b", re.I)
RANGE, START, AT = "range", "start", "at"


@dataclass
class Noted:
    """What a restriction's comment says of its place: its mileages in miles (both for a RANGE, the first alone
    for a START, the two alike for one AT a mileage), the route codes it may name (any three capitals, with or
    without a digit: only one that is a route by the restriction counts), and the sentences a place may be named
    in."""
    kind: str = ""
    miles_from: Optional[float] = None
    miles_to: Optional[float] = None
    routes: Tuple[str, ...] = ()
    said: Tuple[str, ...] = ()


def _noted_miles(m, i: int) -> Optional[float]:
    return _miles(m.group(i), m.group(i + 1), "yards" if m.group(i + 2)[:1].casefold() == "y" else "chains")


def noted(r: Restriction) -> Noted:
    """What the restriction's comment says of where it is (see above); an empty Noted where it says nothing."""
    text = r.comments or ""
    if not text.strip():
        return Noted()
    sentences = [s.strip() for s in re.split(r"[\n\r]+|(?<=[a-z\d])\.\s+", text) if s.strip()]
    free = tuple(s for s in sentences if not _BOARDS.search(s))
    routes = tuple(dict.fromkeys(_ROUTE.findall(text)))
    for s in free:
        got = _RANGE.search(s)
        if got:
            a, b = _noted_miles(got, 1), _noted_miles(got, 4)
            if a is not None and b is not None:
                return Noted(RANGE, a, b, routes, free)
    for s in sentences:
        one = _ONE.findall(s)
        if len(one) != 1 or _RANGE.search(s):
            continue
        at = _noted_miles(_ONE.search(s), 1)
        if at is None:
            continue
        if _IS_AT.search(s) and not _BOARDS.search(s):
            return Noted(AT, at, at, routes, free)
        # (a speed indicator stands where the restriction starts; a sentence that says where one starts may name
        #  its boards too)
        if _STARTS.search(s) and not re.search(r"\b(?:applies|applicable)\b", s, re.I) and (
                "commenc" in s.casefold() or not re.search(r"\b(?:warning|termination)\b", s, re.I)):
            return Noted(START, at, None, routes, free)
    return Noted("", None, None, routes, free)


def mileages(r: Restriction, said: Optional[Noted] = None
             ) -> Tuple[Optional[float], Optional[float], Tuple[str, ...], str]:
    """A restriction's mileages and where they are from: (from, to, the route codes its comment may name, 'feed',
    a comment's RANGE or AT, or '' where neither holds them). The feed's own come first. `said`: the comment as
    already read (noted), to save reading it again."""
    if said is None:
        said = noted(r)
    if r.miles_from is not None or r.miles_to is not None:
        return r.miles_from, r.miles_to, said.routes, "feed"
    if said.kind in (RANGE, AT):
        return said.miles_from, said.miles_to, said.routes, said.kind
    return None, None, said.routes, ""


MILEAGE, NAMED, NEAR = "mileage", "named", "near"   # how a restriction was placed (Placed.how)
STARTS, NOTED_AT = "starts", "noted"                # ... and by its comment: from where it starts; at a place in it


@dataclass
class Placed:
    restriction: Restriction
    way: List[Point]                # along the rails from its start to its end (network units)
    how: str = NAMED                # MILEAGE: at its mileages; NAMED: between the locations named; NEAR: by a
    #                                 location of part of a name, or by one of its two names alone; STARTS: from the
    #                                 mileage its comment says it starts at; NOTED_AT: at a place its comment names
    at: str = ""                    # NOTED_AT: the place, as the comment names it


def place_names(net) -> Callable[[str], Optional[str]]:
    """A location's name as the TSR feed writes it ('Three Bridges', 'Haywards Heath Stn') to a TIPLOC: the plan's
    names, the stations' and Network Rail's timing points' (BPLAN); None when none matches."""
    from rstools.network import places as place_list
    from rstools.network import stations as station_list
    from rstools.network.model import _norm
    index: Dict[str, str] = {}
    for tip, p in place_list.load().items():
        index.setdefault(_norm(p.name), tip)
    for tip, (name, _e, _n) in station_list.load().items():
        index[_norm(name)] = tip
    for tip, name in net.names.items():
        index[_norm(name)] = tip
    plain = {"stn": "", "station": "", "jn": "junction", "jcn": "junction"}

    def find(name: str) -> Optional[str]:
        want = _norm(name)
        if want in index:
            return index[want]
        words = [plain.get(w, w) for w in want.split()]
        again = " ".join(w for w in words if w)
        if again in index:
            return index[again]
        short = " ".join(w for w in want.split() if w not in plain)
        return index.get(short)
    return find


FAR_APART = 800.0                   # network units (80 km): two named locations further apart are not one's ends ...
NEAR_APART = 150.0                  # ... (15 km) where either was found by part of its name only
FROM_GROUP = 600.0                  # (60 km): a location found by part of its name, or one of several of its name,
#                                     is taken only this near a location its route group surely has
ELR_REACH = 1500.0                  # metres: a route this near a named location may be the restriction's
MILES_NEAR = 6.0                    # miles: its mileages on that route are its place when the location's own
#                                     mileage there is this near them (the feed names the locations either side)
LONGEST = 30.0                      # miles: two mileages further apart are not one restriction's on one route
MARK = 1.0                          # (100 m): a restriction with no length held is drawn this far each way
_CROSSING = frozenset("lc level crossing xing ahb ahbc abcl aocl aoclr aocr cctv mcb mcbod mcg mg od oc uwc uwcm "
                      "uwct uwcp fp fpc fpg bw mwl mwlo mwlf tmo tmob public footpath bridleway x".split())
_COMPASS = frozenset("north south east west".split())
_SAME = {"junction": "jn", "jcn": "jn", "junc": "jn", "stn": "", "station": "", "and": "", "sdgs": "sidings",
         "sdg": "siding", "st": "street", "rd": "road"}


def _key(name: str, brackets: bool = True) -> str:
    """A location's name as it is looked up: lower case, the words railwaymen shorten written one way, with or
    without what is in brackets ('Appledore (Kent)')."""
    from rstools.network.model import _norm
    words = _norm(name if brackets else re.sub(r"\(.*?\)", " ", name)).split()
    return " ".join(w for w in (_SAME.get(w, w) for w in words) if w)


class Finder:
    """Where the locations the feed names may be: timing points, stations and level crossings by name. A name may
    be several places' ('Leigh'); `find` gives them all, and whether the name itself was found or only part of it
    ('Frodsham Tunnel' at Frodsham, 'Colton South Jn' at Colton Jn)."""

    def __init__(self, net, place: Callable[[str], Optional[Point]],
                 crossings: Sequence[Tuple[Point, str]] = ()) -> None:
        from rstools.network import places as place_list
        from rstools.network import stations as station_list
        self.named: Dict[str, List[Point]] = {}
        self.crossings: Dict[str, List[Point]] = {}
        listed = [(tip, p.name) for tip, p in place_list.load().items()]
        listed += [(tip, row[0]) for tip, row in station_list.load().items()]
        listed += list(net.names.items())
        spots: Dict[str, Optional[Point]] = {}
        for tip, name in listed:
            if tip not in spots:
                spots[tip] = place(tip)
            at = spots[tip]
            if at is None:
                continue
            keys = {_key(name), _key(name, False)}
            keys |= {k[len("london "):] for k in keys if k.startswith("london ")}
            for key in keys:
                if key and at not in self.named.setdefault(key, []):
                    self.named[key].append(at)
        self.keys = sorted(self.named)
        for at, name in crossings:
            key = " ".join(w for w in _key(name, False).split() if w not in _CROSSING)
            if key:
                self.crossings.setdefault(key, []).append(at)

    def find(self, name: str) -> Tuple[List[Point], bool]:
        """(the places the name may be, whether the whole name was found)."""
        import bisect
        key = _key(name)
        if key in self.named:
            return self.named[key], True
        words = _key(name, False).split()
        if any(w in _CROSSING for w in words):
            got = self.crossings.get(" ".join(w for w in words if w not in _CROSSING))
            if got:
                return got, True
        parts = [" ".join(words), " ".join(w for w in words if w not in _COMPASS)]
        parts += [" ".join(words[:n]) for n in range(len(words) - 1, 0, -1)]
        out: List[Point] = []
        for part in parts:                               # (the name less its brackets, its compass words, its last
            if len(part) >= 4 and part in self.named:    # words: the first of them that is a name)
                out += self.named[part]
                break
        first = words[0] + " " if words and len(words[0]) >= 5 and words[0] not in _COMPASS and not out else ""
        i = bisect.bisect_left(self.keys, first) if first else len(self.keys)
        while i < len(self.keys) and self.keys[i].startswith(first):      # (else every name that starts as it does)
            out += self.named[self.keys[i]]
            i += 1
        return list(dict.fromkeys(out)), False


Ends = Tuple[Optional[Point], Optional[Point]]


def _choices(rows: Sequence[Restriction], finder: Finder) -> List[Tuple[List[Ends], bool]]:
    """For each restriction, the places its two named locations may be, the likeliest first (one end None where
    only the other was found; no choice where neither was), and whether both whole names were found. Two
    locations are an end each when they are near enough each other; a location found by part of its name, or one
    of several of its name, only when it is near a location the route group surely has."""
    found = [(finder.find(r.start), finder.find(r.end) if r.end and r.end != r.start else None) for r in rows]
    sure: Dict[str, List[Point]] = {}
    for r, (a, b) in zip(rows, found):
        for got in (a, b):
            if got is not None and got[1] and len(got[0]) == 1:
                sure.setdefault(r.route, []).append(got[0][0])

    def in_group(route: str, got: Tuple[List[Point], bool]) -> List[Point]:
        if got[1] and len(got[0]) == 1:
            return got[0]
        theirs = sure.get(route, [])
        return [p for p in got[0] if any(math.dist(p, q) <= FROM_GROUP for q in theirs)]
    out: List[Tuple[List[Ends], bool]] = []
    for r, (a, b) in zip(rows, found):
        pa, pb = in_group(r.route, a), in_group(r.route, b) if b is not None else []
        whole = a[1] and (b is None or b[1])
        if b is None:
            out.append(([(p, p) for p in pa], whole))
            continue
        reach = FAR_APART if whole else NEAR_APART
        pairs = sorted(((p, q) for p in pa for q in pb if math.dist(p, q) <= reach),
                       key=lambda pq: math.dist(pq[0], pq[1]))
        if any(p != q for p, q in pairs):                # (a place both names may be is not its two ends ...
            pairs = [(p, q) for p, q in pairs if p != q]
        elif pairs:                                      # ... unless it is all they can be: at it)
            pairs = pairs[:1]
        if pairs:
            out.append((list(pairs), whole))
            continue
        ones: List[Ends] = [(p, None) for p in pa] if a[1] or not b[1] else []
        ones += [(None, q) for q in pb] if b[1] or not a[1] else []       # (the surer end, when one is)
        out.append((ones, False))
    return out


def _at_mileages(r: Restriction, choices: Sequence[Ends], miles, to_grid, to_units,
                 given: Optional[Tuple[Optional[float], Optional[float]]] = None, routes: Sequence[str] = ()
                 ) -> Optional[Tuple[Point, Point]]:
    """Where the restriction's two mileages are, on a route by one of the places its named locations may be: a
    route its comment names first (`routes`), then one both its locations are on, then the route and place whose
    own mileage is nearest the restriction's (the feed gives no route). None when no route there has those
    mileages within MILES_NEAR of the place. `given`: mileages to use in place of the feed's (its comment's)."""
    first, second = given if given is not None else (r.miles_from, r.miles_to)
    if miles is None or (first is None and second is None):
        return None
    m1 = first if first is not None else second
    m2 = second if second is not None else m1
    assert m1 is not None and m2 is not None
    best: Optional[Tuple[Tuple[int, int, float], Point, Point]] = None
    at: Dict[Point, List[Tuple[str, float, float]]] = {}
    for ends in choices:
        here: Dict[str, List[float]] = {}
        for end in dict.fromkeys(p for p in ends if p is not None):
            if end not in at:
                at[end] = miles.at(*to_grid(end), ELR_REACH)
            for elr, m, _d in at[end]:
                here.setdefault(elr, []).append(m)
        for elr, theirs in here.items():
            gap = min(min(abs(m - m1), abs(m - m2)) for m in theirs)
            if gap > MILES_NEAR or abs(m1 - m2) > LONGEST:
                continue
            g1, g2 = miles.place(elr, m1), miles.place(elr, m2)
            if g1 is None or g2 is None:
                continue
            score = (0 if elr in routes else 1, 0 if len(theirs) > 1 else 1, gap)
            if best is None or score < best[0]:
                best = (score, to_units(g1), to_units(g2))
    return (best[1], best[2]) if best is not None else None


def _both(ends: Ends) -> Tuple[Point, Point]:
    """The two ends, the one found standing for the other where only one was."""
    one = ends[0] if ends[0] is not None else ends[1]
    assert one is not None
    return ends[0] or one, ends[1] or one


_NOT_A_PLACE = frozenset("main fast slow relief single branch goods loop line lines track tracks bridge tunnel "
                         "viaduct crossing speed board boards signal points platform works worksite fault number "
                         "direction condition existing required extending temporary restriction network change "
                         "safety other".split())
BESIDE = 30.0                       # (3 km): a place a comment names is the restriction's when going by it from
#                                     one named location to the other is no more than this much further


def _named_in(said: Sequence[str], finder: "Finder", a: Point, b: Point) -> Optional[Tuple[Point, str]]:
    """A place the comment names within the stretch between the two locations found (not one of them): (where,
    the name as the comment has it), the longest name first; None where it names none, or more than one."""
    found: Dict[Point, str] = {}
    for sentence in said:
        raw = re.findall(r"[A-Za-z][A-Za-z'&.]*", sentence)
        taken: set = set()
        for n in (4, 3, 2, 1):
            for i in range(len(raw) - n + 1):
                if taken & set(range(i, i + n)):
                    continue
                text = " ".join(raw[i:i + n])
                key = _key(text, False)
                if len(key) < 5 or (n == 1 and (key in _NOT_A_PLACE or len(key) < 6)) \
                        or all(w in _NOT_A_PLACE or w in _CROSSING or w in _COMPASS for w in key.split()):
                    continue
                spots = finder.named.get(key) or finder.crossings.get(key) or []
                near = [p for p in spots if p not in (a, b)
                        and math.dist(a, p) + math.dist(p, b) <= math.dist(a, b) + BESIDE]
                if len(near) == 1:
                    found.setdefault(near[0], text)
                    taken |= set(range(i, i + n))
                elif spots:
                    taken |= set(range(i, i + n))      # (a name, though not one here: its words are no other's)
    return next(iter(found.items())) if len(found) == 1 else None


def placed(net, rows: Sequence[Restriction], place: Callable[[str], Optional[Point]],
           way: Callable[..., Optional[List[Point]]], around: Optional[Callable[..., Optional[List[Point]]]] = None,
           miles=None, crossings: Sequence[Tuple[Point, str]] = ()) -> Tuple[List[Placed], int]:
    """(the restrictions placed, each along the rails; how many could not be placed).

    `way(a, b, direction, line)` is the run along the rails between two places on the tracks of that direction and
    line, `around(p, direction, line, each_way)` the track either side of one place, `miles` Network Rail's routes
    and mileages (rstools.network.mileage.Mileages) and `crossings` the level crossings by name. A restriction
    whose mileages are held is put at them, on a route by its named locations that has those mileages near them;
    else between the locations named, or at the one found. One named by a location alone that several places are
    called, with no mileage to tell which, is not placed."""
    from rstools.network.model import UNIT
    finder = Finder(net, place, crossings)
    north = getattr(net, "north", 0.0) or 0.0
    to_grid = lambda p: (p[0] * UNIT, north - p[1] * UNIT)
    to_units = lambda g: (g[0] / UNIT, (north - g[1]) / UNIT)
    out: List[Placed] = []
    lost = 0
    for r, (choices, whole) in zip(rows, _choices(rows, finder)):
        said = noted(r)
        first, second, routes, source = mileages(r, said)
        exact = _at_mileages(r, choices, miles, to_grid, to_units, (first, second), routes) \
            if north and choices and source else None
        begins = _at_mileages(r, choices, miles, to_grid, to_units, (said.miles_from, None), routes) \
            if exact is None and north and choices and not source and said.kind == START else None
        both = bool(choices) and choices[0][0] is not None and choices[0][1] is not None
        name = ""
        if exact is not None:
            a, b, how = exact[0], exact[1], MILEAGE
        elif begins is not None:                         # (where it starts is held, where it ends is not: to the
            end = choices[0][1] if both and r.end and r.end != r.start else None      # second location named)
            a, b, how = begins[0], end or begins[0], STARTS
        elif (both or len(choices) == 1) and (inside := _named_in(said.said, finder, *_both(choices[0]))) is not None:
            a, b, how, name = inside[0], inside[0], NOTED_AT, inside[1]
        elif choices and (choices[0][0] is not None and choices[0][1] is not None and r.end != r.start and r.end
                          or len(choices) == 1):
            pa, pb = choices[0]                          # (two ends: the nearest two; one: the only place of the name)
            one = pa if pa is not None else pb
            assert one is not None
            a, b, how = pa or one, pb or one, NAMED if whole else NEAR
        else:
            lost += 1
            continue
        got = way(a, b, r.direction, r.line) if a != b else None
        if (not got or len(got) < 2) and around is not None and (a == b or how in (MILEAGE, STARTS)):
            got = around(a, r.direction, r.line, MARK)           # (no length held, or its ends on no one run)
        out.append(Placed(r, got if got and len(got) > 1 else [a, b], how, name))
    return out, lost


def _line_text(line: str, direction: str) -> str:
    """The card's row for the line and direction: 'Down Main line', 'Single line, both', 'Up Direction Single Line'
    (no second 'line', and no direction the line's name has already said)."""
    words = line.casefold().split()
    text = line if not line or words[-1] == "line" else f"{line} line"
    if direction and direction.casefold() not in words:
        text += f", {direction}" if text else direction
    return text


COMMENT_MOST = 300                  # characters of Network Rail's comment shown on the card
NOT_EXACT = "Drawn between the locations named: its exact place is not held."
NEAR_ONLY = "Drawn near the locations named: its exact place is not held."
FROM_START = "Drawn from where Network Rail's comment says it starts: where it ends is not held."
AT_NOTED = "Drawn at {place}, which Network Rail's comment names: its exact place is not held."
BY_COMMENT = "Drawn at the mileage in Network Rail's comment."


LOST = "A train at the line speed ({line} mph) loses about {time} here at most."


def lost_text(r: Restriction, line_mph: int) -> str:
    """The card's row on the most a train would lose to the restriction (rstools.restrictions.time_lost), from its
    two mileages (the feed's or its comment's) and the line speed there; '' where any of them is not held or it
    is no slower than the line (5.0.81)."""
    first, second, _routes, source = mileages(r)
    if not source or first is None or second is None or line_mph <= 0:
        return ""
    from rstools.restrictions import time_lost
    lost = time_lost(abs(second - first), r.passenger, line_mph)
    if lost is None:
        return ""
    seconds = int(5 * round(lost / 5))
    from rstools.naming import plural
    time_ = plural(seconds, "second") if seconds < 120 else f"{seconds / 60:.1f} minutes"
    return LOST.format(line=line_mph, time=time_)


def card(r: Restriction, how: str = MILEAGE, at: str = "", line_mph: int = 0) -> List[Tuple[str, str]]:
    """A restriction's hover card: (text, kind) rows; with how it was placed (Placed.how, and Placed.at), a last
    row saying so where it is not drawn at the feed's own mileages. line_mph: the line speed there where it is
    held, for the row on the time a train would lose (only where it is drawn at its mileages)."""
    from rstools.network.mileage import miles_chains
    rows: List[Tuple[str, str]] = [(f"Speed restriction {r.speed_text}", "title")]
    rows.append((f"{r.start} to {r.end}" if r.end and r.end != r.start else r.start, ""))
    if r.line or r.direction:
        rows.append((_line_text(r.line, r.direction), ""))
    if r.miles_from is not None or r.miles_to is not None:
        ends = [miles_chains(m) for m in (r.miles_from, r.miles_to) if m is not None]
        rows.append((ends[0] if len(set(ends)) == 1 else f"{ends[0]} to {ends[1]}", ""))
    if r.valid_from or r.valid_to:
        f = time.strftime("%d %b %Y", time.localtime(r.valid_from)) if r.valid_from else "?"
        t = time.strftime("%d %b %Y", time.localtime(r.valid_to)) if r.valid_to else "further notice"
        rows.append((f"From {f} to {t}", ""))
    if r.reason:
        rows.append((f"Reason: {r.reason}", ""))
    said = " ".join(r.comments.split())
    if said:
        rows.append(("Network Rail's comment: " + (said if len(said) <= COMMENT_MOST else
                                                   said[:COMMENT_MOST].rstrip() + "..."), ""))
    if r.reference:
        rows.append((f"Network Rail reference {r.reference}", ""))
    if how == MILEAGE:
        lost = lost_text(r, line_mph)
        if lost:
            rows.append((lost, ""))
        if r.miles_from is None and r.miles_to is None and mileages(r)[3]:
            rows.append((BY_COMMENT, ""))
    else:
        rows.append(({NEAR: NEAR_ONLY, STARTS: FROM_START, NOTED_AT: AT_NOTED.format(place=at or "a place")}
                     .get(how, NOT_EXACT), ""))
    return rows
