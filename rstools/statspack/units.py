"""Following units through the week: washes and CETs, depot returns / swaps, captive units.

Each day's diagrams (from the TRENT print: start / end location and its WASH, CET and FUEL
lines) are linked into physical units with the next-day workings in the Attune XML - the note at
the end of each unit diagram, e.g. 'BI20 04+29ThO (F)'. For a day the XML does not cover (or a
diagram that ends 'Stabld'), a unit is matched to a diagram starting where it stabled, on the
same fleet; those links are marked 'inferred' so they can be checked.
"""
from __future__ import annotations

import os
import re
from collections import Counter, defaultdict
from typing import Dict, List, Optional, Sequence, Set, Tuple, cast

from .attune import AttuneData
from rstools.days import DAYS, DAY_NAMES
from .fleet import user_fleet_path
from .labels import DASH
from .model import _pick_diagrams
from .trent import TrentData
from rstools.naming import agree, plural
from rstools.csvfile import text

from .units_model import DayDiagram, UnitWeek  # noqa: F401  (kept here too)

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
    them take the built-in values, and built-in locations missing from it are added. Rows the user changed are
    kept. Written atomically; True if the file was rewritten."""
    from rstools import limits
    from rstools.fsutil import atomic_path
    try:
        limits.check_size(path, "SETTINGS_CSV_MAX_BYTES", "depot list")
        names, rows = _read_depot_rows(path)
        dnames, drows = _read_depot_rows(DEFAULT_DEPOTS)
    except OSError:
        return False
    if not names or "TIPLOC" not in names:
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
        add_rows(moved, beside)
        listed = keys(beside)
        kept = [r for r in moved if r["TIPLOC"].upper() not in listed]    # could not be written there: kept here
        out += [{"TIPLOC": r["TIPLOC"], "Depot": "", "Operator": r["Operator"]} for r in kept]
    have = {r.get("TIPLOC", "").strip().upper() for r in out}
    for tip, r in builtin.items():
        if tip not in have:
            out.append(dict(r))
            changed = True
    if not changed:
        return False
    fields = names + [n for n in dnames if n not in names]
    try:
        with atomic_path(path) as tmp, open(tmp, "x", encoding="utf-8-sig", newline="") as fh:
            fh.write(text(fields, out))
    except OSError:
        return False
    return True


def ensure_user_depots() -> str:
    """The editable depot list (created from the built-in one on first use, brought up to date afterwards)."""
    path = user_depots_path()
    if not os.path.exists(path):
        from rstools.fsutil import copy_default
        if not copy_default(DEFAULT_DEPOTS, path):
            return DEFAULT_DEPOTS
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
        for p in (DEFAULT_DEPOTS, path or ensure_user_depots()):
            try:
                _headings, rows = csvfile.read(p, what="depot list")
            except OSError:                   # missing, locked or far too large: the other list and the name rules
                continue
            for rec in rows:
                tip, dep = rec.get("TIPLOC", "").upper(), rec.get("Depot", "")
                if tip and not (p != DEFAULT_DEPOTS and _retired(tip, dep)):
                    table[tip] = dep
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


def day_diagrams(trent: TrentData, day: int) -> List[DayDiagram]:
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
        out.append(DayDiagram(day, td.key, td.fleet, first.loc, first.dep or 0, rows[-1].loc, last_time,
                              acts.get("WASH", 0), acts.get("CET", 0), acts.get("FUEL", 0), fuel_times,
                              standing=not heads, passenger=any(h[:1] in ("1", "2", "9") for h in heads),
                              running_min=running, stops=stops, done=done))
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
    for day in sorted(covered):
        # the version each reader uses that day (on_day): STP over LTP, so an STP 'Stabld' never keeps the
        # replaced LTP plan's link; of a date split's parts, the one valid longest, as the TRENT diagrams are chosen
        for ud in on_day(attune.unit_diagrams, day)[0]:
            # one note per day code ('HE321 06:45MSX', 'HE321 05:45SO'): the soonest after `day`, as the berthing
            # chart reads them (18 Dec 2026: only the first was read, so Monday to Friday's was missed)
            first = next((n for n in ud.notes if _NEXT.match(n) or n.lower().startswith("stab")), "")
            m, nday = next_note(ud.notes, day, WEEK)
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


# Depots that do whatever the units need: a unit stabling here could form anything the next day, so its cycle
# ends here unless the XML or TRENT print names its next working (never inferred)
CYCLE_END_DEPOTS = frozenset({"Lovers Walk", "Stewarts Lane", "Selhurst"})
_CYCLE_END_TIPLOCS = frozenset({"LOVRSWS", "STWTTMD", "STWTBS", "SLHRSTD", "SLHRSTF", "SLHDGUL", "SLHDSRX",
                                "SLHDTRB", "SLHDYRD"})


def ends_cycle(loc: str, depots: Optional["Depots"]) -> bool:
    """True where a unit's cycle ends rather than being inferred onwards (Lovers Walk, Stewarts Lane, Selhurst)."""
    if depots is not None:
        return depots.depot_of(loc) in CYCLE_END_DEPOTS
    return loc.upper() in _CYCLE_END_TIPLOCS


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


