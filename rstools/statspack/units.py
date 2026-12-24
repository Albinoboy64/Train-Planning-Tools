"""Following units through the week: washes and CETs, depot returns / swaps, captive units.

Each day's diagrams (from the TRENT print: start / end location and its WASH, CET and FUEL
lines) are linked into physical units with the next-day workings in the Attune XML - the note at
the end of each unit diagram, e.g. 'BI20 04+29ThO (F)'. For a day the XML does not cover (or a
diagram that ends 'Stabld', as nearly all of TLGN's do), a unit is followed by the siding road or platform it
stables on and the train that leaves from it the next day ('berth', units_berth); else it is matched
to a diagram starting where it stabled, on the same fleet, marked 'inferred' so it can be checked. A
depot where the print shows no road ends the unit's cycle.
"""
from __future__ import annotations

import contextlib
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Set, Tuple, cast

from .attune import AttuneData
from rstools.days import DAYS, DAY_NAMES
from .fleet import user_fleet_path
from .labels import DASH
from .model import _pick_diagrams
from .trent import TrentData
from rstools.naming import agree, plural
from rstools.csvfile import text

from .units_model import DayDiagram, UnitWeek  # (kept here too)

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DEPOTS = os.path.join(HERE, "depots_default.csv")
_DEPOT_NAME = re.compile(
    r"^(?P<grp>.+?)\s*(?:T\s*&\s*R\.?\s*S\.?\s*M\.?\s*D\.?|T\.?R\.?S\.?M\.?D\.?|T\.?M\.?D\.?|E\.?M\.?U\.?D\.?|"
    r"Traincare|Depot|(?:Outside\s+|Inside\s+)?Shed)(?:\b|$)", re.IGNORECASE)
_NEXT = re.compile(r"^\s*([A-Z]{1,4})\s*(\d+[A-Z]?)\s+(\d{1,2})[:+.](\d{2})\s*([A-Za-z]*)")


# --------------------------------------------------------------------------- #
# depot locations
# --------------------------------------------------------------------------- #
def user_depots_path() -> str:
    return os.path.join(os.path.dirname(user_fleet_path()), "depots.csv")


# Rows of earlier built-in lists that were wrong (Littlehampton and Streatham Hill are stabling sidings, not
# depots): in a user's copy made from those lists they give way to the built-in row, unless the user changed them
RETIRED_DEPOT_ROWS = frozenset({("STRHSH", "Streatham Hill"), ("LTLHSHD", "Littlehampton"),
                                ("LTLHOSH", "Littlehampton"), ("LTLHWSR", "Littlehampton"),
                                ("STREATHAM HILL SHED", "Streatham Hill"),
                                ("LITTLEHAMPTON SHED", "Littlehampton")})


def _read_depot_rows(path: str) -> Tuple[List[str], List[Dict[str, str]]]:
    """Headings and rows of a depot list (rstools.csvfile: a stray comma or a short row is read)."""
    from rstools import csvfile
    return csvfile.read(path, what="depot list")


def _retired(tip: str, depot: str) -> bool:
    return (tip.strip().upper(), depot.strip()) in RETIRED_DEPOT_ROWS


def upgrade_user_depots(path: str) -> bool:
    """Bring a user's depot list made from an earlier built-in list up to date: rows still as the old list had
    them take the built-in values, and built-in locations missing from it are added, except those the user removed
    (rstools.seenrows). Rows the user changed are kept. Written atomically; True if the file was rewritten."""
    from rstools import limits, seenrows
    from rstools.fsutil import atomic_path
    try:
        limits.check_size(path, "SETTINGS_CSV_MAX_BYTES", "depot list")
        names, rows = _read_depot_rows(path)
        dnames, drows = _read_depot_rows(DEFAULT_DEPOTS)
    except OSError:
        return False
    if "TIPLOC" not in names or "Depot" not in names:       # (a heading typed over: every row would read as blank)
        return False
    builtin = {r["TIPLOC"].strip().upper(): r for r in drows if r.get("TIPLOC", "").strip()}
    changed = False
    out: List[Dict[str, str]] = []
    moved: List[Dict[str, str]] = []                # rows that are not depots: to the stabling locations list
    for r in rows:
        tip = r.get("TIPLOC", "").strip().upper()
        if tip and _retired(tip, r.get("Depot", "")):
            r = dict(builtin.get(tip, {"TIPLOC": r.get("TIPLOC", ""), "Depot": ""}))
            changed = True
        if r.get("TIPLOC", "").strip() and not r.get("Depot", "").strip():
            moved.append({"TIPLOC": r["TIPLOC"].strip(), "Location": r["TIPLOC"].strip(),
                          "Operator": r.get("Operator", ""), "Found": "moved from the depot list"})
            changed = True
            continue
        out.append(r)
    if moved:
        from .stabling import add_rows, keys
        beside = os.path.join(os.path.dirname(path), "stabling.csv")      # the same data folder
        with contextlib.suppress(OSError):              # (a list that cannot be read is left as it is)
            add_rows(moved, beside)
        listed = keys(beside)
        kept = [r for r in moved if r["TIPLOC"].upper() not in listed]    # could not be written there: kept here
        out += [{"TIPLOC": r["TIPLOC"], "Depot": "", "Operator": r["Operator"]} for r in kept]
    have = {r.get("TIPLOC", "").strip().upper() for r in out}
    seen = seenrows.read(path) if have - {""} else set()        # (an empty list: every row is added)
    for tip, r in builtin.items():
        if tip not in have and tip not in seen:
            out.append(dict(r))
            changed = True
    if not changed:
        seenrows.note(path, builtin)
        return False
    fields = names + [n for n in dnames if n not in names]
    try:
        with atomic_path(path) as tmp, open(tmp, "x", encoding="utf-8-sig", newline="") as fh:
            fh.write(text(fields, out))
    except OSError:
        return False
    seenrows.note(path, builtin)
    return True


