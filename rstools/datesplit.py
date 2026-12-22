"""Date splits: a timetable whose diagrams change part way through, so the same day (say Mondays) runs one way
until a date and another way after it. Attune gives each unit diagram the dates it runs between (startdate,
enddate); a split is wherever the diagrams that run change. The berthing chart, the next-day list and the CWN
split (cwn_compare.datesplit) use these to give each such part of the timetable tabs (or a file) of its own; a tool
that takes the timetable as one uses the main part (the timetable that runs on the most days, main). Unless the
planner shows every part (settle), staggered changes (a change that starts on different weekdays) are taken into
their period, short weeks (a week or less) left out, and small splits (a fortnight or less in which few diagrams
change) taken into the part beside them. Check the date splits (rstools.berthing.splitcheck) reports them, with
each part's likely cause (rstools.splitcause), and the Stats Pack's mileage over a period compares their miles
(rstools.statspack.period.by_date_split).

A part is a Span: the dates it runs between and, if the planner gave one, its name (e.g. 'Summer' or 'Engineering
works'). Without a name it is shown by its dates. A part that took in a small split keeps, as its `core`, the
dates whose diagrams it shows."""

from __future__ import annotations

import datetime as _dt
from collections import defaultdict
from dataclasses import dataclass, field, replace
from typing import Callable, Dict, FrozenSet, Hashable, Iterable, List, Optional, Sequence, Set, Tuple

DAY = _dt.timedelta(days=1)


def parse(text: str) -> Optional[_dt.date]:
    """'yyyy-mm-dd' (Attune's dates, a time after it ignored); None when blank or not a date."""
    try:
        return _dt.date.fromisoformat((text or "").strip()[:10])
    except ValueError:
        return None


@dataclass(frozen=True)
class Span:
    """A part of the timetable: the dates it runs between (both included) and its name ('' to show the dates)."""
    start: _dt.date
    end: _dt.date
    name: str = ""
    # a part that took in a small split: the dates whose diagrams it shows
    core: Optional["Span"] = field(default=None, compare=False)
    # the days its timetable runs, the parts nearly the same as it included (settle); 0: its own length
    days: int = field(default=0, compare=False)
    # a part a run leaves out (settle): 'crossover' or 'short' (a short week), 'stagger' or 'small' (taken in)
    kind: str = field(default="", compare=False)

    def dates(self) -> str:
        """'19/05/27 to 15/09/27' (one date when it is one day)."""
        if self.start == self.end:
            return f"{self.start:%d/%m/%y}"
        return f"{self.start:%d/%m/%y} to {self.end:%d/%m/%y}"

    def label(self) -> str:
        """Its name, else its dates: as a heading or a note."""
        return self.name or self.dates()

    def tab(self) -> str:
        """A short form for a tab's name (Excel allows no '/' in one): its name, else '19.05-15.09'."""
        if self.name:
            return self.name
        if self.start == self.end:
            return f"{self.start:%d.%m}"
        return f"{self.start:%d.%m}-{self.end:%d.%m}"

    def weekdays(self) -> Set[int]:
        """The weekdays (0 = Monday) it has: all seven once it is a week long."""
        days = (self.end - self.start).days + 1
        return set(range(7)) if days >= 7 else {(self.start + DAY * i).weekday() for i in range(max(days, 0))}

    def named(self, name: str) -> "Span":
        return replace(self, name=(name or "").strip())

    def shown(self) -> "Span":
        """The dates whose diagrams the part shows: its core when it took in a small split, else itself."""
        return self.core or self


@dataclass(frozen=True)
class Dated:
    """Something that runs only between two dates, on some weekdays: a diagram, say. `what` says what it is (two
    with the same `what` are the same thing, so a part where only the dates differ is no split)."""
    start: Optional[_dt.date]
    end: Optional[_dt.date]
    days: FrozenSet[int]
    what: Hashable


def overlaps(start: Optional[_dt.date], end: Optional[_dt.date], span: Span) -> bool:
    """Whether something running from `start` to `end` (None: open) runs at all in `span`."""
    return (start is None or start <= span.end) and (end is None or end >= span.start)


def runs_in(item: Dated, span: Span) -> bool:
    """Whether `item` runs on some day of `span` (of its core, Span.shown, when it took in a small split): a date
    inside both, on one of its weekdays."""
    span = span.shown()
    a = max(span.start, item.start) if item.start else span.start
    b = min(span.end, item.end) if item.end else span.end
    if b < a:
        return False
    if (b - a).days >= 6:
        return bool(item.days)
    return any((a + DAY * i).weekday() in item.days for i in range((b - a).days + 1))


