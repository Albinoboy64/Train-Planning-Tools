"""Why a date split is there: what changes between two parts of a timetable (rstools.datesplit), diagram by
diagram and weekday by weekday, its cause where it is a summer timetable or leaf fall (else blank), and the area it
touches (the routes and places of the trains changed).

Made from plain Versions, so the berthing chart's Attune XML (from_xml) and the Stats Pack's TRENT print
(from_trent) are read the same way."""
from __future__ import annotations

import datetime as _dt
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

from rstools.days import weekdays_text

from rstools import datesplit as DS
from rstools.naming import plural


@dataclass(frozen=True)
class Leg:
    """A train a unit works: its headcode, where it runs from and to, its times (seconds; arr None when not
    known) and how many units are in it."""
    train: str
    origin: str
    dest: str
    dep: Optional[int]
    arr: Optional[int]
    units: int = 1
    coupled: Tuple[str, ...] = ()       # the diagrams it runs with, front first


@dataclass(frozen=True)
class Version:
    """A version of a unit diagram: its key (depot and number), the weekdays and dates it runs, its unit type and
    its trains."""
    key: str
    days: frozenset
    start: Optional[_dt.date]
    end: Optional[_dt.date]
    fleet: str
    legs: Tuple[Leg, ...]
    notes: Tuple[str, ...] = ()         # Attune's notes (next-day workings, stabling)

    def what(self) -> tuple:
        return (self.fleet, self.legs, self.notes)


@dataclass
class Change:
    """What changes from one part to another: counted in diagram-days (a diagram on one weekday) and in trains
    (distinct headcodes)."""
    slots: int = 0                  # diagram-days that differ
    diagrams: int = 0               # diagrams with a day that differs
    weekdays: Tuple[int, ...] = ()  # the weekdays they run on
    started: int = 0                # diagram-days only in the later part
    stopped: int = 0                # diagram-days only in the earlier part
    added: int = 0                  # trains (headcodes) only in the later part
    removed: int = 0
    retimed: int = 0                # trains in both with other times
    longer: int = 0                 # of those, with a longer running time (a minute or more)
    shorter: int = 0
    minutes: float = 0.0            # the usual (median) change of running time of the trains retimed, in minutes
    shift: float = 0.0              # the usual (median) change of departure time
    renumbered: int = 0             # the same run under another headcode
    rerouted: int = 0               # the same headcode from or to somewhere else
    formation: int = 0              # the same train with more or fewer units
    fewer_units: int = 0            # of those, with fewer
    units: int = 0                  # diagram-days with another unit type
    coupling: int = 0               # trains run with other diagrams (the same number of units)
    notes: int = 0                  # diagram-days whose trains are the same and only their notes change
    routes: List[Tuple[str, int]] = field(default_factory=list)   # 'Brighton – Victoria', trains changed
    places: List[Tuple[str, int]] = field(default_factory=list)   # the places most of the changes touch
    cause: str = ""

    def what(self) -> str:
        """'312 trains retimed (280 with longer running times, usually +2 min); 4 added; 2 taken out': the
        biggest change first."""
        bits: List[Tuple[int, str]] = []
        if self.retimed:
            s = f"{plural(self.retimed, 'train')} retimed"
            if self.longer or self.shorter:
                more = []
                if self.longer:
                    more.append(f"{self.longer} with longer running times")
                if self.shorter:
                    more.append(f"{self.shorter} with shorter")
                s += " (" + ", ".join(more) + (f", usually {self.minutes:+.0f} min" if round(self.minutes) else "")
                s += ")"
            bits.append((self.retimed, s))
        for n, word in ((self.added, "added"), (self.removed, "taken out"), (self.renumbered, "renumbered"),
                        (self.rerouted, "running from or to somewhere else")):
            if n:
                bits.append((n, f"{plural(n, 'train')} {word}"))
        if self.formation:
            bits.append((self.formation, f"{plural(self.formation, 'train')} with "
                         + ("fewer" if self.fewer_units * 2 > self.formation else "more" if not self.fewer_units
                            else "more or fewer") + " units"))
        if self.coupling:
            bits.append((self.coupling, f"{plural(self.coupling, 'train')} coupled with other diagrams"))
        if self.units:
            bits.append((self.units, f"{plural(self.units, 'diagram-day')} with another unit type"))
        if self.notes:
            bits.append((self.notes, f"{plural(self.notes, 'diagram-day')} with only other notes (next-day "
                                     "workings or stabling)"))
        if self.started:
            bits.append((self.started, f"{plural(self.started, 'diagram-day')} starting"))
        if self.stopped:
            bits.append((self.stopped, f"{plural(self.stopped, 'diagram-day')} stopping"))
        bits.sort(key=lambda b: -b[0])                      # (stable: equal counts keep this order)
        return "; ".join(t for _n, t in bits) if bits else "Nothing that runs changes"

    def area(self, most: int = 3) -> str:
        """'Mainly Brighton – Victoria (12), Littlehampton – Bognor Regis (8); around Haywards Heath, Three Bridges'"""
        out = []
        if self.routes:
            out.append("Mainly " + ", ".join(f"{r} ({n})" for r, n in self.routes[:most]))
        if self.places:
            out.append("around " + ", ".join(p for p, _n in self.places[:most]))
        return "; ".join(out)

    def days_text(self) -> str:
        return weekdays_text(self.weekdays)