def _removed_depots(path: str) -> Set[str]:
    """The built-in locations the user has removed from their depot list (none while it is empty or cannot be read:
    the built-in list is used then)."""
    from rstools import seenrows
    try:
        names, rows = _read_depot_rows(path)
    except OSError:
        return set()
    have = {r.get("TIPLOC", "").strip().upper() for r in rows} - {""}
    return seenrows.read(path) - have if have and "Depot" in names else set()


def ensure_user_depots() -> str:
    """The editable depot list (created from the built-in one on first use, brought up to date afterwards)."""
    path = user_depots_path()
    if not os.path.exists(path):
        from rstools.fsutil import copy_default
        if not copy_default(DEFAULT_DEPOTS, path):
            return DEFAULT_DEPOTS
        from rstools import seenrows
        with contextlib.suppress(OSError):
            seenrows.note(path, [r["TIPLOC"].strip().upper() for r in _read_depot_rows(DEFAULT_DEPOTS)[1]
                                 if r.get("TIPLOC", "").strip()])
    else:
        upgrade_user_depots(path)
    return path


class Depots:
    """Which locations are depots, grouped so every road of one depot counts as that depot (SNGX: Lovers Walk,
    Selhurst, St Leonards, Stewarts Lane; TLGN: Hornsey, Three Bridges, Bedford Cauldwell, Cricklewood).
    The editable depot list wins; a location in the stabling locations list (rstools.statspack.stabling) is never a
    depot; otherwise a location is a depot when its name says so (T&RSMD, TMD, EMUD, Depot, Shed, Traincare)."""

    def __init__(self, table: Dict[str, str], names: Dict[str, str]):
        self.table, self.names = table, names
        self._cache: Dict[str, str] = {}

    @classmethod
    def load(cls, names: Dict[str, str], path: Optional[str] = None) -> "Depots":
        table: Dict[str, str] = {}
        from rstools import csvfile
        own = path or ensure_user_depots()
        for p in (DEFAULT_DEPOTS, own):
            try:
                _headings, rows = csvfile.read(p, what="depot list")
            except OSError:                   # missing, locked or far too large: the other list and the name rules
                continue
            for rec in rows:
                tip, dep = rec.get("TIPLOC", "").upper(), rec.get("Depot", "")
                if tip and not (p != DEFAULT_DEPOTS and _retired(tip, dep)):
                    table[tip] = dep
        for tip in _removed_depots(own):          # (not a depot any more, whatever its name says)
            table[tip] = ""
        from .stabling import keys as stabling_keys
        # sidings and yards (Settings > Stabling locations) are never a depot, whatever the name says; a location
        # listed as a depot stays one. The stabling list is the one beside the depot list (the same data folder)
        beside = os.path.join(os.path.dirname(path), "stabling.csv") if path else None
        for key in stabling_keys(beside):
            table.setdefault(key, "")
        return cls(table, names)

    def depot_of(self, tiploc: str) -> str:
        """The depot a location belongs to ('' if it is not a depot). `tiploc` may also be a location name
        (the TLGN unit diagram print names most locations)."""
        hit = self._cache.get(tiploc)
        if hit is None:
            if tiploc.upper() in self.table:
                hit = self.table[tiploc.upper()]
            else:
                m = _DEPOT_NAME.match(self.names.get(tiploc, tiploc))
                hit = " ".join(m.group("grp").split()).strip(" -") if m else ""
            self._cache[tiploc] = hit
        return hit


