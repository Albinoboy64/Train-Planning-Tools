"""The date splits report's crew tabs: what each part of a timetable means for the crew diagrams.

- Parts crews can share: parts whose trains run alike (only the unit diagrams differ), so one set of crew diagrams
  covers them.
- What splits a crew diagram: trains retimed at relief points, formation, unit type, next-day working and activity
  changes, counted for each part.
- Unit starts and finishes: diagrams whose first departure, last arrival or stabling place changes.
- Crew turns: each train that changes, with the turns (drivers, on-board staff) that work it in the crew prints,
  and those that only prepare it, marked prep, attach to it or assist with it (and, when asked for, detach, berth,
  dispose of or immobilise it).
- Crew rules after the change: turns whose connections or breaks a retimed train shortens, or whose sign-on or
  sign-off moves.
- Route knowledge: trains that run somewhere new, with the depots whose turns work them and that work no other
  train through those places.
- Crew turn splits: each crew turn printed as more than one version, by days or dates, and what differs
  (rstools.crew.turnsplits).

The last four use the crew prints read under Settings > Crew rules (rstools.crew: the relief points and each
turn's trains worked, kept in the data folder only); without them those tabs say so."""
from __future__ import annotations

import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from rstools import trainchange as TC
from rstools.clock import clock, work_secs
from rstools.days import weekdays_text
from rstools.naming import plural

Name = Callable[[str], str]
SHORT_CONNECTION = 5 * 60           # a connection between two trains worked left shorter than this is flagged


@dataclass
class Crew:
    """The crew prints' data the tabs use (rstools.crew.compendium's lists)."""
    reliefs: Set[str] = field(default_factory=set)              # relief points' TIPLOCs
    work: List[dict] = field(default_factory=list)              # crew_work rows
    signs: Dict[str, Set[str]] = field(default_factory=dict)    # depot -> route codes its turns sign (SNGX prints)
    routes: Dict[str, str] = field(default_factory=dict)        # route code -> its route (D006-B)
    turns: List[dict] = field(default_factory=list)             # crew_turns rows (each turn version, its work)
    put_away: bool = False      # list the turns that detach, berth, dispose of or immobilise a train too
    _trains: Dict[str, List[tuple]] = field(default_factory=dict, repr=False, compare=False)     # (see by_train)
    _filed: int = field(default=-1, repr=False, compare=False)

    @property
    def read(self) -> bool:
        return bool(self.work)

    def by_train(self, headcode: str) -> List[tuple]:
        """A headcode's work rows, each with its days and the time it is joined, in the list's order. Filed by
        headcode once: every changed train looked through all of a compendium's 20,000 rows (audit 5)."""
        if self._filed != len(self.work):
            self._trains.clear()
            for r in self.work:
                self._trains.setdefault(str(r.get("Train", "")).upper()[:4], []).append(
                    (r, _days(r.get("Days", "")), work_secs(r.get("Joins at", ""))))
            self._filed = len(self.work)
        return self._trains.get(headcode, [])


def load_crew(where=None) -> Crew:
    from rstools.crew import compendium
    lists = compendium.load(where)
    signs: Dict[str, Set[str]] = defaultdict(set)
    for r in lists["crew_turns"]:
        signs[str(r.get("Depot", ""))] |= set(str(r.get("Routes", "")).split())
    return Crew({str(r.get("TIPLOC", "")).strip() for r in lists["relief_points"] if str(r.get("TIPLOC", "")).strip()},
                list(lists["crew_work"]), {d: c for d, c in signs.items() if c},
                {str(r.get("Code", "")).strip(): str(r.get("Route", "")) for r in lists["route_codes"]},
                list(lists["crew_turns"]))


def _named(route: str, place: str) -> bool:
    """Whether a route code's route names a place, as whole words ('Brighton to Hove' names Hove, not Hov)."""
    import re
    return bool(place) and re.search(rf"\b{re.escape(place)}\b", route, re.I) is not None


def _days(code: str) -> Set[int]:
    from rstools.days import days_of_code
    code = str(code or "").strip()
    try:
        return set(days_of_code(code)) if code else set(range(7))
    except (ValueError, KeyError):
        return set(range(7))