def from_xml(xmls) -> List[Version]:
    """The LTP unit diagrams of Attune XMLs (rstools.berthing.xmlread) as Versions; STP and draft versions make no
    date split (rstools.berthing.engine._long_term)."""
    from rstools.statspack.model import plan_rank
    out = []
    for x in xmls:
        for d in x.diagrams:
            if plan_rank(d.plan) > plan_rank("LTP"):
                continue
            legs = tuple(Leg(m.train.upper(), m.origin, m.dest, m.dep, m.arr, max(len(m.coupled), 1),
                             tuple(m.coupled)) for m in d.moves)
            out.append(Version(d.key, frozenset(d.days), DS.parse(d.start), DS.parse(d.end), d.fleet, legs,
                               tuple(d.notes)))
    return out


def from_trent(trent) -> List[Version]:
    """A TRENT print's LTP unit diagrams (rstools.statspack.trent) as Versions: each run of rows under one
    headcode a train, from its first row's place to the next row's."""
    out = []
    for d in trent.diagrams:
        if d.plan.upper() != "LTP":
            continue
        rows = d.rows
        legs = []
        i = 0
        while i < len(rows):
            hc = rows[i].headcode
            if not hc:
                i += 1
                continue
            j = i
            while j + 1 < len(rows) and rows[j + 1].headcode == hc:
                j += 1
            end = rows[j + 1] if j + 1 < len(rows) else rows[j]
            dep, arr = rows[i].dep, end.arr if end.arr is not None else end.dep
            legs.append(Leg(hc.upper(), rows[i].loc, end.loc, None if dep is None else dep * 60,
                            None if arr is None else arr * 60, max(len(rows[i].positions), 1),
                            tuple(rows[i].positions)))
            i = j + 1
        start = _dt.datetime.strptime(d.start, "%d/%m/%Y").date() if d.start else None
        end_d = _dt.datetime.strptime(d.end, "%d/%m/%Y").date() if d.end else None
        out.append(Version(d.key, frozenset(d.days), start, end_d, d.fleet, tuple(legs)))
    return out


def slots(versions: Sequence[Version], span: DS.Span, days: Optional[Iterable[int]] = None
          ) -> Dict[Tuple[str, int], Tuple[tuple, ...]]:
    """(diagram key, weekday) -> the versions that run in `span` (its core, Span.shown) on that weekday, by what
    they are; only the weekdays `days` (default: the span's own)."""
    want = set(days) if days is not None else span.shown().weekdays()
    out: Dict[Tuple[str, int], List[tuple]] = defaultdict(list)
    for v in versions:
        for wd in v.days & want:
            if DS.runs_in(DS.Dated(v.start, v.end, frozenset({wd}), v.key), span):
                out[(v.key, wd)].append(v.what())
    return {k: tuple(sorted(w, key=repr)) for k, w in out.items()}