def day_diagrams(trent: TrentData, day: int, depot_acts: bool = False) -> List[DayDiagram]:
    """A day's diagrams as the unit reports follow them. depot_acts (5.0.21, the owner's option, off unless
    chosen): a diagram ending at a major depot's own road (DEPOT_ROADS) is taken to have a WASH, CET and FUEL
    there, any the print does not show added at its last time."""
    out = []
    picked, _notes = _pick_diagrams(trent, day)
    for td in picked:
        rows = td.rows
        if not rows:
            continue
        timed = [r for r in rows if (r.dep if r.dep is not None else r.arr) is not None]
        first = next((r for r in rows if r.dep is not None), rows[0])
        last_time = max((cast(int, r.arr if r.arr is not None else r.dep) for r in timed), default=0)
        acts = Counter(r.activity for r in rows if r.activity)
        fuel_times, when = [], first.dep or 0
        done: List[Tuple[str, str, int]] = []
        stops: List[Tuple[str, int, int]] = []
        running = 0
        for i, r in enumerate(rows):         # a FUEL line has no time of its own: the unit's last arrival
            t = r.arr if r.arr is not None else r.dep
            if t is not None:
                when = t
            if r.activity == "FUEL":
                fuel_times.append(when)
            if r.activity in ("WASH", "CET", "FUEL"):
                done.append((r.activity, r.loc, when))
            if r.arr is not None and r.dep is not None and r.dep > r.arr and r.loc:
                stops.append((r.loc, r.arr, r.dep))
            if r.headcode and r.dep is not None and i + 1 < len(rows):
                nxt = rows[i + 1]
                reached = nxt.arr if nxt.arr is not None else nxt.dep
                if reached is not None and reached >= r.dep:
                    running += reached - r.dep
        heads = [r.headcode for r in rows if r.headcode]
        end_road = ""
        for r in reversed(rows):            # the road it stables on: the last one shown at its last location
            if r.loc != rows[-1].loc:
                break
            if r.ap or r.dp:
                end_road = r.ap or r.dp
                break
        assumed = False
        if depot_acts and depot_road(rows[-1].loc):
            for act in ("WASH", "CET", "FUEL"):
                if not acts.get(act):
                    acts[act], assumed = 1, True
                    done.append((act, rows[-1].loc, last_time))
                    if act == "FUEL":
                        fuel_times.append(last_time)
        moves = [i for i, r in enumerate(rows) if r.headcode]
        came = tuple(rows[moves[-1]].positions or [td.number]) if moves else (td.number,)
        left = tuple(rows[moves[0]].positions or [td.number]) if moves else (td.number,)
        out.append(DayDiagram(day, td.key, td.fleet, first.loc, first.dep or 0, rows[-1].loc, last_time,
                              acts.get("WASH", 0), acts.get("CET", 0), acts.get("FUEL", 0), fuel_times,
                              standing=not heads, passenger=any(h[:1] in ("1", "2", "9") for h in heads),
                              running_min=running, stops=stops, done=done, start_road=first.dp,
                              end_road=end_road, number=td.number, came_as=came, left_as=left, assumed=assumed))
    return sorted(out, key=lambda d: (d.fleet, d.key))


def xml_links(attune: Optional[AttuneData]) -> Tuple[Dict[Tuple[int, str], Tuple[int, str]], set, set]:
    """({(day, diagram): (next day, next diagram)}, {(day, diagram) that end 'Stabld'}, days covered)."""
    links: Dict[Tuple[int, str], Tuple[int, str]] = {}
    stabled: Set[Tuple[int, str]] = set()
    covered: Set[int] = set()
    if attune is None:
        return links, stabled, covered
    from .model import on_day
    from rstools.berthing.stays import WEEK, next_note
    for ud in attune.unit_diagrams:
        covered |= ud.days
    runs = {day: on_day(attune.unit_diagrams, day)[0] for day in covered}
    best = {(day, ud.key) for day, uds in runs.items() for ud in uds}
    for day in sorted(covered):
        # the version each reader uses that day (on_day): STP over LTP, so an STP 'Stabld' never keeps the
        # replaced LTP plan's link; of a date split's parts, the one valid longest, as the TRENT diagrams are chosen
        for ud in runs[day]:
            # one note per day code ('HE321 06:45MSX', 'HE321 05:45SO'): the soonest after `day`, as the berthing
            # chart reads them (18 Dec 2026: only the first was read, so Monday to Friday's was missed)
            first = next((n for n in ud.notes if _NEXT.match(n) or n.lower().startswith("stab")), "")
            # (a note whose diagram does not run on its day gives way, as on the berthing chart)
            m, nday = next_note(ud.notes, day, WEEK, lambda d, k: (d, k) in best)
            if first.lower().startswith("stab") and not _NEXT.match(first):
                stabled.add((day, ud.key))
            elif m is not None and nday is not None:
                links[(day, ud.key)] = (nday, f"{m.group(1)}{m.group(2)}")
    return links, stabled, covered