def _turn(r: dict) -> str:
    """'BHD 101 SX (DVR)'; 'BHD 101 SX (DVR, prep)' for a row of a train the turn only prepares ('attaches',
    'assists'... for other work with it), and '(DVR, one of a choice)' for one in a choice of work."""
    from rstools.crew.reliefs import doing
    grade = str(r.get("Print", "")).split(" ")[-1] if " " in str(r.get("Print", "")) else ""
    said = ", ".join(x for x in (grade, doing(r), "one of a choice" if r.get("Choice") else "") if x)
    return " ".join(x for x in (str(r.get("Depot", "")), str(r.get("Turn", "")), str(r.get("Days", ""))) if x) + (
        f" ({said})" if said else "")


def _within(secs: Optional[int], run: Optional[TC.Run]) -> bool:
    """Whether a time (seconds, any day) falls during a run, a minute either side."""
    if run is None or secs is None or run.dep is None:
        return True
    start, end = run.dep % 86400, (run.arr if run.arr is not None else run.dep) % 86400
    span = (end - start) % 86400 + 120                 # (the run and a minute either side, round midnight too)
    return (secs - start + 60) % 86400 <= span


def turns_of(crew: Crew, headcode: str, days: Sequence[int], run: Optional[TC.Run]) -> List[dict]:
    """The crew work rows of a train: its headcode (four characters, as the prints write it), on any of `days`,
    joined while it runs. The turns that only prepare it, attach to it or assist with it are among them
    (reliefs.doing; _turn marks them), and with `crew.put_away` those that put it away."""
    from rstools.crew.reliefs import puts_away
    wanted = set(days)
    return [r for r, on, joined in crew.by_train(headcode[:4].upper())
            if on & wanted and _within(joined, run) and (crew.put_away or not puts_away(r))]


def _working(crew: Crew, headcode: str, days: Sequence[int], run: Optional[TC.Run]) -> List[dict]:
    """turns_of without the turns that only prepare the train, attach to it...: they do not run with it, so its
    connections, route and unit type are not theirs."""
    from rstools.crew.reliefs import only_worked
    return only_worked(turns_of(crew, headcode, days, run))


class Parts:
    """The runs of each part on each weekday, worked out once (rstools.trainchange.runs)."""

    def __init__(self, xmls, spans, main, name: Name):
        self.xmls, self.spans, self.main, self.name = xmls, spans, main, name
        self._runs: Dict[Tuple[str, int], List[TC.Run]] = {}
        self._rows: Dict[str, List[TC.Row]] = {}

    def runs(self, span, wd: int) -> List[TC.Run]:
        key = (span.dates(), wd)
        if key not in self._runs:
            self._runs[key] = TC.runs(self.xmls, span, wd)
        return self._runs[key]

    def days(self, a, b) -> List[int]:
        return sorted(a.shown().weekdays() & b.shown().weekdays())

    def rows(self, span) -> List[TC.Row]:
        """Each train that changes from the main part to `span` (trainchange.part_rows)."""
        if span.dates() not in self._rows:
            self._rows[span.dates()] = TC.part_rows(self.xmls, self.main, span, self.name, runs_of=self.runs)
        return self._rows[span.dates()]

    def versions(self, span) -> dict:
        """A part's diagrams (engine.versions)."""
        from rstools.berthing import engine
        return engine.versions(span, self.xmls)


class _SideSpan:
    """One timetable's main part in TwoParts: the span itself, its XMLs and label, equal only to itself (two proofs
    of one timetable have equal spans)."""

    def __init__(self, span, xmls, label: str):
        self.span, self.xmls, self.text = span, xmls, label

    def __getattr__(self, attr):
        return getattr(self.span, attr)

    def label(self) -> str:
        return self.text