def _match(old: Sequence[Leg], new: Sequence[Leg]):
    """Pairs of the same train in two versions (by headcode, else by the same run within half an hour: a train
    renumbered), and the trains of each left over."""
    pairs, left_new = [], list(new)
    left_old = []
    for o in old:
        n = next((x for x in left_new if x.train == o.train), None)
        if n is not None:
            pairs.append((o, n, False))
            left_new.remove(n)
        else:
            left_old.append(o)
    still = []
    for o in left_old:
        n = next((x for x in left_new if x.origin == o.origin and x.dest == o.dest and o.dep is not None
                  and x.dep is not None and abs(x.dep - o.dep) <= 1800), None)
        if n is not None:
            pairs.append((o, n, True))
            left_new.remove(n)
        else:
            still.append(o)
    return pairs, still, left_new


def compare(versions: Sequence[Version], a: DS.Span, b: DS.Span, name: Callable[[str], str] = lambda t: t
            ) -> Change:
    """What changes from part `a` to part `b`, on the weekdays both have, and its cause (cause)."""
    days = a.shown().weekdays() & b.shown().weekdays()
    sa, sb = slots(versions, a, days), slots(versions, b, days)
    c = Change()
    keys = sorted(k for k in set(sa) | set(sb) if sa.get(k) != sb.get(k))
    c.slots = len(keys)
    c.diagrams = len({k for k, _wd in keys})
    c.weekdays = tuple(sorted({wd for _k, wd in keys}))
    added, removed, retimed, longer, shorter, renum, rerouted, form, fewer, coupling = (set() for _ in range(10))
    run_change: List[float] = []
    shifts: List[float] = []
    routes: Dict[Tuple[str, str], set] = defaultdict(set)
    places: Dict[str, set] = defaultdict(set)

    def touch(leg: Leg, *where: str) -> None:
        routes[(leg.origin, leg.dest)].add(leg.train)
        for p in where or (leg.origin, leg.dest):
            if p:
                places[p].add(leg.train)
    for k in keys:
        old, new = sa.get(k), sb.get(k)
        if not old:
            c.started += 1
        if not new:
            c.stopped += 1
        of = [w[0] for w in old or ()]
        nf = [w[0] for w in new or ()]
        if old and new and sorted(of) != sorted(nf):
            c.units += 1
        ol = [leg for w in old or () for leg in w[1]]
        nl = [leg for w in new or () for leg in w[1]]
        if old and new and sorted(of) == sorted(nf) and ol == nl:
            c.notes += 1
            continue
        pairs, gone, came = _match(ol, nl)
        for leg in gone:
            removed.add(leg.train)
            touch(leg)
        for leg in came:
            added.add(leg.train)
            touch(leg)
        for o, n, renumbered in pairs:
            touched = False
            if renumbered:
                renum.add(n.train)
                touched = True
            if (o.origin, o.dest) != (n.origin, n.dest):
                rerouted.add(n.train)
                touched = True
                touch(n, o.origin, o.dest, n.origin, n.dest)
            elif (o.dep, o.arr) != (n.dep, n.arr):
                retimed.add(n.train)
                touched = True
                if o.dep is not None and n.dep is not None:
                    shifts.append((n.dep - o.dep) / 60)
                if None not in (o.dep, o.arr, n.dep, n.arr):
                    delta = ((n.arr - n.dep) - (o.arr - o.dep)) / 60
                    run_change.append(delta)
                    if delta >= 1:
                        longer.add(n.train)
                    elif delta <= -1:
                        shorter.add(n.train)
            if o.units != n.units:
                form.add(n.train)
                touched = True
                if n.units < o.units:
                    fewer.add(n.train)
            elif o.coupled != n.coupled:
                coupling.add(n.train)
                touched = True
            if touched:
                touch(n)
    c.added, c.removed, c.retimed = len(added), len(removed), len(retimed)
    c.longer, c.shorter, c.renumbered, c.rerouted = len(longer), len(shorter), len(renum), len(rerouted)
    c.formation, c.fewer_units, c.coupling = len(form), len(fewer), len(coupling)
    moved = [x for x in run_change if x]
    c.minutes = statistics.median(moved) if moved else 0.0
    sh = [x for x in shifts if x]
    c.shift = statistics.median(sh) if sh else 0.0
    c.routes = [(f"{name(o)} – {name(d)}", len(t)) for (o, d), t in
                sorted(routes.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:5] if o and d]
    c.places = [(name(p), len(t)) for p, t in sorted(places.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:5]]
    c.cause = cause(c, b)
    return c