def _occurrence(item: Dated, day: _dt.date, step: int) -> Optional[_dt.date]:
    """The nearest day before (`step` -1) or after (+1) `day` that is one of `item`'s weekdays."""
    for i in range(1, 8):
        d = day + DAY * (i * step)
        if d.weekday() in item.days:
            return d
    return None


def _windows(item: Dated, first: _dt.date, last: _dt.date) -> List[Tuple[_dt.date, _dt.date]]:
    """Where a cut for `item` may go: a diagram that runs from a Wednesday changes nothing on the days between the
    Wednesday before and it, so its start can be marked anywhere from the day after that Wednesday to its first
    day; its end likewise from the day after its last day to its next weekday. Windows reaching the timetable's
    own first or last day need no cut."""
    out = []
    if item.start and item.start > first:
        before = _occurrence(item, item.start, -1)
        lo = before + DAY if before else first
        if lo > first:
            out.append((lo, item.start))
    if item.end and item.end < last:
        after = _occurrence(item, item.end, 1)
        hi = after if after else last + DAY
        if hi <= last:
            out.append((item.end + DAY, hi))
    return out


def spans(items: Iterable[Dated], first: _dt.date, last: _dt.date) -> List[Span]:
    """The parts of the timetable from `first` to `last`: cut wherever the things that run change, each cut put
    at the first day it can go for every change it marks (so diagrams of different weekdays ending in the same
    week make one cut, not one a weekday), and parts that run the same things joined. One span (the whole
    timetable) when nothing changes."""
    items = [i for i in items if i.days and overlaps(i.start, i.end, Span(first, last))]
    windows = sorted(w for i in items for w in _windows(i, first, last))
    cuts: List[_dt.date] = []
    lo = hi = None
    for a, b in windows:                # the fewest cuts that fall inside every window, each as early as it can
        if lo is not None and hi is not None and a > hi:
            cuts.append(lo)
            lo = hi = None
        lo = a if lo is None else max(lo, a)
        hi = b if hi is None else min(hi, b)
    if lo is not None:
        cuts.append(lo)
    edges = [first] + sorted(set(cuts)) + [last + DAY]
    parts: List[Tuple[Span, FrozenSet[Hashable]]] = []
    for a, b in zip(edges, edges[1:]):
        if b <= a:
            continue
        part = Span(a, b - DAY)
        running = frozenset(i.what for i in items if runs_in(i, part))
        if parts and parts[-1][1] == running:
            parts[-1] = (Span(parts[-1][0].start, part.end), running)
        else:
            parts.append((part, running))
    return [p for p, _r in parts]


def _length(s: Span) -> int:
    return s.days or (s.end - s.start).days + 1


def main(found: Sequence[Span], days: Callable[[Span], int] = _length) -> Span:
    """The part most of the timetable runs in (the longest, counting the days of the parts nearly the same as it
    where settle has; of equals, the longer on its own, then the first): the chart or CWN as it is."""
    return max(found, key=lambda s: (days(s), (s.end - s.start).days, -s.start.toordinal()))


SHORT_DAYS = 7          # a part this long or shorter, beside a longer one, is a short week


def short_weeks(found: Sequence[Span]) -> List[Span]:
    """The short weeks among the parts, left out unless the planner shows them: a part of a week or less. At the
    start or end of the export it is a crossover week, where the export takes in the change from one timetable to
    the next; in the middle, a short week (a Christmas week, say, after which the diagrams go back). The part most
    of the diagrams run in (main) never is one; nor is the only part."""
    if len(found) < 2:
        return []
    keep = main(found)
    return [s for s in found if s != keep and (s.end - s.start).days + 1 <= SHORT_DAYS]


def short_kind(span: Span, found: Sequence[Span]) -> str:
    """'crossover' for a short week at the start or end of the parts `found`, else 'short'."""
    starts = [s.start for s in found]
    return "crossover" if starts and span.start in (min(starts), max(starts)) else "short"


def without_short_weeks(found: Sequence[Span], show: bool = False) -> Tuple[List[Span], List[Span]]:
    """The parts to show and the short weeks left out (none when `show`, the planner's choice)."""
    hidden = [] if show else short_weeks(found)
    return [s for s in found if s not in hidden], hidden