class TwoParts(Parts):
    """Two whole timetables (stage 9 of the plan to 5.0): the old one's main part as the main part and the new
    one's as the only other, each read from its own XMLs, so the crew tabs' checks run between them."""

    def __init__(self, old_xmls, old_main, new_xmls, new_main, name: Name,
                 labels: Tuple[str, str] = ("Earlier timetable", "New timetable")):
        old, new = _SideSpan(old_main, old_xmls, labels[0]), _SideSpan(new_main, new_xmls, labels[1])
        super().__init__(old_xmls, [old, new], old, name)
        self.new = new
        self._by_side: Dict[Tuple[int, int], List[TC.Run]] = {}
        self._new_rows: Optional[List[TC.Row]] = None

    def runs(self, span, wd: int) -> List[TC.Run]:
        key = (id(span), wd)
        if key not in self._by_side:
            self._by_side[key] = TC.runs(span.xmls, span.span, wd)
        return self._by_side[key]

    def rows(self, span) -> List[TC.Row]:
        if span is self.main:
            return []
        if self._new_rows is None:
            self._new_rows = TC.part_rows(None, self.main, span, self.name, runs_of=self.runs)
        return self._new_rows

    def versions(self, span) -> dict:
        from rstools.berthing import engine
        return engine.versions(span.span, span.xmls)


def share_rows(p: Parts) -> List[list]:
    """Parts crews can share: for each part, the parts whose trains run alike on the weekdays both have."""
    out = []
    for s in p.spans:
        alike = []
        for t in p.spans:
            if t == s:
                continue
            days = p.days(s, t)
            if days and all(p.runs(s, wd) == p.runs(t, wd) for wd in days):
                alike.append(t.label())
        differ = len(p.rows(s)) if s != p.main else 0
        earlier = [t for t in p.spans[:p.spans.index(s)] if t.label() in alike]
        out.append([s.label(), ", ".join(alike), "No: as " + earlier[0].label() if earlier else "Yes",
                    differ if s != p.main else None])
    return out


def _stops(d) -> Tuple[Tuple[str, Tuple[str, ...]], ...]:
    return tuple((loc, tuple(sorted(ids))) for _n, loc, ids in d.stops)


def splits_rows(p: Parts, crew: Crew) -> List[list]:
    """What splits a crew diagram: for each part other than the main one, the trains retimed at relief points
    (and how many), formation and unit type changes, and the diagrams whose next-day working or activities
    change."""
    out = []
    for s in p.spans:
        if s == p.main:
            continue
        at_relief: Dict[str, Set[int]] = defaultdict(set)
        for wd in p.days(p.main, s):
            paired, _gone, _new = TC.pairs(p.runs(p.main, wd), p.runs(s, wd))
            for a, b in paired:
                ta: Dict[str, list] = defaultdict(list)             # each relief point's calls, in order
                tb: Dict[str, list] = defaultdict(list)
                for run, times in ((a, ta), (b, tb)):
                    for c in run.calls:
                        if c.loc in crew.reliefs:
                            times[c.loc].append((c.arr, c.dep))
                if any(loc in tb and ta[loc] != tb[loc] for loc in ta):
                    at_relief[b.headcode].add(wd)
        counts = TC.counts(p.rows(s))
        base, here = p.versions(p.main), p.versions(s)
        notes, acts = set(), set()
        for wd in p.days(p.main, s):
            for k in set(base) & set(here):
                da = [d for d in base[k] if wd in d.days]
                db = [d for d in here[k] if wd in d.days]
                if da and db:
                    if sorted(tuple(d.notes) for d in da) != sorted(tuple(d.notes) for d in db):
                        notes.add(k)
                    if sorted(_stops(d) for d in da) != sorted(_stops(d) for d in db):
                        acts.add(k)
        out.append([s.label(), len(at_relief) if crew.reliefs else None, counts.get(TC.FORMATION, 0),
                    counts.get(TC.UNIT_TYPE, 0), len(notes), len(acts),
                    ", ".join(sorted(at_relief)[:12]) + (f" and {len(at_relief) - 12} more" if len(at_relief) > 12
                                                         else "")])
    return out


