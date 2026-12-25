"""One way of comparing two versions of a train: what changed between them (added, removed, retimed and by how
much, rerouted or turned short, platforms, stop pattern, formation, unit type, renumbered).

A train is read as the LTP unit diagrams of a part of a date split work it (rstools.berthing.engine.versions): its
headcode, its calls from the Attune XML's train version (where it stops, its times and platforms), how many units
it runs with and their unit types. The date splits report's Train changes and crew tabs compare each part with the
main part; the change summary, the change check and the delay check use the same comparison."""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from rstools.naming import plural
from rstools.clock import clock as _hhmm

Name = Callable[[str], str]

# What changed, in the order they are listed
ADDED, REMOVED, RENUMBERED = "Added", "Removed", "Renumbered"
RETIMED, REROUTED, SHORT, LONGER = "Retimed", "Rerouted", "Turned short", "Runs further"
PLATFORMS, STOPS, FORMATION, UNIT_TYPE = "Platforms", "Stops", "Formation", "Unit type"
ORDER = (ADDED, REMOVED, RENUMBERED, RETIMED, REROUTED, SHORT, LONGER, PLATFORMS, STOPS, FORMATION, UNIT_TYPE)


@dataclass(frozen=True)
class Stop:
    """A call of a train: where, its times (seconds; None when not given), its platform and whether it stops."""
    loc: str
    arr: Optional[int]
    dep: Optional[int]
    plat: str = ""
    stops: bool = True


@dataclass(frozen=True)
class Run:
    """A train as it runs in one part on one weekday."""
    headcode: str
    calls: Tuple[Stop, ...]
    units: int = 1                      # units in the train (the most along it)
    fleets: Tuple[str, ...] = ()        # their unit types
    # each unit's type, front first, where it runs with the most units ('377/4', '387/1'); not compared: carried
    # for the change summary's words
    formation: Tuple[str, ...] = field(default=(), compare=False)

    @property
    def origin(self) -> str:
        return self.calls[0].loc if self.calls else ""

    @property
    def dest(self) -> str:
        return self.calls[-1].loc if self.calls else ""

    @property
    def dep(self) -> Optional[int]:
        return self.calls[0].dep if self.calls else None

    @property
    def arr(self) -> Optional[int]:
        return self.calls[-1].arr if self.calls else None

    def same_run(self, other: "Run") -> bool:
        """The same journey at the same times (a renumbered train): where it runs and when."""
        return [(c.loc, c.arr, c.dep) for c in self.calls] == [(c.loc, c.arr, c.dep) for c in other.calls]


@dataclass(frozen=True)
class Change:
    """What changed in a train between two parts: each kind with its detail, in ORDER."""
    headcode: str
    kinds: Tuple[Tuple[str, str], ...]
    run: Run                             # the train as it runs in the later part (the earlier one when removed)
    was: Optional[Run] = None            # ... and in the earlier part (None when added)

    def what(self) -> str:
        return ", ".join(k for k, _d in self.kinds)

    def detail(self) -> str:
        return "; ".join(d for _k, d in self.kinds if d)


def stops_of(calls) -> Tuple[Stop, ...]:
    """A train version's calls (rstools.stationbook.Call) as Stops."""
    return tuple(Stop(c.loc, c.arr, c.dep, c.plat or "", bool(c.stops)) for c in calls)


def _calls(train, move) -> Tuple[Stop, ...]:
    """The calls of a diagram's move from its train version (rstools.stationbook.Call), else its ends alone."""
    if train is not None and train.calls:
        return stops_of(train.calls)
    return (Stop(move.origin, None, move.dep), Stop(move.dest, move.arr, None))


