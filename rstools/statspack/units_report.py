"""The unit reports: washes and CETs, inferred links, depot returns and swaps, captive units, fuel,
where washes, CETs and fuel could be done, and the checks (split from units.py, which still gives every name)."""
from __future__ import annotations

import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Collection, Dict, List, Optional, Sequence, Tuple, cast

from rstools.days import DAYS, DAY_NAMES
from .labels import DASH
from .model import round_half_up
from rstools.naming import agree, plural
from .units_fuel import (FUEL_LIMIT, WEEK, RUNNING_DAY_MIN, _when, _runs, fuel_state,  # noqa: F401
                         _running_days, fuel_over)
from .units_model import DayDiagram, UnitWeek  # noqa: F401

if TYPE_CHECKING:
    from .units import Depots


# --------------------------------------------------------------------------- #
# reports
# --------------------------------------------------------------------------- #
@dataclass
class Report:
    name: str                   # tab name (31 characters at most)
    title: str
    headers: List[str]
    rows: List[list]
    kinds: List[str] = field(default_factory=list)     # 'body' / 'total' per row
    note: str = ""              # one line under the title explaining the figures


def _at(minutes: int):
    """A time of day as the pack's other times are kept: a real time in Excel (past 24:00 after midnight)."""
    from .stats import Clock
    return Clock(minutes * 60)


def _hm(minutes: int) -> str:
    from rstools.clock import hhmm
    return hhmm(minutes, ":")


def _chain(u: UnitWeek) -> str:
    out = u.diagrams[0].label
    for d, how in zip(u.diagrams[1:], u.links):
        out += (" >? " if how == "inferred" else " > ") + d.label
    return out


LINK_WORDS = {"XML": "XML", "TRENT": "TRENT", "berth": "Siding or platform",     # how each step was linked
              "only": "Only unit there"}


def _linked(u: UnitWeek) -> str:
    """How the unit's days were linked: 'XML + Siding or platform', '2 inferred' (the guesses counted)."""
    sure = [LINK_WORDS.get(k, k) for k in ("XML", "TRENT", "berth", "only") if k in u.links]
    guessed = u.links.count("inferred")
    return " + ".join(sure + ([f"{guessed} inferred"] if guessed else []))


CHAIN_NOTE = ("Each unit followed through the week: '>' from the next-day working in the XML, where it stabled on "
              "a siding road or platform and the train that leaves from it the next day, or as the only unit of its "
              "kind to stable there and to leave the next day; '>?' inferred (see "
              "Inferred Links). A unit's cycle ends at a depot where the print shows no road, as the depot can "
              "send out any of its units.")


WASH_LIMIT = 3          # a unit should not go more than this many days without a wash
CET_LIMIT = 3           # ... or this many days in passenger service without a CET


def _period(period) -> str:
    """'week' / 'days' / 'timetable' (True and False, from older callers, mean week and days)."""
    return ("week" if period else "days") if isinstance(period, bool) else str(period)


def over_wash_limit(units: List[UnitWeek]) -> List[UnitWeek]:
    return [u for u in units if not u.unchecked and u.wash_gap > WASH_LIMIT]


def over_cet_limit(units: List[UnitWeek]) -> List[UnitWeek]:
    return [u for u in units if not u.unchecked and u.cet_gap > CET_LIMIT]


def wash_cet_reports(units: List[UnitWeek], per_day: Dict[int, List[DayDiagram]], period=True,
                     kinds: Sequence[str] = ("washes", "cets"), possible: bool = False) -> List[Report]:
    """Washes and CETs, each on its own tabs: by diagram or by unit, and by fleet (per day when each day is shown
    separately, for the whole timetable when only the fleet totals are wanted), then the inferred links."""
    period = _period(period)
    out: List[Report] = []
    for kind in ("washes", "cets"):
        if kind not in kinds:
            continue
        word = "Washes" if kind == "washes" else "CETs"
        if period == "week":
            out += [_by_unit(units, kind, possible), _fleet_totals([(u.diagrams[0].fleet, u.washes, u.cets,
                                                           sum(x.fuels for x in u.diagrams)) for u in units],
                                                         "Units", kind)]
        elif period == "days":
            rows, marks = [], []
            for d, diags in per_day.items():
                for x in diags:
                    rows.append([DAYS[d], x.key, x.fleet, x.washes if kind == "washes" else x.cets]
                                + ([x.fuels] if kind == "washes" else []) + [x.end_loc])
                    marks.append("body")
            out += [Report(f"{word} by Diagram", f"{word} by diagram",
                           ["Day", "Diagram", "Fleet", word] + (["Fuel"] if kind == "washes" else []) + ["Ends at"],
                           rows, marks, f"{'WASH and FUEL' if kind == 'washes' else 'CET'} lines on each diagram "
                           "in the TRENT print."), _fleet_days(per_day, kind)]
        else:
            out.append(_fleet_totals([(x.fleet, x.washes, x.cets, x.fuels) for diags in per_day.values()
                                      for x in diags], "Diagrams", kind,
                                     "Every ticked day together: each diagram on each day counts once."))
    if period == "week" and out:
        out.append(inferred_links(units))
    return out