def ends_rows(p: Parts) -> List[list]:
    """Unit starts and finishes: each diagram whose first departure, last arrival or stabling place changes from
    the main part, on the weekdays it changes the same way."""
    from rstools.berthing import engine
    out = []
    for s in p.spans:
        if s == p.main:
            continue
        base, here = p.versions(p.main), p.versions(s)
        seen: Dict[Tuple[str, str], List[int]] = {}
        for wd in p.days(p.main, s):
            for k in sorted(set(base) & set(here)):
                da = next((d for d in base[k] if wd in d.days), None)
                db = next((d for d in here[k] if wd in d.days), None)
                if da is None or db is None or not da.moves or not db.moves:
                    continue
                bits = []
                if da.moves[0].dep != db.moves[0].dep or da.moves[0].origin != db.moves[0].origin:
                    bits.append(f"first departure {clock(db.moves[0].dep)} from {p.name(db.moves[0].origin)} "
                                f"(was {clock(da.moves[0].dep)} from {p.name(da.moves[0].origin)})")
                if da.moves[-1].arr != db.moves[-1].arr or da.moves[-1].dest != db.moves[-1].dest:
                    bits.append(f"last arrival {clock(db.moves[-1].arr)} at {p.name(db.moves[-1].dest)} "
                                f"(was {clock(da.moves[-1].arr)} at {p.name(da.moves[-1].dest)})")
                if (da.static_loc or "") != (db.static_loc or ""):
                    bits.append(f"stables at {p.name(db.static_loc) or 'nowhere given'} "
                                f"(was {p.name(da.static_loc) or 'nowhere given'})")
                if bits:
                    seen.setdefault((k, "; ".join(bits)), []).append(wd)
        out += [[s.label(), k, engine.key_operator(k), weekdays_text(days), what[0].upper() + what[1:]]
                for (k, what), days in sorted(seen.items())]
    return out


def marks_note(crew: Crew) -> str:
    """What the marks after a turn mean, for the note above a list of turns."""
    from rstools.crew.reliefs import HELPS, PUTS_AWAY
    words = list(HELPS.values()) + (list(PUTS_AWAY.values()) if crew.put_away else [])
    said = f"{', '.join(words[:-1])} or {words[-1]}"
    return (f"Prep: the turn only prepares it. {said[0].upper()}{said[1:]}: the turn does that to it and does not work "
            "it. One of a choice: the turn gives a choice of work, and this is in one part of it.")


def turn_rows(p: Parts, crew: Crew) -> List[list]:
    """Crew turns: each train that changes in each part, with the turns that work it in the crew prints."""
    out = []
    for s in p.spans:
        if s == p.main:
            continue
        for r in sorted(p.rows(s), key=lambda r: (r.headcode, r.dep)):
            if r.what == TC.ADDED:
                continue                                   # (no turn works it yet)
            was = r.change.was if r.change is not None else None
            got = turns_of(crew, r.headcode, r.days, was)
            if got:
                out.append([s.label(), r.headcode, weekdays_text(r.days), r.what,
                            ", ".join(sorted({_turn(w) for w in got})),
                            ", ".join(sorted({str(w.get("Depot", "")) for w in got}))])
    return out


def _shift(was: TC.Run, now: TC.Run, tiploc: str, leaving: bool) -> Optional[int]:
    """How much later (seconds) a train is at a place in its new run: the place's departure (arrival when
    `leaving`), else its first call's; None when it no longer calls there."""
    def at(run: TC.Run) -> Optional[int]:
        c = next((c for c in run.calls if c.loc == tiploc), None)
        if c is None:
            return None
        return (c.arr if c.arr is not None else c.dep) if leaving else (c.dep if c.dep is not None else c.arr)
    a, b = at(was), at(now)
    if a is not None and b is not None:
        return b - a
    if was.dep is not None and now.dep is not None and tiploc not in {c.loc for c in now.calls}:
        return None
    return (now.dep - was.dep) if was.dep is not None and now.dep is not None else 0


def _gap(before: Optional[dict], after: Optional[dict]) -> Optional[int]:
    """Seconds between leaving one train and joining the next in a turn; None when either time is not given (a
    planner's own crew_work row may leave one blank)."""
    if before is None or after is None:
        return None
    left, joined = work_secs(before.get("Leaves at", "")), work_secs(after.get("Joins at", ""))
    return None if left is None or joined is None else joined - left