# The only causes named (the owner's choice, 15 Dec 2026): a part that lies within these dates (month, day) and
# changes as such a timetable does. Anything else leaves the cause blank and shows only the facts.
SUMMER = ((7, 10), (9, 15))         # 10 July to 15 September: fewer or shorter trains
LEAF_FALL = ((9, 15), (12, 20))     # 15 September to 20 December: longer running times


def _within(span: DS.Span, first: Tuple[int, int], last: Tuple[int, int]) -> bool:
    """Whether the dates a part shows lie within `first` to `last` (month, day) of one year."""
    s = span.shown()
    return (s.start.year == s.end.year and first <= (s.start.month, s.start.day)
            and (s.end.month, s.end.day) <= last)


def cause(c: Change, part: DS.Span) -> str:
    """The cause of a change into `part`: *Summer timetable* for a part within 10 July to 15 September with
    fewer or shorter trains, *Leaf fall* for one within 15 September to 20 December with longer running times,
    else blank (the facts are in Change.what)."""
    if not c.slots:
        return ""
    if _within(part, *SUMMER) and (c.removed > c.added or c.fewer_units * 2 > c.formation > 0):
        return "Summer timetable"
    if (_within(part, *LEAF_FALL) and c.longer >= 3 and c.longer >= c.shorter * 2
            and c.longer * 3 >= c.retimed):
        return "Leaf fall"
    return ""


def period_names(spans: Sequence[DS.Span], causes: Dict[str, str]) -> Dict[str, str]:
    """Names for a timetable's periods from their causes (`causes`: by Span.dates()): *Summer*, *Leaf fall*, and the
    others by the one beside them: *Pre-summer*, *Post-summer*, *Pre-leaf fall*... Two that would share a name have
    their dates after it; none has one where no cause is known."""
    known = {"Summer timetable": "Summer", "Leaf fall": "Leaf fall"}
    named = [known.get(causes.get(s.dates(), ""), "") for s in spans]
    out: Dict[str, str] = {}
    for i, s in enumerate(spans):
        before = next((n for n in reversed(named[:i]) if n), "")
        after = next((n for n in named[i + 1:] if n), "")
        name = named[i] or (f"Post-{before.lower()}" if before else f"Pre-{after.lower()}" if after else "")
        if name:
            out[s.dates()] = name
    count = Counter(out.values())
    return {dates: v if count[v] == 1 else f"{v} ({dates})" for dates, v in out.items()}


def details(versions: Sequence[Version], spans: Sequence[DS.Span], name: Callable[[str], str] = lambda t: t
            ) -> Dict[str, Change]:
    """Each part's Change from the main part (datesplit.main), by its dates; the main part has none."""
    if len(spans) < 2:
        return {}
    main = DS.main(spans)
    return {s.dates(): compare(versions, main, s, name) for s in spans if s != main}