def _could(u: UnitWeek, act: str) -> str:
    found = u.could.get(act, [])
    return "; ".join(found[:3]) + (f" (+{len(found) - 3} more)" if len(found) > 3 else "")


def _by_unit(units: List[UnitWeek], kind: str, possible: bool = False) -> Report:
    rows = []
    for u in sorted(units, key=lambda u: (u.diagrams[0].fleet, u.diagrams[0].day, u.diagrams[0].key)):
        first = u.diagrams[0]
        linked = _linked(u)
        if kind == "washes":
            gap = u.wash_gap
            rows.append([first.label, first.fleet, len(u.diagrams), u.washes, sum(x.fuels for x in u.diagrams), gap,
                         "OK" if gap <= WASH_LIMIT or u.unchecked else f"More than {WASH_LIMIT} days without a wash"]
                        + ([_could(u, "WASH")] if possible else []) + [_chain(u), linked])
        else:
            gap = u.cet_gap
            rows.append([first.label, first.fleet, len(u.diagrams), u.cets, gap,
                         "OK" if gap <= CET_LIMIT or u.unchecked
                         else f"More than {CET_LIMIT} days in service without a CET"]
                        + ([_could(u, "CET")] if possible else []) + [_chain(u), linked])
    extra = ["Could be added at"] if possible else []
    if kind == "washes":
        late = over_wash_limit(units)
        note = (CHAIN_NOTE + " A unit should not go more than "
                f"{WASH_LIMIT} days without a wash"
                + (f": {plural(len(late), 'unit')} {agree(len(late), 'does', 'do')}." if late else ": none do.")
                + " MAINT units, and units that do not run on any day followed, are not held to the limit."
                + (" A unit followed from Monday to Sunday is taken as repeating (Washes: carry over the week): the "
                   "days without a wash at its end run on into its start." if any(u.carry for u in units) else "")
                + DEPOT_NOTE * _assumed(units))
        return Report("Washes by Unit", "Washes per unit",
                      ["Unit (first diagram)", "Fleet", "Days", "Washes", "Fuel", "Days without a wash (most)",
                       f"Wash every {WASH_LIMIT} days"] + extra + ["Diagrams worked", "Linked by"], rows,
                      ["body"] * len(rows), note)
    late_cet = over_cet_limit(units)
    return Report("CETs by Unit", "CETs per unit",
                  ["Unit (first diagram)", "Fleet", "Days", "CETs", "Days in service without a CET (most)",
                   f"CET every {CET_LIMIT} days"] + extra + ["Diagrams worked", "Linked by"], rows,
                  ["body"] * len(rows),
                  CHAIN_NOTE + " MAINT units, and units that do not run on any day followed, are not held to the "
                  "limit. Only days in passenger service count towards the limit: a "
                  f"unit should not go more than {CET_LIMIT} days in service without a CET"
                  + (f": {plural(len(late_cet), 'unit')} "
                     f"{agree(len(late_cet), 'does', 'do')}." if late_cet else ": none do.")
                  + DEPOT_NOTE * _assumed(units))


DEPOT_NOTE = (" A unit ending its day at a major depot is taken as washed, CET'd and fuelled there (the depot "
              "option), where the TRENT print does not show it.")


def _assumed(units: List[UnitWeek]) -> bool:
    return any(d.assumed for u in units for d in u.diagrams)