def _need(row: dict) -> int:
    """The time a turn needs before this train: its break's minutes ('PNB 30', or a planner's 'PNB 30m'), else the
    shortest connection (also for a break that gives no minutes, such as 'PNB')."""
    found = re.findall(r"\d+", str(row.get("Break before") or ""))
    return int(found[-1]) * 60 if found else SHORT_CONNECTION


def rule_rows(p: Parts, crew: Crew) -> List[list]:
    """Crew rules after the change: for each turn that works a retimed train, the connections and breaks the
    change shortens (below SHORT_CONNECTION, or below the break's length), a train it no longer meets at its
    relief point, and a sign-on or sign-off that moves."""
    from rstools.crew.reliefs import connections, only_worked
    by_turn: Dict[tuple, List[dict]] = defaultdict(list)
    met: Dict[tuple, List[Tuple[int, int]]] = {}            # each turn's connections, worked out when first needed
    for w in only_worked(crew.work):
        by_turn[(w.get("Print"), w.get("Depot"), w.get("Turn"), w.get("Days"), w.get("From"))].append(w)
    out = []
    for s in p.spans:
        if s == p.main:
            continue
        for r in sorted(p.rows(s), key=lambda r: (r.headcode, r.dep)):
            c = r.change
            if c is None or c.was is None or TC.RETIMED not in r.what.split(", ") and TC.SHORT not in r.what:
                continue
            for w in _working(crew, r.headcode, r.days, c.was):
                key = (w.get("Print"), w.get("Depot"), w.get("Turn"), w.get("Days"), w.get("From"))
                turn = by_turn[key]
                i = turn.index(w)
                if key not in met:
                    met[key] = connections(turn)
                said = []
                join = _shift(c.was, c.run, str(w.get("Joins TIPLOC", "")), False)
                leave = _shift(c.was, c.run, str(w.get("Leaves TIPLOC", "")), True)
                if w.get("Leaves TIPLOC") and leave is None:
                    said.append(f"no longer calls at {w.get('Leaves')}, where the crew leaves it")
                before = [turn[a] for a, b in met[key] if b == i]       # (one, but after a choice of work)
                follows = [turn[b] for a, b in met[key] if a == i]
                for gap in dict.fromkeys(_gap(prev, w) for prev in before):
                    if join is not None and join < 0 and gap is not None:
                        need = _need(w)
                        if gap + join < need <= gap or gap + join < 0:
                            said.append(f"{'break' if w.get('Break before') else 'connection'} at {w.get('Joins')} "
                                        f"cut to {max(gap + join, 0) // 60} min (was {gap // 60})")
                for gap, need, kind in dict.fromkeys((_gap(w, x), _need(x), "break" if x.get("Break before") else
                                                      "connection") for x in follows):
                    if leave is not None and leave > 0 and gap is not None:
                        if gap - leave < need <= gap or gap - leave < 0:
                            said.append(f"{kind} at {w.get('Leaves')} cut to {max(gap - leave, 0) // 60} min "
                                        f"(was {gap // 60})")
                if not before and join is not None and join < 0:
                    said.append(f"signs on {-join // 60} min earlier")
                if not follows and leave is not None and leave > 0:
                    said.append(f"signs off {leave // 60} min later")
                if said:
                    days = sorted(set(r.days) & _days(w.get("Days", "")))
                    out.append([s.label(), _turn(w), r.headcode, weekdays_text(days), "; ".join(said)])
    return out