SMALL_DAYS = 14         # a part this long or shorter...
SMALL_SHARE = 0.05      # ...changing this share of the diagrams or less from the part beside it is a small split


def _compare(items: Iterable[Dated], a: Span, b: Span) -> Tuple[int, int]:
    """(how many things, by the first item of `what` (a diagram's key), run differently in parts `a` and `b`, how
    many run in either), on the weekdays both have (a part of six days has no diagrams of the seventh, which is no
    change)."""
    days = a.weekdays() & b.weekdays()
    sides = []
    for s in (a, b):
        got: Dict[Hashable, Set[Hashable]] = defaultdict(set)
        for i in items:
            if i.days & days and runs_in(i, s):
                got[_key(i.what)].add(i.what)
        sides.append(got)
    keys = set(sides[0]) | set(sides[1])
    return sum(1 for k in keys if sides[0].get(k) != sides[1].get(k)), len(keys)


def changed(items: Iterable[Dated], a: Span, b: Span) -> int:
    """How many things (diagrams) run differently in parts `a` and `b`, on the weekdays both have."""
    return _compare(items, a, b)[0]


def nearly_same(items: Iterable[Dated], a: Span, b: Span) -> bool:
    """Whether parts `a` and `b` differ in SMALL_SHARE of their diagrams or fewer."""
    n, of = _compare(items, a, b)
    return n <= SMALL_SHARE * of


def _key(what: Hashable) -> Hashable:
    return what[0] if isinstance(what, tuple) and what else what


def without_small(found: Sequence[Span], items: Iterable[Dated], show: bool = False) -> Tuple[List[Span], List[Span]]:
    """The parts with each small split (SMALL_DAYS or fewer, nearly_same as the part before it, or after it for
    the first) taken into that part, which keeps showing its own diagrams over those dates (its core); and the small
    splits so taken (none when `show`, every part as it is). The smallest goes first; the main part (counting the
    days of the parts nearly the same as it, _weighed) never is one."""
    parts = list(found)
    small: List[Span] = []
    if show:
        return parts, small
    items = list(items)
    parts = _weighed(parts, items)
    while len(parts) > 1:
        keep = main(parts)
        best = None
        for i, s in enumerate(parts):
            if s == keep or (s.end - s.start).days + 1 > SMALL_DAYS:
                continue
            j = i - 1 if i else 1
            n, of = _compare(items, parts[j], s)
            if n <= SMALL_SHARE * of and (best is None or n < best[0]):
                best = (n, i, j)
        if best is None:
            break
        _n, i, j = best
        taken = parts[i]
        small.append(Span(taken.start, taken.end, taken.name, kind="small"))
        if 0 < i < len(parts) - 1 and changed(items, parts[i - 1], parts[i + 1]) == 0:
            # a blip between two parts that run the same: one part again, shown as the longer of the two
            a, b = parts[i - 1], parts[i + 1]
            into = max((a, b), key=lambda s: (s.shown().end - s.shown().start).days)
            parts[i - 1:i + 2] = [Span(a.start, b.end, into.name, into.shown())]
        else:
            into = parts[j]
            parts[j] = Span(min(into.start, taken.start), max(into.end, taken.end), into.name, into.shown())
            del parts[i]
        parts = _weighed(parts, items)
    return parts, sorted(small, key=lambda s: s.start)


def with_main(found: Sequence[Span], items: Iterable[Dated]) -> List[Span]:
    """Every part as it is, weighted (Span.days) so that main() picks the part a run without Show short weeks
    and small splits takes as its main part (settle): the same main part whether or not the planner shows them."""
    found = list(found)
    if len(found) < 2:
        return found
    m = main(settle(found, items)[0]).shown()
    total = sum((s.end - s.start).days + 1 for s in found)
    return [replace(s, days=total if s.start <= m.start <= s.end else (s.end - s.start).days + 1) for s in found]


def _weighed(parts: List[Span], items: List[Dated]) -> List[Span]:
    """The parts, each with the days its timetable runs (Span.days): its own and those of every other part nearly
    the same as it (nearly_same), so a timetable broken by a summer is still the main one."""
    if len(parts) < 2:
        return parts
    own = [(s.end - s.start).days + 1 for s in parts]
    return [replace(s, days=sum(n for o, n in zip(parts, own) if o == s or nearly_same(items, s, o)))
            for s in parts]