def inferred_links(units: List[UnitWeek]) -> Report:
    """Every link made by matching where a unit stabled to where a diagram starts, with where and why."""
    rows = [[n["day"], n["diagram"], n["fleet"], n["stabled_at"], n["forms"], n["match"], n["reason"]]
            for u in units for n in u.inferred]
    return Report("Inferred Links", "Links inferred from where units stabled",
                  ["Day", "Diagram", "Fleet", "Stabled at", "Forms", "Matched on", "Why it was inferred"], rows,
                  ["body"] * len(rows), "Nothing is inferred where the XML names the next working, or where the "
                  "unit stabled on a siding road or platform the print shows and one train of its kind leaves from "
                  "it the next day.")


def _agg(items) -> Dict[str, List[int]]:
    agg: Dict[str, List[int]] = defaultdict(lambda: [0, 0, 0, 0, 0, 0])
    for fleet, w, c, f in items:
        a = agg[fleet]
        a[0] += 1
        a[1] += w
        a[2] += c
        a[3] += f
        a[4] += 0 if w else 1
        a[5] += 0 if c else 1
    return agg


def _fleet_row(label: str, a: List[int], kind: str) -> list:
    n, w, c, f, nw, nc = a
    if kind == "washes":
        return [label, n, w, f, round_half_up(w / n) if n else 0, nw]
    return [label, n, c, round_half_up(c / n) if n else 0, nc]


def _fleet_heads(what: str, kind: str) -> List[str]:
    one = what[:-1].lower()
    return (["Fleet", what, "Washes", "Fuel", f"Washes per {one}", f"{what} with no wash"] if kind == "washes"
            else ["Fleet", what, "CETs", f"CETs per {one}", f"{what} with no CET"])


def _fleet_totals(items, what: str, kind: str = "washes", note: str = "") -> Report:
    agg = _agg(items)
    rows: List[list] = [_fleet_row(fl, a, kind) for fl, a in sorted(agg.items())]
    total = [sum(a[i] for a in agg.values()) for i in range(6)]
    rows.append(_fleet_row("Total", total, kind))
    word = "Washes" if kind == "washes" else "CETs"
    return Report(f"{word} by Fleet", f"{word} by fleet", _fleet_heads(what, kind), rows,
                  ["body"] * (len(rows) - 1) + ["total"], note)


def _fleet_days(per_day: Dict[int, List[DayDiagram]], kind: str) -> Report:
    """By fleet for each day: a block per day (fleets, then the day's total), then the total for all the days."""
    word = "Washes" if kind == "washes" else "CETs"
    rows: List[list] = []
    marks: List[str] = []
    every = []
    for d, diags in per_day.items():
        items = [(x.fleet, x.washes, x.cets, x.fuels) for x in diags]
        every += items
        agg = _agg(items)
        for fl, a in sorted(agg.items()):
            rows.append([DAY_NAMES[d], *_fleet_row(fl, a, kind)])
            marks.append("body")
        total = [sum(a[i] for a in agg.values()) for i in range(6)]
        rows.append([DAY_NAMES[d], *_fleet_row("Day total", total, kind)])
        marks.append("total")
    agg = _agg(every)
    rows.append(["All days", *_fleet_row("Total", [sum(a[i] for a in agg.values()) for i in range(6)], kind)])
    marks.append("total")
    return Report(f"{word} by Fleet", f"{word} by fleet, each day",
                  ["Day"] + _fleet_heads("Diagrams", kind), rows, marks)


MOVE_TYPES = ("Return", "Swap", "Leaves depot", "Back to depot", "Away from depot")


def _move_type(a: str, b: str) -> str:
    if a and b:
        return "Return" if a == b else "Swap"
    return "Leaves depot" if a else ("Back to depot" if b else "Away from depot")