def route_rows(p: Parts, crew: Crew) -> List[list]:
    """Route knowledge: each train that runs somewhere new in a part, with the depots whose turns work it and
    that work no other train (in the main part) through the new places, and sign no route code (D006-B) whose
    route names them."""
    from rstools.crew.reliefs import only_worked
    if not crew.read:
        return []
    known: Dict[str, Set[str]] = defaultdict(set)                  # depot -> TIPLOCs its trains pass
    by_hc: Dict[str, Set[str]] = defaultdict(set)
    for w in only_worked(crew.work):
        by_hc[str(w.get("Train", "")).upper()[:4]].add(str(w.get("Depot", "")))
    for wd in range(7):
        for run in p.runs(p.main, wd):
            for depot in by_hc.get(run.headcode[:4].upper(), ()):
                known[depot] |= {c.loc for c in run.calls}
    out = []
    for s in p.spans:
        if s == p.main:
            continue
        for r in sorted(p.rows(s), key=lambda r: (r.headcode, r.dep)):
            c = r.change
            if c is None or c.was is None or not {TC.REROUTED, TC.LONGER} & set(r.what.split(", ")):
                continue
            new = [loc for loc in dict.fromkeys(x.loc for x in c.run.calls) if loc not in {x.loc for x in c.was.calls}]
            depots = sorted({str(w.get("Depot", "")) for w in _working(crew, r.headcode, r.days, c.was)})
            unsure = [d for d in depots if any(loc not in known[d] and not _signs_place(crew, d, p.name(loc))
                                               for loc in new)]
            if new and unsure:
                out.append([s.label(), r.headcode, weekdays_text(r.days), ", ".join(p.name(x) for x in new[:6]),
                            ", ".join(unsure)])
    return out


def _signs_place(crew: Crew, depot: str, place: str) -> bool:
    return any(_named(crew.routes.get(code, ""), place) for code in crew.signs.get(depot, ()))


def class_rows(p: Parts, crew: Crew) -> List[list]:
    """Unit classes: each train whose unit type changes, with the depots whose turns work it and that work no
    train of the new type in the main part, so may not know it."""
    from rstools.crew.reliefs import only_worked
    if not crew.read:
        return []
    by_hc: Dict[str, Set[str]] = defaultdict(set)
    for w in only_worked(crew.work):
        by_hc[str(w.get("Train", "")).upper()[:4]].add(str(w.get("Depot", "")))
    known: Dict[str, Set[str]] = defaultdict(set)                  # depot -> unit types its trains use
    for wd in range(7):
        for run in p.runs(p.main, wd):
            for depot in by_hc.get(run.headcode[:4].upper(), ()):
                known[depot] |= set(run.fleets)
    out = []
    for s in p.spans:
        if s == p.main:
            continue
        for r in sorted(p.rows(s), key=lambda r: (r.headcode, r.dep)):
            c = r.change
            if c is None or c.was is None or TC.UNIT_TYPE not in r.what.split(", "):
                continue
            new = [f for f in c.run.fleets if f not in c.was.fleets]
            depots = sorted({str(w.get("Depot", "")) for w in _working(crew, r.headcode, r.days, c.was)})
            unsure = [d for d in depots if any(f not in known[d] for f in new)]
            if new and unsure:
                out.append([s.label(), r.headcode, weekdays_text(r.days), ", ".join(new), ", ".join(c.was.fleets),
                            ", ".join(unsure)])
    return out


NEED_PRINTS = " Read the crew prints under Settings > Crew rules to fill this tab."     # (a crew tab's note)