def runs(xmls, span, weekday: int) -> List[Run]:
    """The trains the LTP unit diagrams of a part (engine.versions) work on a weekday (0 = Monday), one Run for
    each train version, with its units and unit types."""
    from rstools.berthing import engine
    found: Dict[Tuple[str, str], dict] = {}
    got_versions = engine.versions(span, xmls)
    fleet_of = {d.key: d.fleet for ds in got_versions.values() for d in ds if weekday in d.days}
    for _key, diagrams in sorted(got_versions.items()):
        for d in diagrams:
            if weekday not in d.days:
                continue
            trains = xmls[d.source].trains if d.source < len(xmls) else {}
            for m in d.moves:
                got = found.setdefault((m.key, m.train), {"move": m, "train": trains.get(m.key), "units": 1,
                                                          "fleets": set(), "formation": (d.fleet,)})
                if len(m.coupled) > len(got["formation"]):
                    got["formation"] = tuple(fleet_of.get(k, d.fleet) for k in m.coupled)
                got["units"] = max(got["units"], len(m.coupled) or 1)
                got["fleets"].add(d.fleet)
    out = [Run(hc, _calls(g["train"], g["move"]), g["units"], tuple(sorted(g["fleets"])), g["formation"])
           for (_k, hc), g in found.items()]
    return sorted(out, key=lambda r: (r.headcode, r.dep if r.dep is not None else -1, r.origin))


def _mins(secs: int) -> str:
    """'+3 min', '-0.5 min' (Attune times go in half minutes)."""
    return f"{round(secs / 30) / 2:+g} min"


def first_calls(run: Run) -> Dict[str, Stop]:
    """Each place's first call in a run, in running order."""
    out: Dict[str, Stop] = {}
    for c in run.calls:
        out.setdefault(c.loc, c)
    return out


def stop_changes(a: Run, b: Run) -> Tuple[List[str], List[str]]:
    """The places a train now calls at, and no longer calls at (passing them still), its ends left out."""
    first_a, first_b = first_calls(a), first_calls(b)
    ends = {a.origin, a.dest, b.origin, b.dest}
    stop_a = {loc for loc, c in first_a.items() if c.stops and loc not in ends}
    stop_b = {loc for loc, c in first_b.items() if c.stops and loc not in ends}
    return ([loc for loc in first_b if loc in stop_b - stop_a and loc in first_a],
            [loc for loc in first_a if loc in stop_a - stop_b and loc in first_b])


def platform_changes(a: Run, b: Run) -> List[Tuple[str, str, str]]:
    """Each place both call at whose platform changed: (place, platform before, platform after)."""
    first_a, first_b = first_calls(a), first_calls(b)
    return [(loc, first_a[loc].plat, first_b[loc].plat) for loc in first_b
            if loc in first_a and first_a[loc].plat and first_b[loc].plat and first_a[loc].plat != first_b[loc].plat]


def compare(a: Run, b: Run, name: Name = lambda t: t) -> List[Tuple[str, str]]:
    """What changed from `a` to `b` (the same train in two parts): each kind (ORDER) with its detail."""
    out: List[Tuple[str, str]] = []
    first_a, first_b = first_calls(a), first_calls(b)
    both = [loc for loc in first_b if loc in first_a]
    shifts = []
    for loc in both:
        ca, cb = first_a[loc], first_b[loc]
        for ta, tb in ((ca.dep, cb.dep), (ca.arr, cb.arr)):
            if ta is not None and tb is not None and ta != tb:
                shifts.append((tb - ta, loc))
                break
    if shifts:
        start = next(((s, loc) for s, loc in shifts if loc == both[0]), None)
        most = max(shifts, key=lambda s: (abs(s[0]), -both.index(s[1])))
        bits = []
        if start is not None:
            bits.append(f"{_mins(start[0])} from {name(start[1])}")
        if start is None or most[0] != start[0]:
            bits.append(f"{'up to ' if start is not None else ''}{_mins(most[0])} at {name(most[1])}")
        out.append((RETIMED, ", ".join(bits)))
    if (a.origin, a.dest) != (b.origin, b.dest):
        locs_a, locs_b = {c.loc for c in a.calls}, {c.loc for c in b.calls}
        kind = SHORT if locs_b < locs_a else LONGER if locs_a < locs_b else REROUTED
        out.append((kind, f"{name(b.origin)} – {name(b.dest)}, was {name(a.origin)} – {name(a.dest)}"))
    elif [c.loc for c in a.calls] != [c.loc for c in b.calls]:
        gone = [loc for loc in first_a if loc not in first_b]
        new = [loc for loc in first_b if loc not in first_a]
        out.append((REROUTED, "; ".join(([f"now via {', '.join(name(x) for x in new[:3])}"] if new else [])
                                        + ([f"not via {', '.join(name(x) for x in gone[:3])}"] if gone else []))))
    plats = [f"{name(loc)} {now} (was {was})" for loc, was, now in platform_changes(a, b)]
    if plats:
        out.append((PLATFORMS, ", ".join(plats[:3]) + (f" and {len(plats) - 3} more" if len(plats) > 3 else "")))
    added, dropped = stop_changes(a, b)
    if added or dropped:
        out.append((STOPS, "; ".join(([f"now calls at {', '.join(name(x) for x in added[:3])}"] if added else [])
                                     + ([f"no longer calls at {', '.join(name(x) for x in dropped[:3])}"]
                                        if dropped else []))))
    if a.units != b.units:
        out.append((FORMATION, f"{plural(b.units, 'unit')} (was {a.units})"))
    if a.fleets != b.fleets:
        out.append((UNIT_TYPE, f"{', '.join(b.fleets)} (was {', '.join(a.fleets)})"))
    return out