def depot_reports(per_day: Dict[int, List[DayDiagram]], depots: Depots, names: Dict[str, str]) -> List[Report]:
    rows: List[list] = []
    counts: Dict[int, Counter] = defaultdict(Counter)
    pairs: Counter = Counter()
    for d, diags in per_day.items():
        for x in diags:
            a, b = depots.depot_of(x.start_loc), depots.depot_of(x.end_loc)
            kind = _move_type(a, b)
            counts[d][kind] += 1
            if kind in ("Return", "Swap"):
                pairs[(a, b)] += 1
            rows.append([DAYS[d], x.key, x.fleet, kind, names.get(x.start_loc, x.start_loc), _at(x.start_min),
                         a or "-", names.get(x.end_loc, x.end_loc), _at(x.end_min), b or "-"])
    order = {k: i for i, k in enumerate(MOVE_TYPES)}
    # returns and swaps first, then depot departures / arrivals, diagrams away from any depot last
    rows.sort(key=lambda r: (r[3] == "Away from depot", DAYS.index(r[0]), order[r[3]], r[2], r[1]))
    summary: List[list] = [[DAY_NAMES[d], *[counts[d][k] for k in MOVE_TYPES], sum(counts[d].values())]
                           for d in per_day]
    summary.append(["Total", *[sum(r[i + 1] for r in summary) for i in range(len(MOVE_TYPES) + 1)]])
    pair_rows = [[a, b, "Return" if a == b else "Swap", n] for (a, b), n in sorted(pairs.items())]
    return [
        Report("Depot Moves by Diagram", "Depot returns and swaps by diagram",
               ["Day", "Diagram", "Fleet", "Type", "Starts at", "Departs", "Start depot", "Ends at", "Arrives",
                "End depot"], rows, ["body"] * len(rows),
               "Return: starts and ends at the same depot. Swap: starts at one depot and ends at another."),
        Report("Depot Moves by Day", f"Depot returns and swaps{DASH}summary", ["Day", *MOVE_TYPES, "Diagrams"],
               summary, ["body"] * (len(summary) - 1) + ["total"]),
        Report("Depot Moves by Depot", "Returns and swaps by depot", ["From depot", "To depot", "Type", "Diagrams"],
               pair_rows, ["body"] * len(pair_rows)),
    ]


def captive_reports(units: List[UnitWeek], per_day: Dict[int, List[DayDiagram]], depots: Depots,
                    names: Dict[str, str], week: bool, days: Sequence[int]) -> List[Report]:
    def at_depot(x: DayDiagram) -> bool:
        return bool(depots.depot_of(x.start_loc) or depots.depot_of(x.end_loc))
    rows: List[list]
    if not week:
        rows = [[DAYS[d], x.key, x.fleet, names.get(x.start_loc, x.start_loc), names.get(x.end_loc, x.end_loc)]
                for d, diags in per_day.items() for x in diags if not at_depot(x)]
        return [Report("Captive Diagrams", "Diagrams that neither start nor end at a depot",
                       ["Day", "Diagram", "Fleet", "Starts at", "Ends at"], rows, ["body"] * len(rows),
                       "A unit on these diagrams does not visit a depot that day; run for the whole week to see "
                       "which units are captive for the entire week.")]
    rows = []
    for u in units:
        if any(at_depot(x) for x in u.diagrams):
            continue
        full = len(u.diagrams) == len(days)
        if not full and len(u.diagrams) < 2:
            continue                                # a single day says nothing about a whole week
        rows.append([u.diagrams[0].label, u.diagrams[0].fleet, len(u.diagrams), "Yes" if full else "Part week",
                     _chain(u), " / ".join(names.get(x.end_loc, x.end_loc) for x in u.diagrams)])
    rows.sort(key=lambda r: (r[3] != "Yes", r[1], r[0]))
    return [Report("Captive Units", f"Captive units{DASH}never start or end at a depot all week",
                   ["Unit (first diagram)", "Fleet", "Days", "Whole week", "Diagrams worked", "Stables at"],
                   rows, ["body"] * len(rows),
                   "Units followed with the next-day workings that do not start or end any diagram at a depot. "
                   "'Part week': the unit could only be followed for part of the week.")]


