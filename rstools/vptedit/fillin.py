"""Details worked out from the trains like each other in a VPT: blanks that can be filled in, and trains whose detail
is not the one others like them have (5.0.90).

A train's detail is compared with other headcodes' trains: those of its kind on its route with its stops, else on its
route, else any passenger train (or not) with its route and stops, else its kind alone, taking the first group with
enough trains that nearly all agree. Its own headcode's other versions are left out, as they often share one mistake."""
from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from typing import Callable, Dict, Hashable, List, Sequence, Tuple

from .model import BY_KEY, Batch, Timetable, Train

ENOUGH = 5                             # trains of other headcodes a group needs
AGREE = 0.98                           # and how many of them must have the same
FILLS = ("category", "load", "power", "service")       # never rightly blank, so a blank one can be filled in
LOOKS = ("category", "load", "power", "service", "chars")       # and those listed when they differ


@dataclass(frozen=True)
class Odd:
    """A train's detail that is not what trains like it have. `fill`: it is blank, and can be filled in."""
    train: Train
    key: str
    was: str
    like: str
    agree: int
    of: int

    @property
    def fill(self) -> bool:
        return not self.was and self.key in FILLS

    @property
    def name(self) -> str:
        return BY_KEY[self.key].name

    @property
    def why(self) -> str:
        return f"{self.agree:,} of {self.of:,} trains like it"


def _groups(trains: Sequence[Train]) -> List[Callable[[Train], Hashable]]:
    stops = {t.n: tuple(sorted({c.loc for c in t.calls() if c.kind == "S"})) for t in trains}
    return [lambda t: (t.id[:2], t["origin"], t["dest"], stops[t.n]),
            lambda t: (t.id[:2], t["origin"], t["dest"]),
            lambda t: (t.id[:1] in ("1", "2"), t["origin"], t["dest"], stops[t.n]),
            lambda t: t.id[:2]]


def look(tt: Timetable) -> List[Odd]:
    """Every train's detail that differs from the trains like it, those that can be filled in first."""
    trains = [t for t in tt.trains if not t.cancelled]
    groups = _groups(trains)
    out: List[Odd] = []
    for key in LOOKS:
        counted: List[Dict[Hashable, Dict[str, Counter]]] = []
        for group in groups:
            count: Dict[Hashable, Dict[str, Counter]] = defaultdict(lambda: defaultdict(Counter))
            for t in trains:
                count[group(t)][t.headcode][t[key]] += 1
            counted.append(count)
        for t in trains:
            for group, count in zip(groups, counted):
                others: Counter = Counter()
                for headcode, values in count[group(t)].items():
                    if headcode != t.headcode:
                        others.update(values)
                of = sum(others.values())
                if of < ENOUGH:
                    continue
                like, agree = others.most_common(1)[0]
                if agree >= AGREE * of:
                    if like != t[key]:
                        out.append(Odd(t, key, t[key], like, agree, of))
                    break
    return sorted(out, key=lambda o: (not o.fill, LOOKS.index(o.key), o.train.n))


def put(tt: Timetable, chosen: Sequence[Odd]) -> Batch:
    """The chosen details set to what the trains like them have, as one action."""
    return tt.set_each([(o.train, o.key, o.like) for o in chosen], "Details set from trains like each other")


def rsids(tt: Timetable, earlier: str) -> Tuple[List[Tuple[Train, str, str]], List[Train], List[Train]]:
    """Every GTR passenger train's RSID as the RSID check fills it in (rstools.rsid.fill), from the earlier
    timetable's VPT or RSID list ('' for none): rows for Timetable.set_each, the trains still with none, and the
    association portions whose other portion has another number."""
    from rstools import rsid
    trains = rsid.from_records([t.head.cells for t in tt.trains],
                               {t.head.cells[6]: [leg.cells for leg in t.legs] for t in tt.trains})
    before = rsid.read(earlier) if earlier else []
    rsid._brands(trains)
    rsid._brands(before)
    ctx = rsid.Context(rsid.groups(), rsid.Places())
    rows: List[Tuple[Train, str, str]] = []
    none = []
    filled = rsid.fill(trains, before, ctx)
    for f in filled:
        t = tt.trains[int(f.was.ref.split()[1]) - 1]
        if f.now.number:
            rows += [(t, key, to) for key, to in (("rsid", f.now.number), ("portion", f.now.portion)) if to != t[key]]
        else:
            none.append(t)
    return rows, none, [tt.trains[int(t.ref.split()[1]) - 1] for t in rsid.unpaired([f.now for f in filled])]


def alone_words(alone: Sequence[Train]) -> str:
    """What the page says of the association portions without a partner ('' for none)."""
    from rstools.naming import agree, plural
    return "" if not alone else (
        f"{plural(len(alone), 'portion')} of trains that attach or divide {agree(len(alone), 'has', 'have')} an RSID "
        "that no other portion has on some of the days run. Give the two portions the same one. Details lists them.")


def none_words(none: Sequence[Train], earlier: str) -> str:
    """What the page says of the trains that could not be given an RSID ('' for none)."""
    from rstools.naming import agree, plural
    return "" if not none else (
        f"{plural(len(none), 'passenger train')} still {agree(len(none), 'has', 'have')} no RSID. The service groups "
        "between their ends have no number free on the days they run. Details lists them."
        + ("" if earlier else " Choose the earlier timetable's RSID list or VPT when filling in: trains found there "
           "keep their numbers, which leaves more free."))