def _closeness(a: str, b: str, depots: Optional["Depots"]) -> Optional[int]:
    """How well a stabling location matches a start location: 0 same place, 1 same depot,
    2 same station area (e.g. BOGNSID / BOGNORR); None if unrelated."""
    if a == b:
        return 0
    if depots is not None:
        da = depots.depot_of(a)
        if da and da == depots.depot_of(b):
            return 1
    return 2 if len(a) >= 4 and a[:4] == b[:4] else None


# The major depots' own roads, where units are sorted out on the ground (the owner, 22 Dec 2026): a unit stabling
# here could form anything the next day, so its cycle ends here unless the XML names its next working (never
# matched by road or inferred). Everywhere else, the depots' sidings included, a unit is paired by the XML's
# next-day number or the road the print shows; with no road shown, only a train that is the only one of its kind
# there is paired, and otherwise the unit's cycle ends there too
DEPOT_ROADS = frozenset({
    "LOVRSWS",                                                      # Lovers Walk T&RSMD
    "SLHRSTD", "SLHDGUL", "SLHDSRX", "SLHDTRB", "SLHDYRD",          # Selhurst T&RSMD and its depot roads
    "STWTTMD",                                                      # Stewarts Lane T&RSMD
    "HRNSYMD", "HRNS176", "HORNSEY E.M.U.D.", "HORNSEY EMUD",       # Hornsey EMUD
    "THBDUTD", "THBDUTE", "THREE BRIDGES UP TL DEPOT",              # Three Bridges TL Up Depot
    "BEDFDCD", "BEDFDWR", "BEDFCW2", "BEDFORD CAULDWELL DEPOT",     # Bedford Cauldwell Depot
})


def depot_road(loc: str) -> bool:
    """True for a major depot's own road (DEPOT_ROADS), where units are never paired but by the XML."""
    return " ".join(loc.split()).upper() in DEPOT_ROADS


def ends_cycle(loc: str, depots: Optional["Depots"], road: Optional[str] = None) -> bool:
    """True where a unit's cycle ends rather than being matched onwards by road: a major depot's own road
    (DEPOT_ROADS), and anywhere the print shows no road (`road` ''). With `road` None (not asked), any depot."""
    if depot_road(loc):
        return True
    if road is None:
        return bool(depots is not None and depots.depot_of(loc))
    return road == ""


def idle_depot(x: DayDiagram, depots: Optional["Depots"]) -> str:
    """The depot where a diagram ends its unit's cycle with no WASH, CET or FUEL shown at any of that depot's
    locations ('' if it does one, ends elsewhere, or stands all day)."""
    if depots is None or x.standing or x.fleet.upper() == "MAINT":
        return ""
    depot = depots.depot_of(x.end_loc)
    if not depot or not ends_cycle(x.end_loc, depots, x.end_road):
        return ""
    return "" if any(depots.depot_of(loc) == depot for _act, loc, _t in x.done) else depot


def _why(src: Tuple[int, str], dest: Tuple[int, str], node, depots: Optional["Depots"], tier: int, cause: str) -> dict:
    """Where and why a link was inferred: the diagram's end location, how well it matches the next start, the cause."""
    a, b = node[src], node[dest]
    names = depots.names if depots is not None else {}
    place = f"{names.get(a.end_loc, a.end_loc)} ({a.end_loc})"
    depot = depots.depot_of(a.end_loc) if depots is not None else ""
    match = ("same location" if tier == 0 else f"same depot ({depot})" if tier == 1 else "same station area")
    if b.start_loc != a.end_loc:
        match += f", next diagram starts at {names.get(b.start_loc, b.start_loc)} ({b.start_loc})"
    return {"day": DAYS[a.day], "diagram": a.key, "fleet": a.fleet, "stabled_at": place,
            "forms": f"{DAYS[b.day]} {b.key}", "match": match, "reason": cause[0].upper() + cause[1:]}


