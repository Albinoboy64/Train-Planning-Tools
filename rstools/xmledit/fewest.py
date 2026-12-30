"""The fewest unit diagrams an XML's work can be told in: a numbering that lets the most versions be one diagram, and
the merges it allows. What may be merged is what the merge check calls identical (rstools.statspack.merges): the same
trains by Attune's own version of each, notes, coupled units and next-day number, that number leading to the same train
(nexttrain), Monday to Friday days side by side, and no date added. With a VPT, its versions of each train must be the
same one as well.

A diagram's number is on others too, in the next-day notes that lead to it and the units coupled to it, so no number can
be chosen on its own. `Board` holds a number for each version and changes them two numbers at a time (on the dates where
they would meet, all that have either swap), so no number is ever on two diagrams on one date and no new number is
used. `search` makes such changes, keeps those that help, and now and then one that does not, fewer as it goes on."""
from __future__ import annotations

import math
import random
from collections import defaultdict
from dataclasses import dataclass, field
from operator import eq
from typing import AbstractSet, Callable, Dict, FrozenSet, List, Optional, Sequence, Set, Tuple

from rstools.berthing.xmlread import Move
from rstools.naming import agree, join_and, natural_key, plural
from rstools.rsid import days_words

from . import versions
from .nexttrain import words as next_words
from .model import _NOTE, Diagram, Diagrams, Step, TrainVersion, _sharing, _with, once, train_runs

ONE = 1000                              # what a diagram counts for in the search; the rest are parts of one
NUMBER, LINKS = 150, 150                # two versions that could merge having one number, and what they lead to too
CHANGED = 1                             # a version given a new number
WARM = 700                              # how much worse a change may be at first (it falls to nothing)
TRIES, LEAST, MOST = 20, 15_000, 50_000      # changes tried for each pair that could merge, and in all
DEPTHS = (0, 1, 2, 4)                   # how far along the next days and coupled units a change is followed


# ------------------------------------------------------------------------------------------------ the VPT's versions
class TrainSplits:
    """The versions a VPT (vptedit.model.Timetable) has of each of an XML's trains."""

    def __init__(self, doc: Diagrams, vpt) -> None:
        self.doc, self.name = doc, vpt.name
        self.by_key, self.by_id = {}, defaultdict(list)
        for t in vpt.rows:
            if not t.cancelled:
                self.by_key[t.head.text(6)] = t
                self.by_id[t.id, _plan(t.head.text(3))].append(t)
        self._runs = {t.n: doc.bits(t.days, *t.dates) for t in vpt.rows}
        self._kept: Dict[Tuple[str, int], Tuple[int, ...]] = {}
        self.trains = {t.n: t for t in vpt.rows}
        used = {m.key for d in doc.rows for m in d.raw.moves}
        self.used = len(used)
        self.missing = sum(1 for key in used if (t := doc.xml.trains.get(key)) is not None and not self._found(t))

    def _found(self, t: TrainVersion) -> List:
        one = self.by_key.get(t.key)
        same = self.by_id.get((t.id, _plan(t.plan)), [])
        return same or ([one] if one is not None and one.id == t.id else [])

    def of(self, key: str, runs: int) -> Tuple[int, ...]:
        """The VPT's versions of an XML train that run on some of these dates, by their number in the file."""
        got = self._kept.get((key, runs))
        if got is None:
            t = self.doc.xml.trains.get(key)
            got = () if t is None else tuple(v.n for v in self._found(t) if self._runs[v.n] & runs)
            self._kept[key, runs] = got
        return got


    def words(self, some: Sequence[int]) -> str:
        """The days and dates of versions of a train."""
        return ", ".join(_span(self.trains[n].days, *self.trains[n].dates) for n in some)

    def apart(self, a: Sequence[int], b: Sequence[int]) -> List[str]:
        """What differs between two versions of a train besides their days and dates."""
        from rstools.timetable.daymerge import vpt_parts
        one, two = (vpt_parts(t.head.cells, [leg.cells for leg in t.legs])
                    for t in (self.trains[a[0]], self.trains[b[0]]))
        return sorted(part for part in {**one, **two} if one.get(part) != two.get(part))


def _plan(text: str) -> str:
    return (text.strip().upper() or "L")[:1]