def sheets(p: Parts, crew: Crew) -> List[Tuple[str, list, list, list, str, str]]:
    """The crew tabs: (title, headings, rows, widths, heading, note) each."""
    need = "" if crew.read else NEED_PRINTS
    return [
        ("Crew – shared parts", ["Part", "Trains run alike in", "Needs its own crew diagrams", "Trains that differ "
                                 "from the main part"], share_rows(p), [24, 50, 26, 18],
         "Parts crews can share",
         "Parts whose trains (times, places, platforms, formation and unit type) run alike on the weekdays both "
         "have, so one set of crew diagrams covers them; only their unit diagrams differ."),
        ("Crew – what splits", ["Part", "Trains retimed at relief points", "Formation changes", "Unit type changes",
                                "Next-day workings changed (diagrams)", "Activities changed (diagrams)",
                                "Trains retimed at relief points (headcodes)"],
         splits_rows(p, crew), [24, 16, 12, 12, 18, 16, 70], "What splits a crew diagram",
         "For each part against the main part: the trains whose times change at a relief point (from the crew "
         "prints), trains with another formation or unit type, and diagrams whose next-day working or activities "
         "(CET, wash, fuel...) change." + ("" if crew.reliefs else " Read the crew prints under Settings > Crew "
                                           "rules to count the trains retimed at relief points.")),
        ("Unit starts and finishes", ["Part", "Diagram", "Operator", "Days", "What changes"], ends_rows(p),
         [24, 10, 10, 14, 100], "Unit starts and finishes",
         "Diagrams whose first departure (prep), last arrival (dispose) or stabling place changes from the main "
         "part."),
        ("Crew turns", ["Part", "Train", "Days", "What changed", "Turns that work it", "Depots"],
         turn_rows(p, crew), [24, 9, 14, 28, 70, 20], "The crew turns each change touches",
         "Each train that changes, with the turns that work it in the crew prints read (by headcode, days and "
         "time). " + marks_note(crew) + need),
        ("Crew rules", ["Part", "Turn", "Train", "Days", "What may break"], rule_rows(p, crew), [24, 30, 9, 14, 90],
         "Crew rules after the change",
         f"Turns that work a retimed train, where the new times cut a connection below {SHORT_CONNECTION // 60} "
         "minutes or a break below its length, leave a train where it no longer calls, or move the sign-on or "
         "sign-off. Diagram length and break windows are not checked." + need),
        ("Route knowledge", ["Part", "Train", "Days", "New places", "Depots that may not sign them"],
         route_rows(p, crew), [24, 9, 14, 60, 30], "Route knowledge",
         "Trains a part sends somewhere new, with the depots whose turns work them and that work no other train "
         "through those places in the main part, so may not sign the route." + need),
    ]


def split_sheet(crew: Crew, start: str, end: str) -> Tuple[Tuple[str, list, list, list, str, str], str]:
    """The Crew turn splits tab ((title, headings, rows, widths, heading, note)) for the crew turn versions whose
    dates overlap the timetable's ('yyyy-mm-dd'), and its line for the Summary."""
    from rstools.crew import turnsplits as TS
    from rstools.statspack.merges import in_period
    inside = [t for t in crew.turns if in_period(t, start, end)]
    got = TS.find(inside)
    if not crew.turns:
        said = "No crew prints read (Settings > Crew rules > Read crew prints...)"
    elif not inside:
        said = "None: the crew prints read are for other dates"
    elif not got.turns and got.without_work:
        said = "Read the crew prints again (Settings > Crew rules > Read crew prints...) to see them"
    elif not got.turns:
        said = "None: no crew turn has more than one version"
    else:
        c = TS.counts(got)
        said = "; ".join([plural(c["turns"], "turn") + " with more than one version"] + [
            f"{plural(n, word)} {rest}" for n, word, rest in (
                (c["no change"], "split", "with no change in the crew work"),
                (c["could merge"], "version", "that could be merged"),
                (c["lack a note"], "version", "lacking a note another version has")) if n])
    left = (f" Left out: {plural(got.without_work, 'version')} read before version 4.57.0; read the crew prints "
            "again to include them." if crew.turns and got.without_work else "")
    note = ("Each version's crew work compared with the turn's first version: the sign on and off, every line of "
            "work, the breaks, reliefs, route codes, hours, miles and notes. Line day codes, unit types and unit "
            "diagram numbers do not count. Versions with the same letter have the same crew work. Could be one "
            "version: weekday versions of the same weeks, or versions of the same days whose dates meet; Saturday "
            "and Sunday are never merged into weekdays."
            + (NEED_PRINTS if not crew.turns else left))
    return (("Crew turn splits", TS.HEADINGS, TS.rows(got), TS.WIDTHS, "Crew turns printed as more than one version",
             note), said)


def summary(crew: Crew) -> str:
    """A line for the report's Summary: what the crew tabs were made from."""
    if not crew.read:
        return "No crew prints read (Settings > Crew rules): the crew turns, rules and route tabs are empty."
    turns = {(w.get("Print"), w.get("Depot"), w.get("Turn")) for w in crew.work}
    return f"Crew prints read under Settings > Crew rules: {plural(len(turns), 'turn')}."