@dataclass
class _Following:
    """What follow_units holds while it links the days' diagrams into units: the diagrams, the XML's next-day
    workings, the links made so far and what is to be reported."""
    days: List[int]
    order: Dict[int, int]
    per_day: Dict[int, List[DayDiagram]]
    node: Dict[Tuple[int, str], DayDiagram]
    links: Dict[Tuple[int, str], Tuple[int, str]]
    stabled: set
    covered: set
    attune: Optional[AttuneData]
    depots: Optional["Depots"]
    succ: Dict[Tuple[int, str], Tuple[Tuple[int, str], str]] = field(default_factory=dict)
    pred: set = field(default_factory=set)
    warnings: List[str] = field(default_factory=list)
    detail: Dict[Tuple[int, str], dict] = field(default_factory=dict)
    ambiguous: Dict[Tuple[int, str], dict] = field(default_factory=dict)
    by_fleet: Dict[int, Dict[str, List[DayDiagram]]] = field(default_factory=dict)
    near: Dict[Tuple[str, str], Optional[int]] = field(default_factory=dict)
    unticked: List[str] = field(default_factory=list)
    inferred: int = 0
    berthed: int = 0
    only: int = 0

    def close(self, a: str, b: str) -> Optional[int]:           # _closeness, worked out once for each pair
        near = self.near
        if (a, b) not in near:
            near[(a, b)] = _closeness(a, b, self.depots)
        return near[(a, b)]

    def cause_of(self, d: int, x: DayDiagram) -> str:
        """Why a diagram has no next-day working, in words for the report."""
        attune = self.attune
        if attune is None or not attune.path:
            return "no Attune XML was given, so there is no next-day working"
        if d not in self.covered:
            return f"the XML has no unit diagrams for {DAY_NAMES[d]}"
        if (d, x.key) in self.stabled:
            return "its diagram ends 'Stabld', so the next working is not named"
        return "the XML and TRENT print give no next-day working for it"

    def free(self, x: DayDiagram, d: int, later: List[int]) -> Tuple[int, List[Tuple[int, DayDiagram]]]:
        """(how near, the diagrams not yet formed that x's unit could form): the nearest day and place first."""
        by_fleet, pred, close = self.by_fleet, self.pred, self.close
        # the nearest day first (nearly all TLGN diagrams end 'Stabld', which does not mean the unit stands for
        # days); on each, the exact place first, then the same depot, then the same area
        for d2 in later if ((d, x.key) in self.stabled or x.standing) else later[:1]:
            for tier in (0, 1, 2):
                found = [(d2, y) for y in by_fleet.get(d2, {}).get(x.fleet, ()) if (d2, y.key) not in pred
                         and close(x.end_loc, y.start_loc) == tier]
                if found:
                    return tier, found
        return 3, []


def follow_units(trent: TrentData, attune: Optional[AttuneData], days: Sequence[int],
                 depots: Optional["Depots"] = None, depot_acts: bool = False):
    """Link the chosen days' diagrams into units. Returns ([UnitWeek], {day: [DayDiagram]}, warnings).
    depot_acts: units ending a day at a major depot are taken as washed, CET'd and fuelled (day_diagrams)."""
    days = sorted(days)
    order = {d: i for i, d in enumerate(days)}
    per_day = {d: day_diagrams(trent, d, depot_acts) for d in days}
    node = {(d, x.key): x for d in days for x in per_day[d]}
    links, stabled, covered = xml_links(attune)
    f = _Following(days, order, per_day, node, links, stabled, covered, attune, depots)
    clashes, missing = _follow_xml(f)
    _settle_clashes(f, clashes, missing)
    _follow_stabling(f)
    _stabling_warnings(f)
    return _unit_weeks(f), per_day, f.warnings


def _follow_xml(f: _Following) -> Tuple[list, list]:
    """The XML's next-day workings made into links, one unit per diagram. Returns (clashes, the workings that
    point to a diagram not in the print)."""
    attune, links, node, order, succ, pred = f.attune, f.links, f.node, f.order, f.succ, f.pred
    missing = []
    clashes = []
    # one unit per diagram: where the XML has two units forming the same diagram (a clash in the plan), the
    # unit from the nearest earlier day keeps the link and the other is reported, never both followed
    gap = lambda item: (order.get(item[1][0], 99) - order.get(item[0][0], 0), item[0])
    # (18 Dec 2026, the owner: split diagrams can form one that runs the whole timetable) two units whose dates
    # never meet are no clash: each forms it on its own dates, and the first keeps the link here
    from rstools.coupling import disjoint
    when: Dict[Tuple[int, str], Tuple[Tuple[str, str], ...]] = defaultdict(tuple)
    for ud in attune.unit_diagrams if attune is not None else ():
        for wd in ud.days:
            when[(wd, ud.key)] += (((ud.start or "")[:10], (ud.end or "")[:10]),)
    formed_by: Dict[Tuple[int, str], Tuple[int, str]] = {}
    for (d, key), target in sorted(links.items(), key=gap):
        if (d, key) in node and d in order:
            if target in node and order.get(target[0], -1) > order[d]:
                if target in pred:
                    first = formed_by[target]
                    if not (when[first] and when[(d, key)] and disjoint(when[first], when[(d, key)])):
                        clashes.append(((d, key), target))
                    continue
                succ[(d, key)] = (target, "XML")
                pred.add(target)
                formed_by[target] = (d, key)
            elif target[0] in order and target not in node:
                missing.append(f"{DAYS[d]} {key} -> {DAYS[target[0]]} {target[1]}")
    return clashes, missing