def _slots(items: Sequence[Dated], span: Span) -> Dict[Tuple[Hashable, int], FrozenSet[Hashable]]:
    """(thing, weekday) -> what runs in `span` on that weekday, for each of its weekdays."""
    out: Dict[Tuple[Hashable, int], Set[Hashable]] = defaultdict(set)
    for wd in span.shown().weekdays():
        for i in items:
            if wd in i.days and runs_in(Dated(i.start, i.end, frozenset({wd}), i.what), span):
                out[(_key(i.what), wd)].add(i.what)
    return {k: frozenset(v) for k, v in out.items()}


def without_staggers(found: Sequence[Span], items: Iterable[Dated], show: bool = False
                     ) -> Tuple[List[Span], List[Span]]:
    """The parts with each staggered change taken into its period, and those staggers (none when `show`). A
    stagger is a part of SMALL_DAYS or fewer between two others where every diagram, on every weekday, runs as it
    does in the part before or in the part after: a change that starts (or ends) on different weekdays, such as a
    leaf-fall timetable from Monday 4 October for weekdays but Saturday 9 October for Saturdays. It is taken into
    the part it is most like, which shows its own diagrams over those dates."""
    parts = list(found)
    staggers: List[Span] = []
    if show or len(parts) < 3:
        return parts, staggers
    items = list(items)
    i = 1
    while i < len(parts) - 1:
        s, before, after = parts[i], parts[i - 1], parts[i + 1]
        if (s.end - s.start).days + 1 > SMALL_DAYS or s == main(parts):
            i += 1
            continue
        here, pb, pa = _slots(items, s), _slots(items, before), _slots(items, after)
        like_b = like_a = 0
        ok = True
        for k in set(here) | {k for k in set(pb) | set(pa) if k[1] in s.shown().weekdays()}:
            v = here.get(k, frozenset())
            b, a = pb.get(k, frozenset()), pa.get(k, frozenset())
            if v != b and v != a:
                ok = False
                break
            like_b += v == b and v != a
            like_a += v == a and v != b
        if not ok:
            i += 1
            continue
        j = i + 1 if like_a >= like_b else i - 1
        into = parts[j]
        staggers.append(Span(s.start, s.end, s.name, kind="stagger"))
        parts[j] = Span(min(into.start, s.start), max(into.end, s.end), into.name, into.shown())
        del parts[i]
    return parts, sorted(staggers, key=lambda s: s.start)


def settle(found: Sequence[Span], items: Iterable[Dated], show: bool = False
           ) -> Tuple[List[Span], List[Span], List[Span]]:
    """The parts a run shows: (shown, short weeks left out, staggers and small splits taken in), all left as
    they are when `show` (Show short weeks and small splits). Staggers first (a short week that only staggers a
    change is part of it, not left out), then short weeks, then small splits."""
    items = list(items)
    if show:
        return with_main(found, items), [], []      # (every part, the main one picked as without `show`)
    shown, staggers = without_staggers(found, items, show)
    shown, short = without_short_weeks(shown, show)
    short = [replace(s, kind=short_kind(s, found)) for s in short]
    shown, small = without_small(shown, items, show)
    return shown, short, sorted(staggers + small, key=lambda s: s.start)


def name_all(found: Sequence[Span], names: Dict[str, str]) -> List[Span]:
    """The spans with the planner's names (keyed by Span.dates(), carried to a part whose dates moved: carried);
    a blank name keeps the dates."""
    have = carried(found, names)
    return [s.named(have.get(s.dates(), "")) for s in found]


def span_of(dates: str) -> Optional[Span]:
    """The Span a key such as '16/09/27 to 06/10/27' (Span.dates()) names; None when it is not one."""
    try:
        bits = [_dt.datetime.strptime(b.strip(), "%d/%m/%y").date() for b in dates.split(" to ")]
    except ValueError:
        return None
    if len(bits) == 1:
        return Span(bits[0], bits[0])
    return Span(bits[0], bits[1]) if len(bits) == 2 and bits[0] <= bits[1] else None


