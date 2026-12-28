"""How much work each timetable change was (the owner, 17 Dec 2026; `timetable-work` on the command line, Timing
Tools' *Measure the work of each timetable change*): for timetables in date order, what changed from each one to the
next, and each change's work against the change before it, so the business can see how much work a timetable was.

The owner's definition (TPT plans\\Changes report plan.md):

- A timetable's work is what changed from the timetable before it, in three areas counted apart: trains, unit
  diagrams and crew turns. One item each: a train added, removed or modified counts once however many ways it
  changed (rstools.trainchange, the app's one train comparison), as does a diagram; a crew turn as
  rstools.crew.turnsplits counts crew work (not its day code, unit type or unit diagram numbers).
- Every split version counts as one more modified train, diagram or turn: a date part of the new timetable
  (rstools.berthing.splitcheck.survey: short weeks, staggered changes, small splits and other parts; not a
  crossover week, which belongs to the timetable beside it) whose train or diagram differs from the main part's,
  and a crew turn's printed version whose crew work differs from its first.
- Share changed: an area's work against the new timetable's size in that area.
- Extra work: one change's work against the change before it (so it needs three timetables in a row: May 26 into
  Dec 26 against Dec 26 into May 27). Under 100% is less work, over 100% more.
- One overall figure only when the team gives weights for the areas (how much a train, a diagram or a turn change
  takes); without them each area stands alone.

Schemes and periods: for dates the planner names, the STP trains and diagrams running in them (each an STP
version, so a modified train or diagram) are counted from the STP XMLs given.

Only weekdays both timetables' main parts run trains on are compared (an export of one weekday's diagrams is
compared on that day only), and the Summary says which.

Two options (the features plan's A20, 25 Dec 2026), both off unless asked for, read XMLs with the same dates as proofs
of one timetable, in the order they were exported (the XML's own made date). The last proof is the timetable, so the
work above is unchanged by the earlier ones:

- Rework: each proof against the one before it. A split version counts when it is not in the earlier proof as it is.
- Changes after a cut-off date: the last proof exported on or before the date against the last proof. A date belongs
  to the first timetable starting after it. An XML does not say when a train was changed, only when it was exported.

Crew prints do not say which proof they were made from, so neither option counts crew turns."""
from __future__ import annotations

import datetime as _dt
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from rstools.plainerror import because
from rstools.naming import plural

Log = Callable[[str], None]
Progress = Callable[[float, str], None]
AREAS = (("trains", "Trains"), ("diagrams", "Unit diagrams"), ("crew", "Crew turns"))
DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


class WorkError(Exception):
    """A plain-words reason the measure could not be made."""


@dataclass
class Done:
    path: str
    summary: str
    warnings: List[str] = field(default_factory=list)


@dataclass
class Timetable:
    """One timetable: its LTP XML, the STP XMLs within its dates and the crew prints of its turns."""
    ltp: str
    start: _dt.date
    end: _dt.date
    stp: List[str] = field(default_factory=list)
    prints: List[str] = field(default_factory=list)
    survey: Any = None
    made: Optional[_dt.date] = None                             # when the LTP XML was exported
    proofs: List["Timetable"] = field(default_factory=list)     # its earlier proofs, first to last

    @property
    def name(self) -> str:
        return os.path.splitext(os.path.basename(self.ltp))[0]

    @property
    def paths(self) -> List[str]:
        return [self.ltp] + self.stp


@dataclass
class Area:
    """One area's work in one change: items changed between the main parts (`new` and `gone` among them), split
    versions in the new timetable, and the new timetable's size."""
    changed: int = 0
    new: int = 0
    gone: int = 0
    splits: int = 0
    split_items: int = 0            # the trains, diagrams or turns those split versions belong to
    size: int = 0

    @property
    def work(self) -> int:
        return self.changed + self.splits

    def share(self) -> Optional[float]:
        return self.work / self.size if self.size else None


@dataclass
class Step:
    """The change from one timetable to the next."""
    before: Timetable
    after: Timetable
    weekdays: Set[int]
    areas: Dict[str, Area]
    kinds: Counter = field(default_factory=Counter)     # trains changed in each way (a train once a way)
    # against the change before, like for like: (this change's areas, the change before's, the days both cover)
    # when the two cover different weekdays; None when they cover the same
    like: Optional[Tuple[Dict[str, Area], Dict[str, Area], Set[int]]] = None

    @property
    def label(self) -> str:
        return f"{self.before.name} to {self.after.name}"


@dataclass(frozen=True)
class Period:
    """A scheme or period the planner names: its STP work is counted."""
    name: str
    start: _dt.date
    end: _dt.date


@dataclass
class Rework:
    """One proof of a timetable against an earlier one: a round of rework, or everything since a cut-off date."""
    timetable: Timetable
    before: Timetable
    after: Timetable
    weekdays: Set[int]
    areas: Dict[str, Area]
    cutoff: Optional[_dt.date] = None