def _settle_clashes(f: _Following, clashes: list, missing: list) -> None:
    """A clash that is one unit stabling for a day is followed through its stabling diagram; the rest, and the
    workings to a diagram not in the print, are warned of."""
    node, order, succ, pred, depots, detail, warnings = f.node, f.order, f.succ, f.pred, f.depots, f.detail, f.warnings
    # A unit that stables for a day can be named twice: its own note skips to the diagram it works next,
    # while the day in between has a stabling diagram that forms the same diagram (e.g. MO SU852 -> WO SU861,
    # with TO SU860 standing at the same depot all day -> WO SU861). That stabling diagram is the same unit's
    # day, so the chain runs through it. Anything else is a clash in the plan and is reported.
    holder_of = {target: src for src, (target, _how) in succ.items()}
    unresolved = []
    for src, target in clashes:
        holder = holder_of.get(target)
        if (holder is not None and src not in succ and holder not in pred
                and not ends_cycle(node[src].end_loc, depots)
                and order[src[0]] < order[holder[0]] and node[src].fleet == node[holder].fleet
                and _closeness(node[src].end_loc, node[holder].start_loc, depots) in (0, 1)):
            succ[src] = (holder, "inferred")
            pred.add(holder)
            detail[src] = _why(src, holder, node, depots, 0, "the unit stabled for a day, and the diagram standing "
                               "there forms the diagram its own next-day working names")
        else:
            unresolved.append(f"{DAYS[src[0]]} {src[1]} -> {DAYS[target[0]]} {target[1]}")
    if unresolved:
        warnings.append(f"{plural(len(unresolved), 'next-day working')} in the XML "
                        f"{agree(len(unresolved), 'forms', 'form')} a diagram another unit already "
                        f"forms (e.g. {', '.join(unresolved[:6])}) – the unit from the nearer day was followed; "
                        "check the plan.")
    if missing:
        warnings.append(f"{plural(len(missing), 'next-day working')} in the XML "
                        f"{agree(len(missing), 'points', 'point')} to a diagram that is not in the TRENT "
                        f"print (e.g. {', '.join(missing[:6])}) – those units are not followed further.")


def _follow_stabling(f: _Following) -> None:
    """Units the XML does not link onwards, followed day by day by where they stabled."""
    days, per_day, succ, covered, stabled, links = f.days, f.per_day, f.succ, f.covered, f.stabled, f.links
    # days (or diagrams) without an XML link: match where the unit stabled to where a diagram starts. The next-day
    # number is missing there, so a link is only made where one diagram could be formed; when several could be
    # formed the unit is not followed further and is listed for checking.
    by_fleet = f.by_fleet                                       # each day's diagrams by fleet, in order (IMP-18)
    for d2 in days:
        for y in per_day[d2]:
            by_fleet.setdefault(d2, {}).setdefault(y.fleet, []).append(y)
    from .units_berth import match as berth_match
    unticked = f.unticked
    for i, d in enumerate(days[:-1]):
        # only the days straight after this one: over a day that was not chosen, another unit could have come and gone
        later = [n for k, n in enumerate(days[i + 1:], 1) if n == d + k]
        if not later:
            unticked.append(f"{DAY_NAMES[d]} to {DAY_NAMES[days[i + 1]]}")
            continue
        open_ends = [x for x in per_day[d] if (d, x.key) not in succ and not depot_road(x.end_loc)
                     and (d not in covered or (d, x.key) in stabled or (d, x.key) not in links)]
        _pair_by_road(f, d, later, open_ends, berth_match)
        # with no road shown and its train not the only one of its kind, the unit's cycle ends there, as at a depot
        open_ends = [x for x in open_ends if (d, x.key) not in succ and x.end_road]
        # a unit that stands all day (or whose note skips days) can form a diagram on any later day
        _infer_only_choice(f, d, later, open_ends)
        _list_unsure(f, d, later, open_ends)


def _pair_by_road(f: _Following, d: int, later: List[int], open_ends: List[DayDiagram], berth_match) -> None:
    """Day d's stabled trains paired with the next day's by the road they stand on, or as the only one of a kind."""
    per_day, succ, pred = f.per_day, f.succ, f.pred
    # first whole trains, by the siding or platform road they stable on and leave from the next day; then, where
    # either shows no road, a train that is the only one of its kind there, among every train that ended there
    pairs = berth_match([x for x in open_ends if x.end_road],
                        [y for y in per_day[later[0]] if (later[0], y.key) not in pred], roads_only=True)
    ended, formed = {x.key for x, _y, _k in pairs}, {y.key for _x, y, _k in pairs}
    pairs += berth_match([x for x in open_ends if x.key not in ended],
                         [y for y in per_day[later[0]] if (later[0], y.key) not in pred and y.key not in formed])
    for x, y, kind in pairs:
        # (5.0.21) the only train of its kind to stable there and the only one to leave the next day is a sure
        # link (the owner, 22 Dec 2026: only that unit could form it), shown as '>' like a road
        succ[(d, x.key)] = ((later[0], y.key), kind)
        pred.add((later[0], y.key))
        if kind == "berth":
            f.berthed += 1
        else:
            f.only += 1