def carry(found: Sequence[Span], kept: Dict[str, str]) -> Dict[str, Tuple[str, str]]:
    """Each part's kept value (a name or a colour) and the key it was kept under: its own dates', else that of
    a kept part whose dates have since moved (a stagger taken in, a small split folded, a new export): the kept key
    that shares the most days with it, when they share at least half the days of one of the two. A key goes to one
    part only, and never away from a part that has its own."""
    out = {s.dates(): (s.dates(), kept[s.dates()]) for s in found if kept.get(s.dates())}
    own = {s.dates() for s in found}
    spare = [(k, sp) for k, v in kept.items() if v and k not in own for sp in [span_of(k)] if sp is not None]
    pairs = []
    for s in found:
        if s.dates() in out:
            continue
        for k, sp in spare:
            shared = (min(s.end, sp.end) - max(s.start, sp.start)).days + 1
            if shared > 0 and shared * 2 >= min((s.end - s.start).days + 1, (sp.end - sp.start).days + 1):
                pairs.append((shared, s.dates(), k))
    used = set()
    for _shared, dates, k in sorted(pairs, key=lambda p: (-p[0], p[1], p[2])):
        if dates not in out and k not in used:
            out[dates] = (k, kept[k])
            used.add(k)
    return out


def carried(found: Sequence[Span], kept: Dict[str, str]) -> Dict[str, str]:
    """Each part's kept value by its dates (carry)."""
    return {d: v for d, (_k, v) in carry(found, kept).items()}


def grouped(main_part: Span, others: Iterable[Span], key: Callable[[Span], Optional[Hashable]]) -> List[List[Span]]:
    """The parts as an output shows them (4.37.25, the owner's choice): first the main part with every part that
    shows the same (`key` gives None: a return to the base timetable after the summer, say, or a part whose
    diagrams differ only in their dates), then each other way of showing it (by `key`), its parts in date order,
    the groups in the order of their first part. The base group is always first, even alone."""
    base: List[Span] = [main_part]
    groups: Dict[Hashable, List[Span]] = {}
    for s in sorted(others, key=lambda o: o.start):
        if s == main_part:
            continue
        k = key(s)
        if k is None:
            base.append(s)
        else:
            groups.setdefault(k, []).append(s)
    return [base] + list(groups.values())


def parts_words(found: Sequence[Span]) -> str:
    """Parts in date order, each by its name or dates (a named part's dates after it), as words: 'Summer
    (16/05/27 to 15/09/27) and 07/10/27 to 11/12/27'."""
    said = [s.label() + (f" ({s.dates()})" if s.name else "") for s in sorted(found, key=lambda s: s.start)]
    return said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and " + said[-1]


def tab_name(base: str, span: Span, taken: Iterable[str] = ()) -> str:
    """A tab name for `base`'s copy for `span`: 'BTN 19.05-15.09', cut to Excel's 31 characters and made unique
    among `taken` (case ignored, as Excel does). A long name is cut, never the part's dates or name."""
    bad = set('[]:*?/\\')
    tag = "".join(ch for ch in span.tab() if ch not in bad).strip()[:20]
    head = "".join(ch for ch in base.strip() if ch not in bad).strip("' ")
    used = {t.lower() for t in taken}
    name, n, tail = "", 2, ""
    while not name or name.lower() in used:
        if name:
            tail, n = f" ({n})", n + 1
        name = f"{head[:31 - len(tag) - 1 - len(tail)].rstrip()} {tag}{tail}".strip()
    return name


# ------------------------------------------------------------------------------------------- names kept
def names_path() -> str:
    import os

    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "date_splits.json")


def load_names(path: str = "") -> Dict[str, str]:
    """The planner's names for date splits: a part's dates ('16/09/27 to 06/10/27') -> its name. {} when none."""
    import os

    from rstools.fsutil import read_json
    path = path or names_path()
    if not os.path.isfile(path):
        return {}
    try:
        data = read_json(path, "SETTINGS_MAX_BYTES", "Date split names file")
    except (OSError, ValueError):
        return {}
    return {str(k): str(v).strip()[:40] for k, v in (data.items() if isinstance(data, dict) else ())
            if isinstance(v, str) and v.strip()}


def save_names(names: Dict[str, str], path: str = "") -> bool:
    from rstools.fsutil import write_json
    return write_json(path or names_path(), {k: v.strip()[:40] for k, v in sorted(names.items()) if v.strip()})


def merge_names(kept: Dict[str, str], typed: Dict[str, str], found: Sequence[Span] = ()) -> Dict[str, str]:
    """The names (or colours) kept with those typed put in (a name cleared is taken out). `found`: the parts
    they were typed for, so a name carried from a part whose dates moved (carry) is kept under the new dates only,
    and clearing it clears the old one too."""
    out = dict(kept)
    sources = {d: k for d, (k, _v) in carry(found, kept).items()}
    for dates, name in typed.items():
        old = sources.get(dates)
        if old and old != dates:
            out.pop(old, None)
        if name:
            out[dates] = name
        else:
            out.pop(dates, None)
    return out