# ----------------------------------------------------------------------------------------------- reading
def _header(path: str) -> Dict[str, str]:
    """The export's own header (<diagramExchange>: plantype, startdate, enddate)."""
    from rstools import attune_xml as AX
    try:
        for event, tag, el in AX.walk(path):
            if event == "start" and tag == "diagramExchange":
                return dict(el.attrib)
            if event == "start" and tag not in ("diagramExchange",):
                break
    except (OSError, SyntaxError, ValueError) as exc:
        raise WorkError(f"{os.path.basename(path)} could not be read as an Attune XML: {because(exc)}") from None
    raise WorkError(f"{os.path.basename(path)} is not an Attune diagram XML. Choose the diagram XML exported from "
                    "Attune.")


def _date(text: str) -> Optional[_dt.date]:
    try:
        return _dt.date.fromisoformat((text or "")[:10])
    except ValueError:
        return None


def timetables(xml_paths: Sequence[str], log: Log = lambda m: None, proofs: bool = False) -> List[Timetable]:
    """The XMLs as timetables in date order: each LTP export one timetable, each STP export put with the LTP one
    whose dates take in its first date (a warning when none does). `proofs`: LTP exports with the same dates are
    proofs of one timetable, the last exported the timetable itself."""
    ltps: List[Timetable] = []
    stps: List[Tuple[str, _dt.date]] = []
    for p in xml_paths:
        head = _header(p)
        start, end = _date(head.get("startdate", "")), _date(head.get("enddate", ""))
        if start is None or end is None:
            raise WorkError(f"{os.path.basename(p)} gives no dates in its header, so its timetable is not known.")
        if head.get("plantype", "").upper() == "S":
            stps.append((p, start))
        else:
            ltps.append(Timetable(p, start, end, made=_date(head.get("creationdate", ""))))
    if proofs:
        ltps = _with_proofs(ltps, log)
    ltps.sort(key=lambda t: (t.start, t.name))
    for p, start in stps:
        home = next((t for t in ltps if t.start <= start <= t.end), None)
        if home is None:
            log(f"Warning: {os.path.basename(p)} (STP) falls in none of the LTP timetables' dates, so it is left out.")
        else:
            home.stp.append(p)
    return ltps


def _with_proofs(ltps: Sequence[Timetable], log: Log) -> List[Timetable]:
    """One timetable for each set of dates: its last proof, holding the earlier ones."""
    by: Dict[Tuple[_dt.date, _dt.date], List[Timetable]] = defaultdict(list)
    for t in ltps:
        by[(t.start, t.end)].append(t)
    out = []
    for each in by.values():
        if len(each) > 1 and any(t.made is None for t in each):
            log(f"Warning: not every proof of {each[-1].name} says when it was exported, so they are taken in the "
                "order given.")
        elif len({t.made for t in each}) < len(each):
            log(f"Warning: some proofs of {each[-1].name} were exported on the same day; those are taken in the order "
                "given.")
        if all(t.made is not None for t in each):
            each.sort(key=lambda t: t.made or t.start)
        each[-1].proofs = each[:-1]
        out.append(each[-1])
    return out


def place_prints(tts: Sequence[Timetable], print_paths: Sequence[str], log: Log = lambda m: None) -> Dict[str, Any]:
    """Read the crew prints and give each to the timetable its turn versions' first dates fall in most; the
    versions read, by print."""
    from rstools.crew.prints import PrintError, read_print
    read: Dict[str, Any] = {}
    for p in print_paths:
        log(f"Reading {os.path.basename(p)}")
        try:
            got = read_print(p)
        except (OSError, ValueError, PrintError) as exc:
            raise WorkError(f"{os.path.basename(p)} could not be read as a crew print: {because(exc)}") from None
        votes = Counter(n for v in got.versions if v.start for n, t in enumerate(tts) if t.start <= v.start <= t.end)
        if not votes:
            log(f"Warning: {os.path.basename(p)}'s turns fall in none of the timetables' dates, so it is left out.")
            continue
        tts[votes.most_common(1)[0][0]].prints.append(p)
        read[p] = got.versions
    return read


# ----------------------------------------------------------------------------------------------- counting
def _diagrams(xmls, span, weekday: int) -> Dict[Tuple[str, str], tuple]:
    """The diagrams of a part on a weekday, by fleet and number, each by the trains it works and where (a retimed
    train is the train's work, not the diagram's, so times are left out)."""
    from rstools.berthing import engine
    out: Dict[Tuple[str, str], tuple] = {}
    for ds in engine.versions(span, xmls).values():
        for d in ds:
            if weekday in d.days:
                out[(d.fleet, d.key)] = tuple((m.train, m.origin, m.dest) for m in d.moves)
    return out


def _split_parts(tt: Timetable) -> list:
    """The new timetable's date parts other than its main part, less crossover weeks."""
    sv = tt.survey
    out = []
    for sp in sv.spans:
        if sp is sv.main or sp == sv.main:
            continue
        info = sv.info.get(sp.dates()) if sv.info else None
        if info is not None and info.kind == "crossover":
            continue
        out.append(sp)
    return out