def _infer_only_choice(f: _Following, d: int, later: List[int], open_ends: List[DayDiagram]) -> None:
    """Links inferred for day d's units that can form one diagram only, which no other unit could only form."""
    node, succ, pred, depots, detail = f.node, f.succ, f.pred, f.depots, f.detail
    changed = True
    while changed:
        changed = False
        single: Dict[Tuple[int, str], List[DayDiagram]] = defaultdict(list)
        for x in open_ends:
            if (d, x.key) in succ:
                continue
            tier, found = f.free(x, d, later)
            if len(found) == 1:
                single[(found[0][0], found[0][1].key)].append(x)
        for _target, claimants in sorted(single.items()):
            if len(claimants) != 1:
                continue                        # two units could only form it: neither is certain
            x = claimants[0]
            tier, found = f.free(x, d, later)
            d2, y = found[0]
            succ[(d, x.key)] = ((d2, y.key), "inferred")
            pred.add((d2, y.key))
            f.inferred += 1
            changed = True
            detail[(d, x.key)] = _why((d, x.key), (d2, y.key), node, depots, tier, f.cause_of(d, x)
                                      + ", and it is the only diagram it can form (next-day number missing)")


def _list_unsure(f: _Following, d: int, later: List[int], open_ends: List[DayDiagram]) -> None:
    """Day d's units that could form more than one diagram, or one another unit could form too, listed for checking."""
    succ, depots, ambiguous = f.succ, f.depots, f.ambiguous
    # the rest could form more than one diagram, or one another unit could form too: listed for checking, the
    # units that stood together and could form the same diagrams as one row (a siding of identical units)
    names = depots.names if depots is not None else {}
    alike: Dict[Tuple[str, str, str, Tuple[Tuple[int, str], ...]], List[DayDiagram]] = defaultdict(list)
    for x in open_ends:
        # (5.0.21, the owner) MAINT units (maintenance moves) are not listed for checking
        if (d, x.key) not in succ and x.fleet.upper() != "MAINT":
            _tier, found = f.free(x, d, later)
            if found:
                alike[(x.end_loc, x.end_road, x.fleet, tuple((d2, y.key) for d2, y in found))].append(x)
    for (loc, road, fleet, found_keys), group in alike.items():
        found_text = (", ".join(f"{DAYS[d2]} {k}" for d2, k in found_keys[:8])
                      + (" ..." if len(found_keys) > 8 else ""))
        if len(group) > 1:
            stood = f"{len(group)} units stable here on road {road}"
            what = (f"{stood} and {plural(len(found_keys), 'diagram')} could be formed from them ({found_text}); "
                    "which unit forms which is not known" if len(found_keys) >= len(group) else
                    f"{stood} but only {plural(len(found_keys), 'diagram')} could be formed from them "
                    f"({found_text}); which unit forms {agree(len(found_keys), 'it', 'them')} is not known")
        elif len(found_keys) > 1:
            what = f"could form {len(found_keys)} diagrams ({found_text})"
        else:
            what = f"could only form {found_text}, but another unit could form it too"
        for x in group:
            ambiguous[(d, x.key)] = {
                "day": DAYS[d], "diagram": x.key, "fleet": fleet,
                "check": "Next-day number missing",
                "where": f"{names.get(loc, loc)} ({loc})" + (f" road {road}" if road else ""),
                "detail": what + f"{DASH}not followed further"}