# ------------------------------------------------------------------------------------------- colours kept
# each part's colour for its changes on a berthing chart, unless the planner chose one, in turn (part 2 the first).
# 4.46.1: none of them is a berthing rule's, a missing activity's or one of the chart's own fills (the first ones
# were turquoise, lavender and pink, as Blocked, Over capacity and Stabled are, so the key could not tell them apart)
COLOURS = ("00B0F0", "00CC99", "CC99FF", "FF6600", "FF3399", "7F7FFF", "C9A100", "D99594")
# the colours handed out before 4.46.1: the Name the date splits... window saved them as if chosen, so one a mark
# uses is taken for an old default and changed, not kept
OLD_COLOURS = ("66FFFF", "FF7C80", "CCC0DA", "92D050", "FFC000", "FF99CC", "9BC2E6", "FFFF00")


def colours_path() -> str:
    import os

    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "date_split_colours.json")


def load_colours(path: str = "") -> Dict[str, str]:
    """The planner's colours for date splits: a part's dates -> 'RRGGBB'. {} when none."""
    import os
    import re

    from rstools.fsutil import read_json
    path = path or colours_path()
    if not os.path.isfile(path):
        return {}
    try:
        data = read_json(path, "SETTINGS_MAX_BYTES", "Date split colours file")
    except (OSError, ValueError):
        return {}
    return {str(k): v.upper() for k, v in (data.items() if isinstance(data, dict) else ())
            if isinstance(v, str) and re.fullmatch(r"[0-9A-Fa-f]{6}", v)}


def save_colours(colours: Dict[str, str], path: str = "") -> bool:
    from rstools.fsutil import write_json
    return write_json(path or colours_path(), {k: v.upper() for k, v in sorted(colours.items()) if v})


def colours_for(found: Sequence[Span], kept: Dict[str, str], avoid: Sequence[str] = (),
                near: Sequence[str] = ()) -> Dict[str, str]:
    """Each part's colour (by its dates) but the main part's: the planner's, else the next of COLOURS that `avoid`
    (the colours the chart's rules and activities use) and the planner's own do not have, nor one that looks like
    a colour in `near` (a berthing chart's own tab colours and its red: 22 Dec 2026, a part's tabs take its
    colour, and Summer's 00CC99 was hard to tell from the layout's green 00B050)."""
    main_span = main(found) if found else None
    have = carried(found, kept)             # (a colour kept for a part whose dates have moved goes with it)
    marked = {c.upper()[-6:] for c in avoid if c}
    have = {d: c for d, c in have.items() if not (c.upper() in OLD_COLOURS and c.upper() in marked)}
    taken = marked | {c.upper() for c in have.values()}
    free = [c for c in COLOURS if c not in taken and not any(_alike(c, n) for n in near)] or \
        [c for c in COLOURS if c not in taken] or list(COLOURS)
    out: Dict[str, str] = {}
    n = 0
    for s in found:
        if s == main_span:
            continue
        out[s.dates()] = have.get(s.dates()) or free[n % len(free)]
        if not have.get(s.dates()):
            n += 1
    return out


def _alike(a: str, b: str) -> bool:
    """Whether two colours ('RRGGBB') look alike on a tab: less than 112 apart in RGB (00CC99 and 00B050 are 78
    apart, FF6600 and FF0000 102, CC99FF and 00B0F0 205)."""
    try:
        x, y = [tuple(int(c.upper()[-6:][i:i + 2], 16) for i in (0, 2, 4)) for c in (a, b)]
    except ValueError:
        return False
    return sum((p - q) ** 2 for p, q in zip(x, y)) < 112 ** 2


def colour_clashes(parts: Dict[str, str], labels: Dict[str, str], marks: Dict[str, str]) -> List[str]:
    """Each date split whose colour is also a mark's: '<part label> and <mark>' (parts: dates -> colour; labels:
    dates -> the part's label; marks: what a mark is -> its colour)."""
    out = []
    for dates, colour in sorted(parts.items()):
        same = [what for what, c in marks.items() if c and c.upper()[-6:] == colour.upper()[-6:]]
        if same:
            out.append(f"{labels.get(dates, dates)} and {' and '.join(same)}")
    return out