def main_cause(versions: Sequence[Version], spans: Sequence[DS.Span]) -> Dict[str, str]:
    """The main part's own cause, by its dates, from the part before it (else the one after it): details compares the
    others with it and so has none for it (5.0.91: a leaf fall longer than the parts before it was *Post-summer*)."""
    if len(spans) < 2:
        return {}
    main = DS.main(spans)
    at = list(spans).index(main)
    return {main.dates(): compare(versions, spans[at - 1 if at else 1], main).cause}


def steps(versions: Sequence[Version], spans: Sequence[DS.Span], name: Callable[[str], str] = lambda t: t
          ) -> List[Tuple[DS.Span, Change]]:
    """Each part's Change from the part before it (the first part has none); a part whose diagrams go back to an
    earlier part's says so as its cause: *Back to the main part*, or *Back to the diagrams of* that part."""
    out = []
    for i in range(1, len(spans)):
        c = compare(versions, spans[i - 1], spans[i], name)
        j = _back_to(versions, spans, i)
        if j is not None:
            c.cause = ("Back to the main part" if spans[j] == DS.main(spans)
                       else f"Back to the diagrams of {spans[j].label()}")
        out.append((spans[i], c))
    return out


def _back_to(versions: Sequence[Version], spans: Sequence[DS.Span], i: int) -> Optional[int]:
    """The earlier part (before the one before part `i`) whose versions most of part i's changed diagram-days go
    back to (two in three or more, of a change of more than a few: the end of a summer, say); None if none."""
    prev, here = spans[i - 1], spans[i]
    days = prev.shown().weekdays() & here.shown().weekdays()
    sp, sh = slots(versions, prev, days), slots(versions, here, days)
    changed = [k for k in set(sp) | set(sh) if sp.get(k) != sh.get(k) and sh.get(k)]
    if len(changed) < 3:
        return None
    for j in range(i - 2, -1, -1):
        sj = slots(versions, spans[j], days & spans[j].shown().weekdays())
        same = sum(1 for k in changed if sj.get(k) == sh.get(k) and sj.get(k) != sp.get(k))
        if same * 3 >= len(changed) * 2:
            return j
    return None


def names_for(xmls=()) -> Callable[[str], str]:
    """TIPLOC -> place name: the XMLs' own names first, then the app's TIPLOC list, else the TIPLOC."""
    from rstools.timetable.base import load_tiplocs
    own: Dict[str, str] = {}
    for x in xmls:
        own.update({k: v for k, v in (getattr(x, "locations", {}) or {}).items() if v})
    try:
        known = load_tiplocs()
    except Exception:                       # names only help: the TIPLOC itself will do
        known = {}

    def name(t: str) -> str:
        return own.get(t) or known.get(t) or t
    return name


def patterns(versions: Sequence[Version], spans: Sequence[DS.Span]) -> List[Tuple[str, int, int, str]]:
    """How the diagrams run across the parts: for each pattern ('A A B B A', a letter for each version of a
    diagram-day, '–' where it does not run, nothing where the part has no such weekday: a short part), how many
    diagram-days and diagrams follow it and on which weekdays. Most common first."""
    has = [s.shown().weekdays() for s in spans]
    per: Dict[Tuple[str, int], List[str]] = {}
    for v in versions:
        for wd in v.days:
            per.setdefault((v.key, wd), ["–" if wd in has[i] else "" for i in range(len(spans))])
    seen: Dict[Tuple[str, int], Dict[tuple, str]] = defaultdict(dict)
    for i, s in enumerate(spans):
        for slot, what in slots(versions, s).items():
            letters = seen[slot]
            per[slot][i] = letters.setdefault(what, "ABCDEFGHIJ"[min(len(letters), 9)])
    count: Counter = Counter()
    keys: Dict[str, set] = defaultdict(set)
    days: Dict[str, set] = defaultdict(set)
    for (k, wd), row in per.items():
        if all(c in ("–", "") for c in row):
            continue                                    # (runs in none of the parts)
        pat = " ".join(row)
        count[pat] += 1
        keys[pat].add(k)
        days[pat].add(wd)
    return [(p, n, len(keys[p]), weekdays_text(days[p])) for p, n in count.most_common()]