def fuel_reports(units: List[UnitWeek], diesel: Collection[str], days: Sequence[int],
                 possible: bool = False) -> List[Report]:
    """Each diesel unit (e.g. the 171s) followed through the week: is it fuelled at least every 48 hours?
    A unit followed for the whole week is taken to repeat weekly, so the gap from its last fuel to its
    first fuel the next week counts too. For a unit followed for part of the week, the time before its
    first fuel and after its last fuel is measured from the start of its first diagram / to the end of
    its last, and marked 'part week'. A long gap only counts as a problem if the unit really runs for two or
    more days of it (a unit that mostly stands is marked 'mostly stationary')."""
    rows, kinds = [], []
    for u in sorted(units, key=lambda u: (u.diagrams[0].fleet, u.diagrams[0].day, u.diagrams[0].key)):
        first = u.diagrams[0]
        if first.fleet not in diesel:
            continue
        fuels, gaps, whole, over, real = fuel_state(u, days)
        worst = max(gaps)
        result = ("No fuel all week" if not fuels and whole and real else "No fuel" if not fuels and real else
                  f"Over 48 hours ({plural(len(real), 'gap')})" if real else
                  "Over 48 hours, but mostly stationary" if over else "OK")
        rows.append([first.label, first.fleet, len(u.diagrams), "Whole week" if whole else "Part week", len(fuels),
                     f"{worst[0] // 60}:{worst[0] % 60:02d}", _running_days(u, worst), _when(worst[1]),
                     _when(worst[2]), result] + ([_could(u, "FUEL")] if possible else []) + [_chain(u)])
        kinds.append("body")
    rows.sort(key=lambda r: (r[9] == "OK", r[1], r[0]))      # problems first
    bad = sum(1 for r in rows if r[9] != "OK")
    title = "Diesel units fuelled at least every 48 hours"
    if rows:
        title += f"{DASH}{bad} of {plural(len(rows), 'unit')} {agree(bad, 'needs', 'need')} checking"
    return [Report("Fuel Check (171s)", title,
                   ["Unit (first diagram)", "Fleet", "Days", "Followed for", "Fuels", "Longest gap (h:mm)",
                    "Days running in the gap", "Gap from", "Gap to", "Result"]
                   + (["Could be added at"] if possible else []) + ["Diagrams worked"], rows, kinds,
                   "Fuel times are the arrival before each FUEL line in the TRENT print. Whole week: the unit is "
                   "taken to repeat weekly, so the gap from its last fuel to its first fuel the next week is "
                   "included. Part week: gaps before the first fuel and after the last are measured from the "
                   "start of its first diagram / to the end of its last, so check those units across the "
                   "week boundary. A gap over 48 hours is a problem only if the unit really runs (moves for two "
                   "hours or more) on at least two days of it, else it is marked 'mostly stationary'."
                   + DEPOT_NOTE * _assumed(units))]


# --------------------------------------------------------------------------- #
# where a WASH, CET or FUEL could be added
# --------------------------------------------------------------------------- #
ACTIVITIES = ("WASH", "CET", "FUEL")
FALLBACK_STOP = {"WASH": 20, "CET": 30, "FUEL": 30}     # minutes, where no stop length is known for a location


def activity_places(per_day: Dict[int, List[DayDiagram]],
                    diesel: Collection[str]) -> Dict[Tuple[str, str], Optional[int]]:
    """{(activity, location): the shortest stop at which it is already done there, or None if not known}.
    FUEL is only learned from diesel units."""
    found: Dict[Tuple[str, str], Optional[int]] = {}
    for diags in per_day.values():
        for x in diags:
            for act, loc, t in x.done:
                if act == "FUEL" and x.fleet not in diesel:
                    continue
                key = (act, loc)
                found.setdefault(key, None)
                stop = next((b - a for (l2, a, b) in x.stops if l2 == loc and a <= t <= b), None)
                if stop is not None and (found[key] is None or stop < cast(int, found[key])):
                    found[key] = stop
    return found


def opportunities(u: UnitWeek, act: str, places: Dict[Tuple[str, str], Optional[int]]):
    """Stops of the unit's diagrams where `act` is done by other units but not by this one: (diagram, location,
    arrives, departs, stop length, shortest stop where done)."""
    out = []
    for x in u.diagrams:
        for loc, a, b in x.stops:
            key = (act, loc)
            if key not in places:
                continue
            need = places[key]
            if b - a < (need if need is not None else FALLBACK_STOP[act]):
                continue
            if any(a2 == act and l2 == loc and a <= t <= b for a2, l2, t in x.done):
                continue
            out.append((x, loc, a, b, b - a, need))
    return out