def follow_units(trent: TrentData, attune: Optional[AttuneData], days: Sequence[int],
                 depots: Optional["Depots"] = None):
    """Link the chosen days' diagrams into units. Returns ([UnitWeek], {day: [DayDiagram]}, warnings)."""
    days = sorted(days)
    order = {d: i for i, d in enumerate(days)}
    per_day = {d: day_diagrams(trent, d) for d in days}
    node = {(d, x.key): x for d in days for x in per_day[d]}
    links, stabled, covered = xml_links(attune)
    succ: Dict[Tuple[int, str], Tuple[Tuple[int, str], str]] = {}
    pred = set()
    warnings: List[str] = []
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
    # A unit that stables for a day can be named twice: its own note skips to the diagram it works next,
    # while the day in between has a stabling diagram that forms the same diagram (e.g. MO SU852 -> WO SU861,
    # with TO SU860 standing at the same depot all day -> WO SU861). That stabling diagram is the same unit's
    # day, so the chain runs through it. Anything else is a clash in the plan and is reported.
    holder_of = {target: src for src, (target, _how) in succ.items()}
    detail: Dict[Tuple[int, str], dict] = {}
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
    # days (or diagrams) without an XML link: match where the unit stabled to where a diagram starts. The next-day
    # number is missing there, so a link is only made where one diagram could be formed; when several could be
    # formed the unit is not followed further and is listed for checking.
    inferred = 0
    ambiguous: Dict[Tuple[int, str], dict] = {}
    by_fleet: Dict[int, Dict[str, List[DayDiagram]]] = {}      # each day's diagrams by fleet, in order (IMP-18)
    for d2 in days:
        for y in per_day[d2]:
            by_fleet.setdefault(d2, {}).setdefault(y.fleet, []).append(y)
    near: Dict[Tuple[str, str], Optional[int]] = {}

    def close(a: str, b: str) -> Optional[int]:                 # _closeness, worked out once for each pair
        if (a, b) not in near:
            near[(a, b)] = _closeness(a, b, depots)
        return near[(a, b)]
    for i, d in enumerate(days[:-1]):
        later = days[i + 1:]
        open_ends = [x for x in per_day[d] if (d, x.key) not in succ and not ends_cycle(x.end_loc, depots)
                     and (d not in covered or (d, x.key) in stabled or (d, x.key) not in links)]
        # a unit that stands all day (or whose note skips days) can form a diagram on any later day

        def free(x: DayDiagram, d: int = d, later: List[int] = later) -> Tuple[int, List[Tuple[int, DayDiagram]]]:
            for tier in (0, 1, 2):                  # exact place first, then same depot, then same area
                for d2 in later if ((d, x.key) in stabled or x.standing) else later[:1]:
                    found = [(d2, y) for y in by_fleet.get(d2, {}).get(x.fleet, ()) if (d2, y.key) not in pred
                             and close(x.end_loc, y.start_loc) == tier]
                    if found:
                        return tier, found
            return 3, []
        changed = True
        while changed:
            changed = False
            single: Dict[Tuple[int, str], List[DayDiagram]] = defaultdict(list)
            for x in open_ends:
                if (d, x.key) in succ:
                    continue
                tier, found = free(x)
                if len(found) == 1:
                    single[(found[0][0], found[0][1].key)].append(x)
            for _target, claimants in sorted(single.items()):
                if len(claimants) != 1:
                    continue                        # two units could only form it: neither is certain
                x = claimants[0]
                tier, found = free(x)
                d2, y = found[0]
                succ[(d, x.key)] = ((d2, y.key), "inferred")
                pred.add((d2, y.key))
                inferred += 1
                changed = True
                if attune is None or not attune.path:
                    cause = "no Attune XML was given, so there is no next-day working"
                elif d not in covered:
                    cause = f"the XML has no unit diagrams for {DAY_NAMES[d]}"
                elif (d, x.key) in stabled:
                    cause = "its diagram ends 'Stabld', so the next working is not named"
                else:
                    cause = "the XML and TRENT print give no next-day working for it"
                detail[(d, x.key)] = _why((d, x.key), (d2, y.key), node, depots, tier,
                                          cause + ", and it is the only diagram it can form (next-day number missing)")
        for x in open_ends:
            if (d, x.key) in succ:
                continue
            tier, found = free(x)
            if found:
                names = depots.names if depots is not None else {}
                what = (f"could form {len(found)} diagrams: " if len(found) > 1 else
                        "could only form ")
                ambiguous[(d, x.key)] = {
                    "day": DAYS[d], "diagram": x.key, "fleet": x.fleet, "check": "Next-day number missing",
                    "detail": f"stabled at {names.get(x.end_loc, x.end_loc)} ({x.end_loc}); {what}"
                              + ", ".join(f"{DAYS[d2]} {y.key}" for d2, y in found[:8])
                              + (" ..." if len(found) > 8 else "")
                              + ("" if len(found) > 1 else ", but another unit could form it too")
                              + f"{DASH}not followed further, check"}
    if ambiguous:
        eg = ", ".join(f"{v['day']} {v['diagram']}" for v in list(ambiguous.values())[:6])
        warnings.append(f"{plural(len(ambiguous), 'unit')} {agree(len(ambiguous), 'has', 'have')} no next-day "
                        "number and could form more than one diagram, or "
                        f"the same one as another unit (e.g. {eg}): "
                        f"{agree(len(ambiguous), 'it is', 'they are')} not followed further – see the "
                        "Next-Day Checks tab.")
    lacking = [DAY_NAMES[d] for d in days[:-1] if d not in covered]
    if lacking and not (attune is not None and attune.path):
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
                                   "check": "Berthed in a different place", "detail": f"{where}{DASH}check the siding"})
            if at in ambiguous:
                checks.append(ambiguous[at])
            units.append(UnitWeek(chain, how, notes, checks))
    return units, per_day, warnings


# the reports and fuel, in their own modules: every name is still here too
from .units_fuel import *  # noqa: E402,F401,F403
from .units_report import *  # noqa: E402,F401,F403
from .units_fuel import (_when, _runs, _running_days)  # noqa: E402,F401
from .units_report import (_agg, _by_unit, _chain, _could, _fleet_days, _fleet_heads,  # noqa: E402,F401
                           _fleet_row, _fleet_totals, _hm, _move_type, _period)