def train_area(a: Timetable, b: Timetable, days: Set[int], kinds: Counter) -> Area:
    from rstools import trainchange as TC
    sa, sb = a.survey, b.survey
    changed: Set[str] = set()
    added: Set[str] = set()
    removed: Set[str] = set()
    size: Set[str] = set()
    ways: Dict[str, Set[str]] = defaultdict(set)
    for wd in sorted(days):
        before, after = TC.runs(sa.xmls, sa.main, wd), TC.runs(sb.xmls, sb.main, wd)
        size |= {r.headcode for r in after}
        for c in TC.changes(before, after):
            changed.add(c.headcode)
            for kind, _detail in c.kinds:
                ways[c.headcode].add(kind)
                if kind == TC.ADDED:
                    added.add(c.headcode)
                elif kind == TC.REMOVED:
                    removed.add(c.headcode)
    for ws in ways.values():
        kinds.update(ws)
    splits: Set[Tuple[_dt.date, str]] = set()
    for sp in _split_parts(b):
        for wd in sorted(days & sp.shown().weekdays()):
            main, part = TC.runs(sb.xmls, sb.main, wd), TC.runs(sb.xmls, sp, wd)
            if not part:
                continue
            splits |= {(sp.start, c.headcode) for c in TC.changes(main, part)}
    return Area(len(changed), len(added - removed), len(removed - added), len(splits), len({h for _s, h in splits}),
                len(size))