def attach_possible(units: List[UnitWeek], per_day: Dict[int, List[DayDiagram]], diesel: Collection[str],
                    days: Sequence[int], names: Dict[str, str], mode: str = "every") -> List[Report]:
    """Where each unit could have a WASH, CET (and FUEL, for diesel units) added: noted on the unit (`could`) and
    listed on one tab. mode: 'every' unit, only units 'over' a limit, or 'off'."""
    if mode == "off":
        return []
    places = activity_places(per_day, diesel)
    rows: List[list] = []
    for u in units:
        first = u.diagrams[0]
        over = {"WASH": not u.unchecked and u.wash_gap > WASH_LIMIT, "CET": not u.unchecked and u.cet_gap > CET_LIMIT,
                "FUEL": first.fleet in diesel and fuel_over(u, days)}
        for act in ACTIVITIES:
            if act == "FUEL" and first.fleet not in diesel:
                continue
            if mode == "over" and not over[act]:
                continue
            found = opportunities(u, act, places)
            u.could[act] = [f"{names.get(loc, loc)} {DAYS[x.day]} {_hm(a)}-{_hm(b)}" for x, loc, a, b, _n, _s in found]
            for x, loc, a, b, length, need in found:
                rows.append([first.label, DAYS[x.day], x.key, x.fleet, act, names.get(loc, loc), _at(a), _at(b),
                             length, "-" if need is None else need, "Yes" if over[act] else "No"])
    rows.sort(key=lambda r: (r[10] != "Yes", r[3], r[0], DAYS.index(r[1]), r[6]))
    return [Report("Possible Washes, CETs, Fuel", "Places where a WASH, CET or FUEL could be added",
                   ["Unit (first diagram)", "Day", "Diagram", "Fleet", "Activity", "Location", "Arrives", "Departs",
                    "Stop (min)", "Shortest stop where done there (min)", "Unit over its limit"], rows,
                   ["body"] * len(rows),
                   "Stops at a location where the TRENT print does this activity, long enough (at least the shortest "
                   "stop where it is done there; "
                   + ", ".join(f"{a} {m} min" for a, m in FALLBACK_STOP.items())
                   + " where that is not known), where this unit does not. Check that it can be done there before "
                   "adding it. FUEL: diesel units only. " + ("Only units over a limit are listed."
                                                           if mode == "over" else "Every unit is listed."))]


CHECK_ORDER = ("Next-day number missing", "Berthed in a different place", "No WASH, CET or FUEL at the depot")


def checks_report(units: List[UnitWeek]) -> List[Report]:
    """Next-day numbers that are missing where more than one diagram could be formed (units that stood together and
    could form the same diagrams on one row), berths (standing diagrams) in a different place from where the unit
    arrived or leaves for, and units ending their cycle at a depot with no WASH, CET or FUEL shown there."""
    groups: Dict[Tuple[str, str, str, str, str], List[str]] = {}
    for u in units:
        for c in u.checks:
            key = (c["day"], c["check"], c.get("where", ""), c["fleet"], c["detail"])
            keys = groups.setdefault(key, [])
            if c["diagram"] not in keys:
                keys.append(c["diagram"])
    if not groups:
        return []
    order = {c: i for i, c in enumerate(CHECK_ORDER)}
    rows = [[day, ", ".join(sorted(keys, key=_diagram_order)), fleet, check, where, detail]
            for (day, check, where, fleet, detail), keys in sorted(
                groups.items(), key=lambda kv: (order.get(kv[0][1], 9), DAYS.index(kv[0][0]), kv[0][2], kv[0][3],
                                                _diagram_order(kv[1][0])))]
    return [Report("Next-Day Checks", "Next-day workings to check",
                   ["Day", "Diagram", "Fleet", "Check", "Location", "Detail"], rows, ["body"] * len(rows),
                   "Where the XML gives no next-day number, a unit is followed by the siding road or platform it "
                   "stables on, or else only where it could form one diagram; units that stood together and could "
                   "form the same diagrams share a row. A unit that stands all day is followed to the diagram that "
                   "leaves where it stands. A unit ending its cycle at a depot should have its WASH, CET or FUEL "
                   "shown there.")]


def _diagram_order(key: str) -> Tuple[str, int, str]:
    """BI2 before BI10."""
    m = re.match(r"^([A-Z]*)(\d*)(.*)$", key)
    return (m.group(1), int(m.group(2) or 0), m.group(3)) if m else (key, 0, "")