def _dates_of(d: Diagram, m: Move, t: Optional[TrainVersion]) -> int:
    """The dates a diagram's train runs on: one that starts after midnight is the next day's, one already on its way
    then is not."""
    at = [c.dep for c in t.calls if c.loc == m.origin and c.dep is not None] if t is not None else []
    return d.runs << max(0, min((round((m.dep - dep) / 86400) for dep in at), default=m.dep // 86400))


# ---------------------------------------------------------------------------------------------------- the numbering
class Board:
    """A number for each version, and how many diagrams that makes. Numbers and what is compared are held as whole
    numbers, so the search is the same each time."""

    def __init__(self, doc: Diagrams, among: Optional[AbstractSet[int]] = None, splits: Optional[TrainSplits] = None,
                 gaps: bool = False) -> None:
        self.doc, self.rows, self.gaps = doc, list(doc.rows), gaps
        self._ids: Dict[object, int] = {}
        rows = self.rows
        self.names = once(d.key for d in rows)
        code = {key: i for i, key in enumerate(self.names)}
        self.num = [code[d.key] for d in rows]
        self.first = tuple(self.num)
        self.pool = [self._id((d.raw.depot, d.raw.fleet)) for d in rows]
        # an STP diagram stands in for the LTP one of its number, so that number stays where it is
        stp = {d.key for d in rows if d.raw.type == "S"}
        self.fixed = {i for i, d in enumerate(rows) if d.key in stp or (among is not None and d.n not in among)}
        self.apart = {i for i, d in enumerate(rows) if among is not None and d.n not in among}
        self.at: Dict[int, Set[int]] = defaultdict(set)
        for i, n in enumerate(self.num):
            self.at[n].add(i)
        self.runs = [d.runs for d in rows]
        self.slots: List[Tuple[int, ...]] = []              # versions some version names together, or () a number
        self.said: List[Tuple[int, ...]] = []               # ... and the numbers they have now
        self.links: List[Tuple[int, ...]] = []              # {version: the slots that must read the same to merge}
        self.nexts: Set[int] = set()
        self.bare: List[int] = []                           # {version: what it is, less its next day}
        self.own: List[List[Tuple[str, Tuple[int, ...]]]] = []      # each move's train: its key, and the VPT's versions
        self.nextday = [doc.nexts.of(d.unit) for d in rows]             # ... and the trains it leads to
        self.kinds, self.work = self._read(splits)
        self.users: Dict[int, Set[int]] = defaultdict(set)
        self.inside: Dict[int, Set[int]] = defaultdict(set)
        for i, links in enumerate(self.links):
            for k in links:
                self.users[k].add(i)
        for k, some in enumerate(self.slots):
            for i in some:
                self.inside[i].add(k)
        self.length = [len(v) for v in self.said]
        self._covers: Dict[FrozenSet[int], int] = {}
        self.sign = [self._sign(i) for i in range(len(rows))]
        self.numbers = [sign[1:] for sign in self.sign]     # the numbers in each as the file has them
        self.groups: Dict[Tuple, Set[int]] = defaultdict(set)
        for i, sign in enumerate(self.sign):
            self.groups[sign].add(i)
        self.count = sum(self._cover(g) for g in self.groups.values())
        self._pair_up()

    def _id(self, thing: object) -> int:
        return self._ids.setdefault(thing, len(self._ids))

    def _read(self, splits: Optional[TrainSplits]) -> Tuple[List[int], List[int]]:
        """What each version is, less every unit number in it (its trains by Attune's version of each, then by what
        they are), and the slots that hold those numbers."""
        from rstools.statspack.merges import train_fp
        rows, doc = self.rows, self.doc
        place = {d.n: i for i, d in enumerate(rows)}
        fleets = {d.key: d.raw.fleet for d in rows}
        sharing = _sharing(rows, {way for d in rows for way in d.ways})
        known: Dict[object, int] = {}

        def slot(found: Sequence[int], name: str) -> int:
            key = tuple(sorted(found)) or name
            if key not in known:
                known[key] = len(self.slots)
                self.slots.append(tuple(sorted(found)))
                self.said.append(self._numbers(self.slots[-1]) if found else (-1 - self._id(name),))
            return known[key]
        looks = {key: self._id((t.id[:4], train_fp(t))) for key, t in doc.xml.trains.items()}
        kinds, work = [], []
        for i, d in enumerate(rows):
            links: List[int] = []
            moves, own = [], []
            for way, m in zip(d.ways, d.unit.moves):
                units = once(m.coupled)
                train = splits.of(m.key, _dates_of(d, m, doc.xml.trains.get(m.key))) if splits is not None else ()
                own.append((m.key, train))
                moves.append((looks.get(m.key), way[1:], m.arr, tuple(fleets.get(k, "") for k in units),
                              units.index(d.key) if d.key in units else 0))
                if len(units) > 1:
                    beside = _with(d, sharing[way])
                    links += [slot([place[x.n] for x in beside if x.key == k], k) for k in units if k != d.key]
            on: Dict[object, int] = defaultdict(int)
            for day, note, gap in d.followed():
                on[note.text] |= (d.runs & doc.on(day)) << gap
            for note in d.said:
                k = slot([place[x.n] for x in doc.versions(note.key) if x.runs & on.get(note.text, 0)], note.key)
                self.nexts.add(k)
                links.append(k)
            work.append(self._id((d.raw.type, d.raw.depot, tuple(moves), _rest(d),
                                  i if i in self.apart else -1, self.nextday[i])))
            self.bare.append(self._id((d.raw.type, d.raw.depot, tuple(moves), _rest(d), tuple(own))))
            self.own.append(own)
            kinds.append(self._id((work[-1], tuple(own))))
            self.links.append(tuple(links))
        return kinds, work

    def _numbers(self, some: Sequence[int]) -> Tuple[int, ...]:
        return tuple(sorted({self.num[i] for i in some}))

    def _sign(self, i: int) -> Tuple:
        return self.kinds[i], self.num[i], tuple([self.said[k] for k in self.links[i]])

    def _cover(self, group: AbstractSet[int]) -> int:
        if len(group) < 2:
            return len(group)
        key = frozenset(group)
        got = self._covers.get(key)
        if got is None:
            got = self._covers[key] = len(self.joined(sorted(group)))
        return got

    def joined(self, some: Sequence[int]) -> List[List[int]]:
        """Which of these versions, alike in everything, to make one."""
        return [[some[k] for k in part]
                for part in versions.joined(self.doc, [self.runs[i] for i in some], gaps=self.gaps)]

    def _pair_up(self) -> None:
        """The pairs that would be one diagram had they one number."""
        alike: Dict[int, List[int]] = defaultdict(list)
        for i, kind in enumerate(self.kinds):
            alike[kind].append(i)
        self.pairs = [(i, j) for some in alike.values() for at, i in enumerate(some) for j in some[at + 1:]
                      if not self.runs[i] & self.runs[j]
                      and len(self.joined([i, j])) == 1]
        self.paired: Dict[int, List[int]] = defaultdict(list)
        for p, (i, j) in enumerate(self.pairs):
            self.paired[i].append(p)
            self.paired[j].append(p)
        self.near = [self._near(p) for p in range(len(self.pairs))]

    def _near(self, p: int) -> int:
        i, j = self.pairs[p]
        if self.num[i] != self.num[j]:
            return 0
        a, b = self.sign[i], self.sign[j]
        return NUMBER + (LINKS if a == b else LINKS * sum(map(eq, a[2], b[2], strict=True)) // len(a[2]))

    def swap(self, j: int, number: int) -> Optional[Dict[int, int]]:
        """The changes that give a version another's number: the versions of the two numbers that would meet on a date
        swap them (None: one of those has to keep its own)."""
        own = self.num[j]
        some, left = {j}, [j]
        while left:
            x = left.pop()
            if x in self.fixed or self.pool[x] != self.pool[j]:
                return None
            for y in self.at[number if self.num[x] == own else own]:
                if y not in some and self.runs[y] & self.runs[x]:
                    some.add(y)
                    left.append(y)
        return {x: number if self.num[x] == own else own for x in some}

    def put(self, changes: Dict[int, int]) -> Tuple[int, Dict[int, int]]:
        """Changes made: how much worse that is, and what puts them back."""
        back = {i: self.num[i] for i in changes}
        worse = 0
        for i, n in changes.items():
            worse += CHANGED * ((n != self.first[i]) - (back[i] != self.first[i]))
            self.at[back[i]].discard(i)
            self.at[n].add(i)
            self.num[i] = n
        touched = set(changes)
        for k in {k for i in changes for k in self.inside.get(i, ())}:
            now = self._numbers(self.slots[k])
            if now != self.said[k]:
                if k in self.nexts:                         # (one next day never becomes two)
                    worse += 10 * ONE * (max(len(now), self.length[k]) - max(len(self.said[k]), self.length[k]))
                self.said[k] = now
                touched |= self.users.get(k, set())
        moved = [(i, was, now) for i in touched if (was := self.sign[i]) != (now := self._sign(i))]
        signs = {sign for _i, was, now in moved for sign in (was, now)}
        before = sum(self._cover(self.groups[sign]) for sign in signs if sign in self.groups)
        for i, was, now in moved:
            self.groups[was].discard(i)
            self.groups[now].add(i)
            self.sign[i] = now
        after = 0
        for sign in signs:
            after += self._cover(self.groups[sign])
            if not self.groups[sign]:
                del self.groups[sign]
        self.count += after - before
        worse += ONE * (after - before)
        for p in {p for i in touched for p in self.paired.get(i, ())}:
            near = self._near(p)
            worse -= near - self.near[p]
            self.near[p] = near
        return worse, back

    def align(self, i: int, j: int, depth: int) -> Tuple[int, List[Dict[int, int]]]:
        """Version `j` given `i`'s number, and so on for what each leads to, `depth` steps along."""
        worse, done = 0, []
        left, seen = [(i, j, depth)], set()
        for x, y, more in left:                             # (it grows as it goes)
            if (x, y) in seen:
                continue
            seen.add((x, y))
            if self.num[x] != self.num[y]:
                changes = self.swap(y, self.num[x])
                if changes is None:
                    continue
                by, back = self.put(changes)
                worse += by
                done.append(back)
            if more:
                left += [(self.slots[a][0], self.slots[b][0], more - 1) for a, b in zip(self.links[x], self.links[y])
                         if self.said[a] != self.said[b] and self.slots[a] and self.slots[b]
                         and self.pool[self.slots[a][0]] == self.pool[self.slots[b][0]]]
        return worse, done

    def search(self, tick: Callable[[int, int], None] = lambda n, of: None, seed: int = 1) -> None:
        tries = min(max(TRIES * len(self.pairs), LEAST), MOST) if self.pairs else 0
        rnd = random.Random(seed)
        for n in range(tries):
            if n % 500 == 0:
                tick(n, tries)
            i, j = self.pairs[rnd.randrange(len(self.pairs))]
            if self.sign[i] == self.sign[j]:
                continue
            if rnd.random() < .5:
                i, j = j, i
            worse, done = self.align(i, j, rnd.choice(DEPTHS))
            warm = WARM * (1 - n / tries) ** 2
            if worse > 0 and rnd.random() >= math.exp(-worse / (warm + 1)):
                for back in reversed(done):
                    self.put(back)
        self._fewest_changes()

    def _fewest_changes(self) -> None:
        """Which number is which does not matter to the merges, so each set of versions sharing one takes the number
        that most of them had."""
        kept = {self.num[i] for i in self.fixed}
        pools: Dict[int, Set[int]] = defaultdict(set)
        have: Dict[Tuple[int, int], int] = defaultdict(int)         # (number now, number at first) -> how many
        for i, n in enumerate(self.num):
            if n not in kept:
                pools[self.pool[i]].add(n)
            have[n, self.first[i]] += 1
        for pool in {*pools}:
            pools[pool] = {n for n in pools[pool] if all(self.pool[i] == pool for i in self.at[n])}
        now = {n: n for some in pools.values() for n in some}
        for some in pools.values():
            order = sorted(some)
            again = True
            while again:
                again = False
                for at, a in enumerate(order):
                    for b in order[at + 1:]:
                        if have[a, now[b]] + have[b, now[a]] > have[a, now[a]] + have[b, now[b]]:
                            now[a], now[b] = now[b], now[a]
                            again = True
        self.put({i: now[n] for i, n in enumerate(self.num) if now.get(n, n) != n})

    def changes(self) -> List[Tuple[Diagram, str]]:
        return [(d, self.names[n]) for d, n, was in zip(self.rows, self.num, self.first) if n != was]


def _rest(d: Diagram) -> Tuple:
    """What a diagram says and does besides its trains, less the number and days in its next-day notes."""
    from rstools.timetable.daymerge import code_free
    notes: List[object] = []
    for text in map(str, d.unit.notes):
        m = _NOTE.match(text)
        notes.append(code_free(text)[0] if m is None else (m.group(3), m.group(4), m.group(6),
                                                                      text[m.end():].strip()))
    return d.raw.fleet, versions.stands(d), tuple(notes), d.raw.static_loc


# ------------------------------------------------------------------------------------------------------- the whole job
@dataclass
class Held:
    """Diagrams that would be one, but for a train split between them or the train they work the next day."""
    rows: List[Diagram]
    saves: int                          # how many fewer there would be
    why: str


@dataclass
class Plan:
    """A numbering and the merges it allows, for diagrams as they are now."""
    before: int
    after: int
    changes: List[Tuple[Diagram, str]]              # (version, its new number)
    merges: List[versions.Merge]                    # (their diagrams still have the numbers they have now)
    held: List[Held]
    splits: Optional[TrainSplits] = None
    numbers: Dict[int, str] = field(default_factory=dict)       # {version: its new number}

    def number(self, m: versions.Merge) -> str:
        """The number a merged diagram has."""
        return self.numbers.get(m.rows[0].n, m.rows[0].key)


def work_out(doc: Diagrams, rows: Sequence[Diagram], vpt=None,
             tick: Callable[[int, int], None] = lambda n, of: None, gaps: bool = False) -> Plan:
    """The numbering and merges that leave the fewest of `rows`; no other diagram is renumbered or merged. `vpt`: the
    timetable whose train versions are kept apart too. `gaps`: any weekdays together (MWFO), as the merge check can."""
    from rstools.statspack import merges as M
    among = {d.n for d in rows}
    splits = TrainSplits(doc, vpt) if vpt is not None else None
    board = Board(doc, None if len(among) == len(doc.rows) else among, splits, gaps)
    first = list(board.sign)
    board.search(tick)
    changes = board.changes()
    merges, whole = [], []
    for _sign, some in sorted(board.groups.items(), key=lambda kv: min(kv[1])):
        for group in board.joined(sorted(some)):
            if not versions.keeps_next([board.rows[i] for i in group]):
                whole += [[i] for i in group]
                continue
            whole.append(group)
            if len(group) > 1:
                kind = versions.SAME if len({first[i] for i in group}) == 1 else M.RENUMBERED
                merges.append(versions.Merge(kind, [board.rows[i] for i in group], sum(board.runs[i] for i in group)))
    numbers = {d.n: new for d, new in changes}
    plan = Plan(len(rows), len(whole) - len(board.apart), changes, merges, _held(board, whole, splits), splits, numbers)
    plan.merges.sort(key=lambda m: (m.kind != versions.SAME, natural_key(plan.number(m)), m.runs & -m.runs))
    return plan


def _held(board: Board, whole: Sequence[Sequence[int]], splits: Optional[TrainSplits]) -> List[Held]:
    """What a train split keeps apart, once all that can be merged is, and what the next day's train does."""
    doc = board.doc
    alike: Dict[int, List[Sequence[int]]] = defaultdict(list)
    for group in whole:
        if group[0] not in board.apart:
            alike[board.work[group[0]]].append(group)
    out = []
    for some in alike.values():
        if len({board.kinds[g[0]] for g in some}) < 2:
            continue
        for part in versions.joined(doc, [sum(board.runs[i] for i in g) for g in some], gaps=board.gaps):
            groups = [some[k] for k in part]
            if len({board.kinds[g[0]] for g in groups}) > 1:
                out.append(Held([board.rows[i] for g in groups for i in g], len(groups) - 1,
                                _split_words(board, [g[0] for g in groups], splits)))
    return sorted(out + _other_next(board, whole), key=lambda h: natural_key(h.rows[0].key))


def _other_next(board: Board, whole: Sequence[Sequence[int]]) -> List[Held]:
    """Versions of one number that are alike, their next-day numbers too, but whose next day is another train."""
    doc, out = board.doc, []
    alike: Dict[Tuple, List[Sequence[int]]] = defaultdict(list)
    for group in whole:
        d = board.rows[group[0]]
        if group[0] not in board.apart and d.said:
            alike[board.bare[group[0]], board.numbers[group[0]]].append(group)
    for some in alike.values():
        if len({board.nextday[g[0]] for g in some}) < 2:
            continue
        for part in versions.joined(doc, [sum(board.runs[i] for i in g) for g in some], gaps=board.gaps):
            groups = [some[k] for k in part]
            if len({board.nextday[g[0]] for g in groups}) > 1:
                rows = [board.rows[g[0]] for g in groups]
                out.append(Held([board.rows[i] for g in groups for i in g], len(groups) - 1,
                                f"The next day is {rows[0].said[0].key} each time, but its train differs: " + "; ".join(
                                    f"{days_words(frozenset().union(*(board.rows[i].days for i in g)))} "
                                    f"{next_words(doc.nexts.of(d.unit), doc.xml.locations)}"
                                    for g, d in zip(groups, rows)) + "."))
    return out


def _split_words(board: Board, some: Sequence[int], splits: Optional[TrainSplits]) -> str:
    """Which trains are split between versions, and whether the VPT has any other difference between them."""
    doc, a = board.doc, some[0]
    found: Dict[str, Tuple[List[str], List[str]]] = {}
    for b in some[1:]:
        for m, x, y in zip(board.rows[a].unit.moves, board.own[a], board.own[b]):
            if x == y or m.train in found:
                continue
            if splits is None or not x[1] or not y[1]:
                found[m.train] = ([_days_of(doc, key) for key, _v in (x, y)], [])
            elif x[1] == y[1]:
                return (f"{m.train} is one train in {splits.name} but two in the XML, so the XML may be out of date. "
                        "Export it from Attune again.")
            else:
                found[m.train] = ([splits.words(v) for _key, v in (x, y)], splits.apart(x[1], y[1]))
    name, (parts, differs) = next(iter(found.items()))
    more = f", and {plural(len(found) - 1, 'other train')}" if len(found) > 1 else ""
    words = f"{name} is split ({' and '.join(once(parts))}){more}."
    every = once(part for _name, (_parts, some_parts) in found.items() for part in some_parts)
    if splits is None:
        return words
    if every:
        return f"{words} The versions also differ in their {join_and(every)}."
    return (f"{words} The VPT has no other difference, so merge {agree(len(found), 'the train', 'the trains')} in "
            "Attune first.")


def _days_of(doc: Diagrams, key: str) -> str:
    t = doc.xml.trains.get(key)
    return "" if t is None else _span(t.days, *doc.span_of(train_runs(doc, t)))


def _span(days: AbstractSet[int], first, last) -> str:
    return f"{days_words(days)} {first:%d/%m/%Y} to {last:%d/%m/%Y}"


def apply(doc: Diagrams, plan: Plan, chosen: Sequence[versions.Merge]) -> Step:
    """The plan's numbers given and these of its merges made, as one action."""
    at = len(doc.done)
    versions.renumber(doc, plan.changes)
    versions.merge(doc, [versions.Merge(m.kind, [doc.row(d.n) for d in m.rows], m.runs) for m in chosen])
    done = doc.done[at:]
    label = f"{plural(len(plan.changes), 'diagram')} renumbered and {plural(len(chosen), 'merge')} made"
    if not done:
        return Step(label)
    before, after = done[0].before, done[-1].after
    step = Step(label, doc.differences({d.n: d for d in before}, after), before, after)
    doc.done[at:] = [step]
    return step


def now(doc: Diagrams, rows: Sequence[Diagram]) -> str:
    """The versions as they are: 'BI7 MO, TO; BI9 WO', with their dates where those are not the same weeks."""
    from rstools.statspack.merges import period
    several = len({period(d.raw.type, d.raw.start, d.raw.end) for d in rows}) > 1
    by: Dict[str, List[str]] = {}
    for d in rows:
        by.setdefault(d.key, []).append(d.dates_words() if several else days_words(d.days))
    return "; ".join(f"{key} {', '.join(some)}" for key, some in by.items())


def words(plan: Plan) -> str:
    """What the plan does, over its list."""
    vpt = plan.splits
    if plan.merges:
        said = [f"{plural(plan.before, 'diagram')} {agree(plan.before, 'becomes', 'become')} {plan.after:,}. "
                + (f"{len(plan.changes):,} of them {agree(len(plan.changes), 'takes', 'take')} another number, and the "
                   "next-day notes and coupled units follow. " if plan.changes else "None needs another number. ")
                + "Every train is worked on the same dates as before, and every next day stays as it is.",
                "Each row is one diagram made from several. Any you untick stay apart, with the numbers given."]
    else:
        said = ["No other numbers would let more of these diagrams merge."]
    if vpt is None:
        said.append("No VPT was given, so only the train splits in the XML are known.")
    else:
        said.append(f"No days are merged where {vpt.name} has a train split between them.")
        if vpt.missing:
            said.append(f"{vpt.missing:,} of the {plural(vpt.used, 'train')} the diagrams work "
                        f"{agree(vpt.missing, 'is', 'are')} not in it: check that the two are the same timetable.")
    return " ".join(said)