def _stabling_warnings(f: _Following) -> None:
    """The warnings about units followed, or not followed, without a next-day number."""
    days, covered, attune, warnings, ambiguous = f.days, f.covered, f.attune, f.warnings, f.ambiguous
    unticked, berthed, only, inferred = f.unticked, f.berthed, f.only, f.inferred
    if ambiguous:
        eg = ", ".join(f"{v['day']} {v['diagram']}" for v in list(ambiguous.values())[:6])
        warnings.append(f"{plural(len(ambiguous), 'unit')} {agree(len(ambiguous), 'has', 'have')} no next-day "
                        "number and could form more than one diagram, or "
                        f"the same one as another unit (e.g. {eg}): "
                        f"{agree(len(ambiguous), 'it is', 'they are')} not followed further – see the "
                        "Next-Day Checks tab.")
    if berthed:
        warnings.append(f"{plural(berthed, 'unit')} with no next-day number {agree(berthed, 'was', 'were')} followed "
                        f"by the siding road or platform where {agree(berthed, 'it', 'they')} stabled and the train "
                        "that leaves from it the next day (shown as '>', as from the XML).")
    if only:
        warnings.append(f"{plural(only, 'unit')} with no next-day number and no road shown "
                        f"{agree(only, 'was', 'were')} followed as the only unit of {agree(only, 'its', 'their')} "
                        "kind to stable there and to leave the next day (shown as '>').")
    if unticked:
        warnings.append(f"Units with no next-day number were not followed from {', '.join(unticked)}: the days between "
                        "were not chosen.")
    lacking = [DAY_NAMES[d] for d in days[:-1] if d not in covered]
    if lacking and not inferred and not (attune is not None and attune.path):
        warnings.append("Units are followed by where they stabled, as no XML was given. No link had to be inferred.")
    elif lacking and not (attune is not None and attune.path):
        warnings.append(f"{plural(inferred, 'link')} {agree(inferred, 'was', 'were')} inferred: without an XML, "
                        "units are followed by matching where "
                        "they stabled to where a diagram starts, where only one diagram can be formed (marked "
                        "'inferred'). Add the Attune XML for exact next-day workings.")
    elif lacking:
        warnings.append("The XML has no unit diagrams for " + ", ".join(lacking) + ", so units on those days were "
                        "followed by matching where they stabled to where a diagram starts, where only one diagram "
                        "can be formed (marked 'inferred'). Use an Attune export covering every day for exact "
                        "next-day workings.")
    elif inferred:
        warnings.append(f"{plural(inferred, 'link')} {agree(inferred, 'was', 'were')} inferred from stabling "
                        "locations (diagrams ending 'Stabld' or "
                        "without a next-day working in the XML or TRENT print).")


def _unit_weeks(f: _Following) -> List[UnitWeek]:
    """Each unit's chain of diagrams through the days, with how each link was made, its notes and its checks."""
    days, per_day, node, succ, pred, depots, detail, ambiguous = (f.days, f.per_day, f.node, f.succ, f.pred, f.depots,
                                                                  f.detail, f.ambiguous)
    units = []
    for d in days:
        for x in per_day[d]:
            if (d, x.key) in pred and d != days[0]:
                continue                            # picked up by a unit from an earlier day
            chain, how, at = [x], [], (d, x.key)
            notes: List[dict] = []
            checks: List[dict] = []
            while at in succ and len(chain) < len(days):
                here = at
                at, kind = succ[at]
                chain.append(node[at])
                how.append(kind)
                if kind == "inferred" and here in detail:
                    notes.append(detail[here])
                a_, b_ = node[here], node[at]
                if (a_.standing or b_.standing) and a_.end_loc != b_.start_loc:
                    names = depots.names if depots is not None else {}
                    where = (f"{a_.label} ends at {names.get(a_.end_loc, a_.end_loc)} ({a_.end_loc}) but "
                             f"{b_.label} starts at {names.get(b_.start_loc, b_.start_loc)} ({b_.start_loc})")
                    checks.append({"day": DAYS[a_.day], "diagram": a_.key, "fleet": a_.fleet,
                                   "check": "Berthed in a different place",
                                   "where": f"{names.get(a_.end_loc, a_.end_loc)} ({a_.end_loc})",
                                   "detail": f"{where}{DASH}check the siding"})
            if at in ambiguous:
                checks.append(ambiguous[at])
            elif at not in succ:
                last = node[at]
                depot = idle_depot(last, depots)
                if depot:
                    names = depots.names if depots is not None else {}
                    checks.append({"day": DAYS[last.day], "diagram": last.key, "fleet": last.fleet,
                                   "check": "No WASH, CET or FUEL at the depot",
                                   "where": f"{names.get(last.end_loc, last.end_loc)} ({last.end_loc})",
                                   "detail": f"ends its cycle at {depot} depot with no WASH, CET or FUEL shown "
                                             f"there{DASH}check the depot's work for it is planned"})
            units.append(UnitWeek(chain, how, notes, checks))
    return units


# the reports and fuel, in their own modules: every name is still here too
from .units_fuel import *  # noqa: E402,F403
from .units_report import *  # noqa: E402,F403
from .units_fuel import (_when, _runs, _running_days)  # noqa: E402,F401
from .units_report import (_agg, _by_unit, _chain, _could, _fleet_days, _fleet_heads,  # noqa: E402,F401
                           _fleet_row, _fleet_totals, _hm, _move_type, _period)