def diagram_area(a: Timetable, b: Timetable, days: Set[int]) -> Area:
    sa, sb = a.survey, b.survey
    changed: Set[Tuple[str, str]] = set()
    new: Set[Tuple[str, str]] = set()
    gone: Set[Tuple[str, str]] = set()
    size: Set[Tuple[str, str]] = set()
    for wd in sorted(days):
        before, after = _diagrams(sa.xmls, sa.main, wd), _diagrams(sb.xmls, sb.main, wd)
        size |= set(after)
        changed |= {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
        new |= set(after) - set(before)
        gone |= set(before) - set(after)
    splits: Set[Tuple[_dt.date, Tuple[str, str]]] = set()
    for sp in _split_parts(b):
        for wd in sorted(days & sp.shown().weekdays()):
            main, part = _diagrams(sb.xmls, sb.main, wd), _diagrams(sb.xmls, sp, wd)
            if not part:
                continue
            splits |= {(sp.start, k) for k in set(main) | set(part) if main.get(k) != part.get(k)}
    return Area(len(changed), len(new - gone), len(gone - new), len(splits), len({k for _s, k in splits}),
                len(size))


def _split_trains(tt: Timetable, days: Set[int]) -> Dict[str, Set[tuple]]:
    """Each train's split versions: when each starts and how it runs there."""
    from rstools import trainchange as TC
    sv = tt.survey
    found: Dict[Tuple[_dt.date, str], Set[tuple]] = defaultdict(set)
    for sp in _split_parts(tt):
        for wd in sorted(days & sp.shown().weekdays()):
            part = TC.runs(sv.xmls, sp, wd)
            if part:
                for c in TC.changes(TC.runs(sv.xmls, sv.main, wd), part):
                    found[(sp.start, c.headcode)].add((wd, any(k == TC.REMOVED for k, _d in c.kinds), c.run))
    return _by_item(found)


def _split_diagrams(tt: Timetable, days: Set[int]) -> Dict[Tuple[str, str], Set[tuple]]:
    """Each diagram's split versions: when each starts and the trains it works there."""
    sv = tt.survey
    found: Dict[Tuple[_dt.date, Tuple[str, str]], Set[tuple]] = defaultdict(set)
    for sp in _split_parts(tt):
        for wd in sorted(days & sp.shown().weekdays()):
            main, part = _diagrams(sv.xmls, sv.main, wd), _diagrams(sv.xmls, sp, wd)
            if part:
                for k in set(main) | set(part):
                    if main.get(k) != part.get(k):
                        found[(sp.start, k)].add((wd, part.get(k)))
    return _by_item(found)


def _by_item(found: Dict[Tuple[_dt.date, Any], Set[tuple]]) -> Dict[Any, Set[tuple]]:
    out: Dict[Any, Set[tuple]] = defaultdict(set)
    for (start, item), how in found.items():
        out[item].add((start, frozenset(how)))
    return out


def _splits_changed(a: Dict[Any, Set[tuple]], b: Dict[Any, Set[tuple]]) -> Dict[Any, int]:
    """The split versions added, taken out or changed between two proofs, by train or diagram (one moved to other
    dates counts once)."""
    out = {}
    for item in set(a) | set(b):
        was, now = a.get(item, set()), b.get(item, set())
        n = max(len(now - was), len(was - now))
        if n:
            out[item] = n
    return out


def rework_areas(a: Timetable, b: Timetable, days: Set[int]) -> Dict[str, Area]:
    """What changed from one proof to a later one: the main parts as between two timetables, and only the split
    versions that are not the same in both."""
    trains, diagrams = train_area(a, b, days, Counter()), diagram_area(a, b, days)
    for area, got in ((trains, _splits_changed(_split_trains(a, days), _split_trains(b, days))),
                      (diagrams, _splits_changed(_split_diagrams(a, days), _split_diagrams(b, days)))):
        area.splits, area.split_items = sum(got.values()), len(got)
    return {"trains": trains, "diagrams": diagrams}


def _turns(versions: Sequence[Any]) -> Dict[Tuple[str, str], List[tuple]]:
    """Each turn's versions' crew work, first dates first."""
    from rstools.crew.turnsplits import crew_work
    by: Dict[Tuple[str, str], list] = defaultdict(list)
    for v in versions:
        by[v.key].append(v)
    return {k: [crew_work(v) for v in sorted(vs, key=lambda v: (v.start or _dt.date.min, v.days))]
            for k, vs in by.items()}


def crew_area(before: Sequence[Any], after: Sequence[Any]) -> Area:
    a, b = _turns(before), _turns(after)
    changed = {k for k in set(a) | set(b) if set(a.get(k, ())) != set(b.get(k, ()))}
    splits = {(k, n) for k, works in b.items() for n, w in enumerate(works[1:], 1) if w != works[0]}
    return Area(len(changed), len(set(b) - set(a)), len(set(a) - set(b)), len(splits), len({k for k, _n in splits}),
                len(b))


def shared_days(a: Timetable, b: Timetable) -> Set[int]:
    """The weekdays both main parts run trains on."""
    from rstools import trainchange as TC
    sa, sb = a.survey, b.survey
    days = sa.main.shown().weekdays() & sb.main.shown().weekdays()
    return {wd for wd in days if TC.runs(sa.xmls, sa.main, wd) and TC.runs(sb.xmls, sb.main, wd)}


def areas_of(a: Timetable, b: Timetable, days: Set[int], versions: Dict[str, Any],
             kinds: Optional[Counter] = None) -> Dict[str, Area]:
    out = {"trains": train_area(a, b, days, kinds if kinds is not None else Counter()),
           "diagrams": diagram_area(a, b, days)}
    if a.prints and b.prints:
        out["crew"] = crew_area([v for p in a.prints for v in versions[p]], [v for p in b.prints for v in versions[p]])
    return out


def compared(steps: Sequence[Step], n: int) -> Tuple[Dict[str, Area], Optional[Dict[str, Area]]]:
    """Change `n`'s areas and the change before's, measured on the same weekdays."""
    s = steps[n]
    if not n:
        return s.areas, None
    if s.like is not None:
        return s.like[0], s.like[1]
    return s.areas, steps[n - 1].areas


def against(now: Optional[Area], before: Optional[Area]) -> Optional[float]:
    """This change's work against the change before it (None with nothing to compare)."""
    if now is None or before is None or not before.work:
        return None
    return now.work / before.work


def overall(step: Step, weights: Dict[str, float]) -> Optional[float]:
    """The weighted sum of the areas' work (None without weights, or when an area weighted has no figure)."""
    return _weighted(step.areas, weights)


def _weighted(areas: Dict[str, Area], weights: Dict[str, float]) -> Optional[float]:
    if not weights:
        return None
    total = 0.0
    for key, w in weights.items():
        area = areas.get(key)
        if area is None:
            return None
        total += w * area.work
    return total


def period_work(tts: Sequence[Timetable], period: Period) -> Tuple[int, int]:
    """The STP train versions and STP diagram versions running in a period, from the STP XMLs given."""
    from rstools.berthing.xmlread import read_xml
    trains: Set[Tuple[str, str]] = set()
    diagrams: Set[Tuple[str, str, str, str]] = set()

    def runs(start: str, end: str) -> bool:
        s, e = _date(start) or _dt.date.min, _date(end) or _dt.date.max
        return s <= period.end and e >= period.start
    for tt in tts:
        for p in tt.stp:
            x = read_xml(p)
            trains |= {(p, t.key) for t in x.trains.values() if t.plan == "S" and runs(t.start, t.end)}
            diagrams |= {(p, d.key, d.start, d.end) for d in x.diagrams if d.plan == "S" and runs(d.start, d.end)}
    return len(trains), len(diagrams)


def parse_weights(text: str) -> Dict[str, float]:
    """'trains=1, diagrams=4, crew=3' (any of the three; blank: none)."""
    out: Dict[str, float] = {}
    for part in re.split(r"[,;]", text or ""):
        if not part.strip():
            continue
        m = re.fullmatch(r"\s*(trains|diagrams|crew)\s*=\s*(\d+(?:\.\d+)?)\s*", part, re.I)
        if not m:
            raise WorkError(f"'{part.strip()}' is not a weight: write e.g. trains=1, diagrams=4, crew=3.")
        out[m.group(1).lower()] = float(m.group(2))
    return out


def parse_periods(texts: Sequence[str]) -> List[Period]:
    """'Brighton blockade: 01/02/2027-14/02/2027' (or one date), one a line or separated by semicolons."""
    out = []
    for text in texts:
        for part in re.split(r"[;\n]", text or ""):
            if not part.strip():
                continue
            m = re.fullmatch(r"\s*(.+?)\s*:\s*(\d{1,2}/\d{1,2}/\d{4})\s*(?:(?:-|to|–)\s*(\d{1,2}/\d{1,2}/\d{4}))?\s*",
                             part)
            if not m:
                raise WorkError(f"'{part.strip()}' is not a scheme or period: write its name, a colon and its dates, "
                                "e.g. Brighton blockade: 01/02/2027-14/02/2027.")
            try:
                start = _dt.datetime.strptime(m.group(2), "%d/%m/%Y").date()
                end = _dt.datetime.strptime(m.group(3) or m.group(2), "%d/%m/%Y").date()
            except ValueError:
                raise WorkError(f"'{part.strip()}' has a date that does not exist.") from None
            if end < start:
                raise WorkError(f"'{part.strip()}' ends before it starts.")
            out.append(Period(m.group(1), start, end))
    return out


def parse_cutoffs(text: str) -> List[_dt.date]:
    """'01/09/2026; 12/03/2027' (one date for each timetable; blank: none)."""
    out = []
    for part in re.split(r"[;,\n]", text or ""):
        if not part.strip():
            continue
        try:
            out.append(_dt.datetime.strptime(part.strip(), "%d/%m/%Y").date())
        except ValueError:
            raise WorkError(f"'{part.strip()}' is not a cut-off date: write e.g. 01/09/2026, with a semicolon between "
                            "two.") from None
    return sorted(set(out))


def _reworked(tt: Timetable, a: Timetable, b: Timetable, note: Log, cutoff: Optional[_dt.date] = None
              ) -> Optional[Rework]:
    days = shared_days(a, b)
    if not days:
        note(f"Warning: {a.name} and {b.name} share no weekday with trains, so the rework between them is not counted.")
        return None
    return Rework(tt, a, b, days, rework_areas(a, b, days), cutoff)


def rework_rounds(tts: Sequence[Timetable], note: Log = lambda m: None) -> List[Rework]:
    """Each proof against the one before it, timetable by timetable."""
    out = []
    for tt in tts:
        each = [*tt.proofs, tt]
        out += [got for a, b in zip(each, each[1:]) for got in [_reworked(tt, a, b, note)] if got is not None]
    if not any(tt.proofs for tt in tts):
        note("Warning: no timetable has two XMLs with the same dates, so there is no rework to count.")
    return out


def after_cutoffs(tts: Sequence[Timetable], dates: Sequence[_dt.date], note: Log = lambda m: None) -> List[Rework]:
    """For each cut-off date, the last proof exported on or before it against the last proof of its timetable (the
    first starting after it)."""
    out = []
    for day in dates:
        tt = next((t for t in tts if t.start > day), None)
        if tt is None:
            note(f"Warning: no timetable starts after the cut-off date {day:%d/%m/%Y}, so it is not counted.")
            continue
        each = [*tt.proofs, tt]
        if any(t.made is None for t in each):
            note(f"Warning: not every XML of {tt.name} says when it was exported, so the cut-off date {day:%d/%m/%Y} "
                 "is not counted.")
            continue
        base = next((t for t in reversed(each) if t.made is not None and t.made <= day), None)
        if base is None:
            note(f"Warning: no XML of {tt.name} was exported on or before the cut-off date {day:%d/%m/%Y}, so it is "
                 "not counted. Add the proof that was current then.")
            continue
        got = _reworked(tt, base, tt, note, day)
        if got is not None:
            out.append(got)
    return out


# ----------------------------------------------------------------------------------------------- the run
def default_name(tts: Sequence[Timetable]) -> str:
    from rstools.fsutil import safe_stem
    if not tts:
        return "Timetable work"
    if len(tts) == 1 and tts[0].proofs:
        return safe_stem(f"Timetable work – {tts[0].proofs[0].name} to {tts[0].name}")
    return safe_stem(f"Timetable work – {tts[0].name} to {tts[-1].name}")


def measure(xml_paths: Sequence[str], print_paths: Sequence[str] = (), periods: Sequence[Period] = (),
            operators: Sequence[str] = (), log: Log = lambda m: None, progress: Progress = lambda f, m: None,
            proofs: bool = False) -> Tuple[List[Timetable], List[Step], List[str]]:
    """The timetables in order and each change between two of them; the warnings. `proofs`: XMLs with the same dates
    are proofs of one timetable, each read as well."""
    from rstools.berthing import engine, splitcheck
    warnings: List[str] = []

    def note(m: str) -> None:
        if m.startswith("Warning:"):
            warnings.append(m)
        log(m)
    tts = timetables(xml_paths, note, proofs)
    if len(tts) < 2 and not periods and not any(tt.proofs for tt in tts):
        raise WorkError("Give at least two timetables' Attune XMLs (LTP exports), or name a scheme or period with "
                        "its STP XMLs.")
    if not tts:
        raise WorkError("Give the LTP timetable's Attune XML with the STP XMLs of the schemes or periods.")
    versions = place_prints(tts, print_paths, note)
    every = [t for tt in tts for t in (*tt.proofs, tt)]
    for n, tt in enumerate(every):
        progress(0.05 + 0.4 * n / len(every), f"Reading {tt.name}...")
        try:
            tt.survey = splitcheck.survey(tt.paths, log=note, operators=operators)
        except engine.BerthingError as exc:
            raise WorkError(str(exc)) from None
        if tt.survey.main is None:
            raise WorkError(f"{os.path.basename(tt.ltp)} has no unit diagrams to compare.")
    steps: List[Step] = []
    for n, (a, b) in enumerate(zip(tts, tts[1:])):
        progress(0.45 + 0.5 * n / max(1, len(tts) - 1), f"Comparing {a.name} with {b.name}...")
        days = shared_days(a, b)
        if not days:
            note(f"Warning: {a.name} and {b.name} share no weekday with trains, so that change is not measured.")
            continue
        kinds: Counter = Counter()
        step = Step(a, b, days, areas_of(a, b, days, versions, kinds), kinds)
        prev = steps[-1] if steps and steps[-1].after is a else None
        if prev is not None and prev.weekdays != days:
            both = prev.weekdays & days
            if both:
                step.like = (areas_of(a, b, both, versions), areas_of(prev.before, a, both, versions), both)
        steps.append(step)
    return tts, steps, warnings


def _pct(x: Optional[float]) -> Optional[float]:
    return round(x, 4) if x is not None else None


def _days_text(days: Set[int]) -> str:
    if days == set(range(7)):
        return "Every day"
    if days == set(range(5)):
        return "Mon to Fri"
    return ", ".join(DAY_NAMES[d] for d in sorted(days))


def step_rows(steps: Sequence[Step], weights: Dict[str, float]) -> List[list]:
    """The Work by change sheet's rows: each area's changed, split versions, work, share and against the change
    before; then the overall figure when weighted."""
    rows = []
    for n, s in enumerate(steps):
        mine, theirs = compared(steps, n)
        row: List[Any] = [s.label, _days_text(s.weekdays)]
        for key, _title in AREAS:
            a = s.areas.get(key)
            if a is None:
                row += [None] * 5
            else:
                b = theirs.get(key) if theirs is not None else None
                row += [a.changed, a.splits, a.work, _pct(a.share()), _pct(against(mine.get(key), b))]
        if weights:
            now = overall(s, weights)
            like_now = _weighted(mine, weights)
            then = _weighted(theirs, weights) if theirs is not None else None
            row += [now, _pct(like_now / then) if like_now is not None and then else None]
        rows.append(row)
    return rows


def write(tts: Sequence[Timetable], steps: Sequence[Step], periods: Sequence[Period], weights: Dict[str, float],
          path: str, warnings: Sequence[str] = (), rounds: Optional[Sequence[Rework]] = None,
          late: Optional[Sequence[Rework]] = None) -> str:
    """Save the workbook; returns the run's summary line."""
    from rstools import summarysheet
    from rstools import trainchange as TC
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    wb = new_workbook()
    heads = ["Change", "Weekdays compared"]
    groups = []
    col = 3
    for _key, title in AREAS:
        heads += ["Changed", "Split versions", "Work", "Share changed", "Against the change before"]
        groups.append((title, col, col + 4))
        col += 5
    if weights:
        heads += ["Overall (weighted)", "Against the change before"]
        groups.append(("Overall", col, col + 1))
    pct = "0%"
    formats = {c: pct for c in range(3, col) if (c - 3) % 5 in (3, 4)}
    if weights:
        formats[col + 1] = pct
        formats[col] = "0.0"
    rows = step_rows(steps, weights)
    add_sheet(wb, "Work by Change", heads, rows, [26, 14] + [10, 10, 9, 10, 12] * 3 + ([12, 12] if weights else []),
              formats=formats, groups=groups, heading="How much work each timetable change was",
              note="Work is each item changed between the two timetables' main parts (counted once however many "
                   "ways it changed) plus each split version in the new timetable that differs from its main part. "
                   "Share changed is the work against the new timetable's size. Against the change before: over 100% "
                   "is more work than the change before it, under 100% less.")
    ws = wb["Work by Change"]
    if len(rows) > 1:
        from openpyxl.chart import BarChart, Reference
        from openpyxl.chart.series import SeriesLabel
        chart = BarChart()
        chart.type = "col"
        chart.title, chart.y_axis.title = "Work in each change", "Items changed"
        first = 4                                       # (the heading, the note and the band of area names)
        for n, (key, title) in enumerate(AREAS):
            if all(s.areas.get(key) is None for s in steps):
                continue
            c = 5 + 5 * n
            data = Reference(ws, min_col=c, min_row=first + 1, max_row=first + len(rows))
            chart.add_data(data, titles_from_data=False)
            chart.series[-1].tx = SeriesLabel(v=title)
        chart.set_categories(Reference(ws, min_col=1, min_row=first + 1, max_row=first + len(rows)))
        chart.width, chart.height = 24, 9
        ws.add_chart(chart, f"A{first + len(rows) + 3}")
    kinds = [k for k in TC.ORDER]
    add_sheet(wb, "Train Changes", ["Change"] + kinds + ["Split versions", "Trains split"],
              [[s.label] + [s.kinds.get(k) or None for k in kinds]
               + [s.areas["trains"].splits or None, s.areas["trains"].split_items or None] for s in steps],
              [26] + [11] * (len(kinds) + 2), heading="Trains changed in each way",
              note="A train changed in several ways is counted under each; in the work it counts once.")
    add_sheet(wb, "Diagram Changes", ["Change", "Changed", "New", "Gone", "Split versions", "Diagrams split",
                                      "Diagrams in the new timetable"],
              [[s.label] + [v or None for v in (s.areas["diagrams"].changed, s.areas["diagrams"].new,
                                                s.areas["diagrams"].gone, s.areas["diagrams"].splits,
                                                s.areas["diagrams"].split_items)] + [s.areas["diagrams"].size]
               for s in steps], [26, 10, 10, 10, 12, 12, 14], heading="Unit diagrams",
              note="Changed takes in new and gone diagrams. A diagram is matched by its fleet and number.")
    if any("crew" in s.areas for s in steps):
        add_sheet(wb, "Crew Turn Changes", ["Change", "Changed", "New", "Gone", "Split versions that differ",
                                            "Turns split", "Turns in the new timetable"],
                  [[s.label] + ([v or None for v in (c.changed, c.new, c.gone, c.splits, c.split_items)] + [c.size]
                                if c is not None else [None] * 6) for s in steps for c in [s.areas.get("crew")]],
                  [26, 10, 10, 10, 14, 12, 14], heading="Crew turns",
                  note="From the crew prints given, each put with the timetable its turns' dates fall in. Crew work "
                       "is everything the crew does; a line's day code, the unit type and unit diagram numbers are "
                       "not crew work.")
    if periods:
        add_sheet(wb, "Schemes and Periods", ["Scheme or period", "From", "To", "STP trains", "STP diagrams"],
                  [[p.name, p.start, p.end, *period_work(tts, p)] for p in periods], [30, 12, 12, 12, 12],
                  formats={2: "dd/mm/yyyy", 3: "dd/mm/yyyy"}, heading="STP work in each scheme or period",
                  note="Each STP train and STP diagram version in the STP XMLs given that runs on any date of the "
                       "scheme or period.")
    if rounds is not None:
        _rework_sheet(add_sheet, wb, "Rework", rework_rows(rounds, steps), "Rework between proofs",
                      "Each proof of a timetable against the one before it. XMLs with the same dates are proofs of one "
                      "timetable, in the order they were exported; the last is the timetable in Work by Change. A "
                      "split version counts when it is new, gone or different since the earlier proof. Against the "
                      "timetable's change is all its rounds' work against its work from the timetable before (blank "
                      "where the weekdays compared differ). Crew turns are not counted, as a crew print does not say "
                      "which proof it was made from.",
                      ["Against the timetable's change: trains", "Against the timetable's change: unit diagrams"])
    if late is not None:
        _rework_sheet(add_sheet, wb, "After Cut-off", [[f"{r.cutoff:%d/%m/%Y}" if r.cutoff else "", *_rework_row(r)]
                                                       for r in late],
                      "Changes after each cut-off date",
                      "The last proof exported on or before the cut-off date against the last proof. An XML says when "
                      "it was exported, not when each train was changed, so changes made between that export and the "
                      "cut-off date are counted as well, and one made and taken back is not. Crew turns are not "
                      "counted.",
                      [], "Cut-off date")
    lines = [f"{n}. {tt.name}: {tt.start:%d/%m/%Y} to {tt.end:%d/%m/%Y}"
             + (f", with {plural(len(tt.stp), 'STP XML')}" if tt.stp else "")
             + (f", crew prints {', '.join(os.path.basename(p) for p in tt.prints)}" if tt.prints else "")
             + (f", after {plural(len(tt.proofs), 'earlier proof')} ({', '.join(p.name for p in tt.proofs)})"
                if tt.proofs else "") + "." for n, tt in enumerate(tts, 1)]
    for st in steps:
        if st.like is not None:
            lines.append(f"{st.label} is set against the change before on {_days_text(st.like[2])} only, the "
                         "weekdays both changes cover.")
    if weights:
        lines.append("Weights for the overall figure: " + ", ".join(f"{k} {v:g}" for k, v in weights.items()) + ".")
    text = summary_text(steps) if steps or not (rounds or late) else ""
    text = " ".join(t for t in (text, rework_text(rounds or ()), rework_text(late or ())) if t)
    summarysheet.add(wb, "What was measured", ["Timetables, in date order:", *lines, "Found: " + text]
                     + [w.removeprefix("Warning: ") for w in warnings])
    save(wb, path, "Work by Change")
    return text


def _rework_row(r: Rework) -> List[Any]:
    out: List[Any] = [r.timetable.name, r.before.name, r.before.made, r.after.name, r.after.made,
                      _days_text(r.weekdays)]
    for key in ("trains", "diagrams"):
        a = r.areas[key]
        out += [a.changed, a.splits, a.work]
    return out


def rework_rows(rounds: Sequence[Rework], steps: Sequence[Step]) -> List[list]:
    """Each round, then all of each timetable's rounds against its own change from the timetable before."""
    rows: List[list] = []
    for tt in {id(r.timetable): r.timetable for r in rounds}.values():
        mine = [r for r in rounds if r.timetable is tt]
        rows += [[n, *_rework_row(r), None, None] for n, r in enumerate(mine, 1)]
        step = next((s for s in steps if s.after is tt), None)
        like = step if step is not None and all(r.weekdays == step.weekdays for r in mine) else None
        total: List[Any] = ["All", tt.name, mine[0].before.name, mine[0].before.made, tt.name, tt.made, None]
        shares: List[Any] = []
        for key in ("trains", "diagrams"):
            areas = [r.areas[key] for r in mine]
            work = sum(a.work for a in areas)
            total += [sum(a.changed for a in areas), sum(a.splits for a in areas), work]
            own = like.areas[key].work if like is not None else 0
            shares.append(_pct(work / own) if own else None)
        rows.append(total + shares)
    return rows


def _rework_sheet(add_sheet, wb, title: str, rows: List[list], heading: str, note: str, more: List[str],
                  first: str = "Round") -> None:
    heads = [first, "Timetable", "From", "Exported", "To", "Exported", "Weekdays compared"] + [
        "Changed", "Split versions", "Work"] * 2 + more
    add_sheet(wb, title, heads, rows, [11, 24, 24, 12, 24, 12, 14] + [10, 10, 9] * 2 + [16] * len(more),
              formats={4: "dd/mm/yyyy", 6: "dd/mm/yyyy", 14: "0%", 15: "0%"} if more else
              {4: "dd/mm/yyyy", 6: "dd/mm/yyyy"},
              groups=[("Trains", 8, 10), ("Unit diagrams", 11, 13)], heading=heading, note=note)


def rework_text(found: Sequence[Rework]) -> str:
    """The rework, or the changes after each cut-off date, in a sentence a timetable or date."""
    out = []
    if found and found[0].cutoff is None:
        for tt in {id(r.timetable): r.timetable for r in found}.values():
            mine = [r for r in found if r.timetable is tt]
            out.append(f"{tt.name}: {plural(len(mine), 'round')} of rework, "
                       f"{plural(sum(r.areas['trains'].work for r in mine), 'train')} and "
                       f"{plural(sum(r.areas['diagrams'].work for r in mine), 'unit diagram')} of work.")
    else:
        out = [f"{r.timetable.name} after {r.cutoff:%d/%m/%Y}: {plural(r.areas['trains'].work, 'train')} and "
               f"{plural(r.areas['diagrams'].work, 'unit diagram')} of work." for r in found]
    return " ".join(out)


def summary_text(steps: Sequence[Step]) -> str:
    if not steps:
        return "No change between two timetables was measured."
    out = []
    for n, s in enumerate(steps):
        t = s.areas["trains"]
        bit = f"{s.label}: {plural(t.work, 'train')} of work ({_share_words(t.share())})"
        mine, theirs = compared(steps, n)
        r = against(mine["trains"], theirs["trains"]) if theirs is not None else None
        if r is not None:
            bit += f", {_against_words(r)} the change before"
        out.append(bit)
    return "; ".join(out) + "."


def _share_words(x: Optional[float]) -> str:
    return f"{x:.0%} of the trains" if x is not None else "no trains"


def _against_words(r: float) -> str:
    if abs(r - 1) < 0.005:
        return "the same as"
    return f"{abs(r - 1):.0%} {'more' if r > 1 else 'less'} than"


def run(xml_paths: Sequence[str], out_dir: str = "", name: str = "", print_paths: Sequence[str] = (),
        periods: Sequence[str] = (), weights: str = "", operators: Sequence[str] = (), log: Log = lambda m: None,
        progress: Progress = lambda f, m: None, rework: bool = False, cutoffs: str = "") -> Done:
    """Measure the work of each change between the timetables given and save the workbook in `out_dir` (a new file,
    never over another). `rework`: each proof of a timetable against the one before as well; `cutoffs`: the changes
    made after these dates."""
    from rstools.fsutil import output_folder, unique_stem
    got_periods = parse_periods(periods)
    got_weights = parse_weights(weights)
    got_cutoffs = parse_cutoffs(cutoffs)
    tts, steps, warnings = measure(xml_paths, print_paths, got_periods, operators, log, progress,
                                   rework or bool(got_cutoffs))

    def note(m: str) -> None:
        warnings.append(m)
        log(m)
    if rework or got_cutoffs:
        progress(0.9, "Comparing the proofs...")
    rounds = rework_rounds(tts, note) if rework else None
    late = after_cutoffs(tts, got_cutoffs, note) if got_cutoffs else None
    progress(0.95, "Writing the workbook...")
    folder = output_folder(out_dir)
    stem = unique_stem(folder, name or default_name(tts), (".xlsx",))
    path = os.path.join(folder, stem + ".xlsx")
    text = write(tts, steps, got_periods, got_weights, path, warnings, rounds, late)
    progress(1.0, "Done")
    return Done(path, text, warnings)