def pairs(before: Sequence[Run], after: Sequence[Run]) -> Tuple[List[Tuple[Run, Run]], List[Run], List[Run]]:
    """The runs of each headcode paired in order of departure; those left over are removed and added. Where one
    side has more runs of a headcode than the other, runs with the same ends are paired first, nearest in time,
    and only the rest in order (audit 5: with the morning 2A01 taken off, the morning was paired with the evening
    one and reported rerouted, and the evening one removed)."""
    by_a: Dict[str, List[Run]] = defaultdict(list)
    by_b: Dict[str, List[Run]] = defaultdict(list)
    for r in before:
        by_a[r.headcode].append(r)
    for r in after:
        by_b[r.headcode].append(r)
    paired, gone, new = [], [], []
    for hc in sorted(set(by_a) | set(by_b)):
        xs, ys = by_a.get(hc, []), by_b.get(hc, [])
        if len(xs) != len(ys) and xs and ys:
            matched = _same_ends(xs, ys)
            xs = [x for x in xs if all(x is not m[0] for m in matched)]
            ys = [y for y in ys if all(y is not m[1] for m in matched)]
            got = matched + list(zip(xs, ys))
            order = {id(x): i for i, x in enumerate(by_a[hc])}
            paired += sorted(got, key=lambda ab: order[id(ab[0])])
        else:
            paired += list(zip(xs, ys))
        gone += xs[len(ys):]
        new += ys[len(xs):]
    return paired, gone, new


def _same_ends(xs: Sequence[Run], ys: Sequence[Run]) -> List[Tuple[Run, Run]]:
    """Runs of one headcode with the same origin and destination, paired nearest in departure time first."""
    def gap(a: Run, b: Run) -> int:
        return abs((a.dep or 0) - (b.dep or 0))
    options = sorted(((gap(a, b), i, j) for i, a in enumerate(xs) for j, b in enumerate(ys)
                      if (a.origin, a.dest) == (b.origin, b.dest)))
    used_a: set = set()
    used_b: set = set()
    out = []
    for _gap, i, j in options:
        if i not in used_a and j not in used_b:
            used_a.add(i)
            used_b.add(j)
            out.append((xs[i], ys[j]))
    return out


def changes(before: Sequence[Run], after: Sequence[Run], name: Name = lambda t: t) -> List[Change]:
    """Every train that changed between two parts' runs on one weekday: added, removed, renumbered (a run that
    is the same journey at the same times under another headcode) or changed (compare)."""
    paired, gone, new = pairs(before, after)
    out = [Change(b.headcode, tuple(kinds), b, a) for a, b in paired for kinds in [compare(a, b, name)] if kinds]
    for b in list(new):
        a = next((g for g in gone if g.same_run(b)), None)
        if a is not None:
            gone.remove(a)
            new.remove(b)
            out.append(Change(b.headcode, ((RENUMBERED, f"was {a.headcode}"),) + tuple(compare(a, b, name)), b, a))
    out += [Change(r.headcode, ((ADDED, ""),), r) for r in new]
    out += [Change(r.headcode, ((REMOVED, ""),), r, r) for r in gone]
    return sorted(out, key=lambda c: (c.headcode, c.run.dep if c.run.dep is not None else -1))


def matched(before: Sequence[Run], after: Sequence[Run], name: Name = lambda t: t
            ) -> List[Tuple[Optional[Run], Optional[Run], Tuple[Tuple[str, str], ...]]]:
    """Every run of either side beside the one it is on the other (None: only one side has it), with what changed.
    The same journey at the same times under the same headcode is matched first, then under another: a line of trains
    each given the next one's headcode would otherwise be paired by headcode, half an hour apart. The rest are paired
    as in `changes`."""
    def start(r: Run) -> int:
        return r.dep if r.dep is not None else -1

    def way(r: Run) -> tuple:
        return (r.headcode, *((c.loc, c.dep if c.dep is not None else c.arr) for c in r.calls))
    before, after = sorted(before, key=start), sorted(after, key=start)       # (paired in the order given)
    out: List[Tuple[Optional[Run], Optional[Run], Tuple[Tuple[str, str], ...]]] = []
    for skip in (0, 1):
        waiting: Dict[tuple, List[Run]] = defaultdict(list)
        for r in after:
            waiting[way(r)[skip:]].append(r)
        left, used = [], set()
        for a in before:
            same = waiting.get(way(a)[skip:])
            if same:
                b = same.pop(0)
                used.add(id(b))
                renumbered = ((RENUMBERED, f"was {a.headcode}"),) if skip else ()
                out.append((a, b, (*renumbered, *compare(a, b, name))))
            else:
                left.append(a)
        before, after = left, [b for b in after if id(b) not in used]
    paired, gone, new = pairs(before, after)
    out += [(a, b, tuple(compare(a, b, name))) for a, b in paired]
    return out + [(a, None, ((REMOVED, ""),)) for a in gone] + [(None, b, ((ADDED, ""),)) for b in new]


@dataclass(frozen=True)
class Row:
    """A train's change in a part, on the weekdays it changes the same way."""
    headcode: str
    days: Tuple[int, ...]
    origin: str
    dest: str
    dep: str
    what: str
    detail: str
    change: Optional[Change] = field(default=None, compare=False)     # (one weekday's: its runs, for the crew tabs)


def part_rows(xmls, main, part, name: Name = lambda t: t, days: Optional[Iterable[int]] = None,
              runs_of: Optional[Callable[[object, int], List[Run]]] = None) -> List[Row]:
    """Every train that changes from the main part to `part`, on the weekdays both have (or `days`), each
    change once with the weekdays it happens on; `runs_of(span, weekday)`: the runs, if already worked out."""
    get = runs_of or (lambda span, wd: runs(xmls, span, wd))
    common = part.shown().weekdays() & main.shown().weekdays()
    if days is not None:
        common &= set(days)
    key = lambda c: (c.headcode, name(c.run.origin), name(c.run.dest), _hhmm(c.run.dep), c.what(),
                     c.detail())
    return [Row(k[0], wds, k[1], k[2], k[3], k[4], k[5], c)
            for k, c, wds in grouped(lambda wd: get(main, wd), lambda wd: get(part, wd), common, key, name)]


def grouped(before_of: Callable[[int], Sequence[Run]], after_of: Callable[[int], Sequence[Run]],
            days: Iterable[int], key: Callable[[Change], tuple],
            name: Name = lambda t: t) -> List[Tuple[tuple, Change, Tuple[int, ...]]]:
    """Every train that changes, weekday by weekday (`changes`), each change once with the weekdays it happens on
    the same way (`key`): (key, the first weekday's change, the weekdays)."""
    seen: Dict[tuple, List[int]] = {}
    first: Dict[tuple, Change] = {}
    for wd in sorted(set(days)):
        for c in changes(before_of(wd), after_of(wd), name):
            k = key(c)
            seen.setdefault(k, []).append(wd)
            first.setdefault(k, c)
    return [(k, first[k], tuple(v)) for k, v in seen.items()]


def counts(rows: Iterable[Row]) -> Dict[str, int]:
    """How many trains (rows) changed in each way, in ORDER."""
    got: Dict[str, int] = defaultdict(int)
    for r in rows:
        for k in r.what.split(", "):
            got[k] += 1
    return {k: got[k] for k in ORDER if got[k]}
