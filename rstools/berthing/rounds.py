"""A round of changes on a chart whose tabs show dates of their own (5.0.33): one split by date, each tab filled
again from the diagrams of its own part, and a dated chart, each night from the diagrams valid on it.

What a tab shows is read from the chart itself: a split tab's 'Runs ...' line (its parts, and the week it shows
them for; layout.Runs), and a dated chart's column headings with the period on its cover (Layout.dates). A split chart
that no longer says it is refused: its tabs would be filled with the wrong dates."""
from __future__ import annotations

import copy
import dataclasses
import datetime
import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

from rstools.naming import agree, plural

from .layout import (ORDER_ONLY_LINE, DepotSheet, GridSheet, Layout, Runs, Sheet, day_heads, drop_other, other_boxes,
                     other_label, parse_runs, place_name)
from .mapping import load as load_locations, norm
from .xmlread import BerthingError

PLAIN, SPLIT, DATED = "plain", "split", "dated"
_PART_NAME = re.compile(r" \d\d\.\d\d-\d\d\.\d\d( \(\d+\))?$")          # 'Hove Yard 16.09-11.12' (datesplit.tab_name)


@dataclass
class Fill:
    """What both sides of a round are filled with (engine.round_layouts)."""
    chart: Layout
    operator: str
    fleets: Optional[Set[str]]
    others: Sequence[str]
    log: Callable[[str], None]
    progress: Callable[[float, str], None]
    next_day: str
    maint: bool


def kind_of(chart: Layout, name: str) -> str:
    """Whether a chart is dated, split by date or neither. BerthingError when it is split but a tab does not say which
    dates it shows."""
    if chart.dates:
        return DATED
    grids = [sh for sh in chart.sheets if isinstance(sh, GridSheet)]
    split = any(sh.runs for sh in grids)
    lost = [sh.name for sh in grids if not sh.runs and _looks_split(sh, grids)]
    if lost or (chart.split_noted and not split):
        which = f"the tab{'' if len(lost) == 1 else 's'} {', '.join(lost)}" if lost else "its tabs"
        raise BerthingError(
            f"'{name}' has tabs split by date, but {which} {agree(len(lost), 'does', 'do')} not say which dates "
            f"{agree(len(lost), 'it shows', 'they show')} (the line starting Runs above the headings), so a round "
            "cannot be added to it. Versions before 5.0.33 left that line off a chart made without location notes. "
            "Make the chart again from its XML with Split tabs by date, then add the round.")
    return SPLIT if split else PLAIN


def _looks_split(sheet: GridSheet, grids: Sequence[GridSheet]) -> bool:
    """Whether a sheet with no 'Runs ...' line is a date split's own tab all the same: its name ends in a part's dates,
    or is another sheet's name with a part's after it, with the same berths, and the berth list does not have it."""
    if _PART_NAME.search(sheet.name):
        return True
    labels = [norm(b.label) for b in sheet.blocks]
    return (norm(sheet.name) not in load_locations().sheets and not re.search(r"\(\d+\)$", sheet.name)
            and not any(a.upper().startswith("TIPLOC") for a, _b in sheet.preface)
            and any(sheet.name.startswith(g.name + " ") and [norm(b.label) for b in g.blocks] == labels
                    for g in grids if g is not sheet and g.blocks))


# --------------------------------------------------------------------------- one filling for every tab of a location
def _by_place(chart: Layout) -> Tuple[Layout, List[int]]:
    """The chart with one empty sheet for each location, named as the location, and for each sheet of the chart, which
    of them is its. (Tabs of one location whose berths differ, changed by hand, each have their own.)"""
    places: List[Sheet] = []
    where: List[int] = []
    known: Dict[tuple, int] = {}
    for sh in chart.sheets:
        key: tuple = (sh.kind, norm(place_name(sh)))
        if isinstance(sh, GridSheet):
            key += tuple((norm(b.label), b.section) for b in sh.blocks if not other_label(b.label))
        else:
            key += tuple(b.title for b in sh.blocks)
        if key not in known:
            known[key] = len(places)
            one = copy.deepcopy(sh)
            one.name = place_name(sh)
            if isinstance(one, GridSheet):
                one.base = ""
                drop_other(one)
            places.append(one)
        where.append(known[key])
    return dataclasses.replace(chart, sheets=places), where


def _filled(sheet: Sheet, source: Sheet) -> Sheet:
    """A sheet of the chart (its own notes, capacities and boxes) with the units of its location's filled one: a week of
    a dated chart, with that week's columns."""
    out = copy.deepcopy(sheet)
    first, last = out.first_col, out.first_col + len(day_heads(out))

    def cut(row):
        return [copy.copy(c) for c in row[first:last]]
    if isinstance(out, DepotSheet) and isinstance(source, DepotSheet):
        for i, src in enumerate(source.blocks):
            if i == len(out.blocks):
                out.blocks.append(dataclasses.replace(src, cells=[]))
            out.blocks[i].cells = [cut(row) for row in src.cells]
            out.blocks[i].rows = max(out.blocks[i].rows, len(src.cells))
    elif isinstance(out, GridSheet) and isinstance(source, GridSheet):
        had, small = other_boxes(out), any(b.box for b in out.blocks)
        drop_other(out)
        for blk in source.blocks[len(out.blocks):]:         # (the 'Other – ...' berths its units need)
            out.blocks.append(dataclasses.replace(blk, units={}, box=had.get(blk.label, 1 if small else 0)))
            out.sections = list(out.sections) + [blk.label]
        for mine, theirs in zip(out.blocks, source.blocks):
            mine.units = {o: cut(row) for o, row in theirs.units.items()}
            mine.height = max([mine.height] + [o + 1 for o in mine.units])
    return out


# --------------------------------------------------------------------------- a dated chart
def dated(f: Fill, original: Sequence[str], updated: Sequence[str]):
    """Both sides of a round on a dated chart, over the chart's own nights: (updated xmls, before, after,
    warnings)."""
    from . import dated as D, engine as E
    empty, where = _by_place(f.chart)
    extra = E._others(f.others, f.log)

    def side(paths: Sequence[str], what: str):
        try:
            xmls, cal, berthing = D.read_period(paths, f.chart.dates, f.log)
        except D.NeedsFiles as exc:
            raise BerthingError(f"The chart shows nights the {what} XML does not cover. {exc}")
        more = (D.on_dates(extra[0], cal), *extra[1:]) if extra is not None else None
        _x, lay, warnings = E._fill(empty, paths, f.log, f.fleets, (xmls, berthing), more, f.maint)
        return xmls, berthing, warnings, dataclasses.replace(
            f.chart, sheets=[_filled(sh, lay.sheets[i]) for sh, i in zip(f.chart.sheets, where)])
    f.log("Original timetable:")
    f.progress(0.15, "Reading the original timetable...")
    *_rest, before = side(original, "original")
    f.log("Updated timetable:")
    f.progress(0.4, "Reading the updated timetable...")
    xmls, berthing, warnings, after = side(updated, "updated")
    warnings = warnings + [D.about_words(f.chart.dates, xmls)] + list(berthing.notes)
    if f.next_day == "berths":
        warnings.append("A dated chart shows the next-day workings of Attune's notes: they were not worked out from "
                        "the berths.")
    return xmls, before, after, warnings


# --------------------------------------------------------------------------- a chart split by date
@dataclass
class _Parts:
    """The parts of a split chart: every part its tabs name, in date order, the main one, the parts each sheet of the
    chart shows (its own first), whether the original XML's splits fit them (every one of its parts' dates is the
    chart's, or cut further by one of the two), whether they are its parts with the short weeks shown, and the first
    days of the original XML's own parts."""
    spans: List[Any]
    main: Any
    shown: List[List[Any]]
    same: bool
    short_weeks: bool = False
    original: Set[datetime.date] = dataclasses.field(default_factory=set)


def _parts(chart: Layout, seen) -> _Parts:
    """A split chart's parts, from its tabs' 'Runs ...' lines, each with the dates the original XML's (`seen`: only the
    chart's diagrams) show it by where that has the same parts."""
    from rstools import datesplit as DS

    from . import engine as E
    tabs = [sh.runs for sh in chart.sheets if isinstance(sh, GridSheet) and sh.runs]
    named = {s.dates(): s for runs in tabs for s in runs.spans}
    weeks = {runs.own.dates(): runs.week for runs in tabs if runs.week is not None}
    spans = sorted(named.values(), key=lambda s: s.start)
    found = _same_parts(spans, weeks, seen)
    theirs = E.shown_parts(seen)[0]
    cuts: Dict[str, List[Any]] = {}
    if found is not None:
        spans = [s.named(named[s.dates()].name) if s.dates() in named else s for s in found]
    else:                                       # (the week the tab says it shows, whatever the XML's parts are)
        cuts = _cuts(spans, theirs)
        # (none of the chart's splits in it: most likely the XML of another timetable)
        if not _fits(spans, theirs) or not _firsts(spans) & _firsts(theirs) or any(
                len(c) == 1 and d in weeks and E.week_of(c[0]) != weeks[d] for d, c in cuts.items()):
            cuts = {}
        spans = [cuts[s.dates()][0].named(s.name) if len(cuts.get(s.dates(), ())) == 1 else s for s in spans]
        spans = [dataclasses.replace(s, core=weeks[s.dates()]) if s.dates() in weeks and E.week_of(s) !=
                 weeks[s.dates()] else s for s in spans]
    by = {s.dates(): s for s in spans}
    base = next((sh.runs for sh in chart.sheets if isinstance(sh, GridSheet) and sh.runs and not sh.base), None)
    main = by[base.own.dates()] if base is not None else DS.main(spans)
    said: Dict[str, Set[str]] = {}              # location -> the parts its tabs name
    for sh in chart.sheets:
        if isinstance(sh, GridSheet) and sh.runs:
            said.setdefault(norm(place_name(sh)), set()).update(s.dates() for s in sh.runs.spans)
    shown = []
    for sh in chart.sheets:
        runs = sh.runs if isinstance(sh, GridSheet) else None
        own = by[runs.own.dates()] if runs else main
        parts = [by[x.dates()] for x in runs.spans] if runs else list(spans)
        if runs and own == main:                # (before 4.37.25 a part that is as the main one is was not named)
            parts += [s for s in spans if s.dates() not in said[norm(place_name(sh))]]
        shown.append([own] + [s for s in parts if s != own])
    short = found is not None and {s.dates() for s in found} != {s.dates() for s in theirs}
    return _Parts(spans, main, shown, found is not None or bool(cuts), short, _firsts(found or theirs))


def _same_parts(spans, weeks: Dict[str, Any], seen) -> Optional[list]:
    """An XML's own parts (short weeks shown or not) when they are the chart's, or have them all (before 4.37.25 a chart
    did not name a part that looks as the main one does); None when they are not."""
    from . import engine as E
    ours = {s.dates() for s in spans}
    ways = [sorted(E.shown_parts(seen, show)[0], key=lambda s: s.start) for show in (False, True)]
    for exact in (True, False):
        for found in ways:
            theirs = {s.dates() for s in found}
            if (ours == theirs if exact else ours < theirs) and all(
                    E.week_of(s) == weeks[s.dates()] for s in found if s.dates() in weeks):
                return found
    return None


# ---------------------------------------------------- a split the chart does not have, or whose date moved (5.0.36)
def _firsts(spans) -> Set[datetime.date]:
    """The first day of every part but the first: the dates the timetable splits on."""
    return {s.start for s in sorted(spans, key=lambda s: s.start)[1:]}


def _clip(span, part):
    """An XML's part within one of the chart's: itself when it is all inside, else the dates of it that are (with the
    dates whose diagrams it shows, Span.core, where those are there too)."""
    start, end = max(span.start, part.start), min(span.end, part.end)
    if (start, end) == (span.start, span.end):
        return span
    core = span.core
    if core is not None:
        a, b = max(core.start, start), min(core.end, end)
        core = dataclasses.replace(core, start=a, end=b) if a <= b else None
    return dataclasses.replace(span, start=start, end=end, core=core, name="", days=0, kind="")


def _cuts(spans, found) -> Dict[str, List[Any]]:
    """The parts of an XML (`found`) each of the chart's parts is made of, by the chart's part's dates, each with only
    the dates inside it: a split the XML moves later cuts the part it was the start of, one it moves earlier the part
    before. A part with dates in none of them (a short week left out, say) is not there."""
    out: Dict[str, List[Any]] = {}
    for part in spans:
        inside = [_clip(s, part) for s in sorted(found, key=lambda s: s.start)
                  if s.start <= part.end and part.start <= s.end]
        if inside and inside[0].start == part.start and inside[-1].end == part.end and all(
                (b.start - a.end).days == 1 for a, b in zip(inside, inside[1:])):
            out[part.dates()] = inside
    return out


def _fits(spans, found) -> bool:
    """Whether an XML's parts have every date of the chart's parts, and no other."""
    return len(_cuts(spans, found)) == len(spans) and found[0].start >= spans[0].start and \
        found[-1].end <= spans[-1].end


def _gone(chart: Set[datetime.date], original: Set[datetime.date], updated: Set[datetime.date]) -> List[datetime.date]:
    """The chart's splits that the original XML has and the updated one no longer does, but for one that moved: whose
    place a split new to the updated XML takes, with no other between the two."""
    every, new = sorted(chart | updated), updated - chart
    out = []
    for day in sorted(chart & original - updated):
        i = every.index(day)
        beside = {*every[max(i - 1, 0):i], *every[i + 1:i + 2]} & new
        if beside:
            new = new - {min(beside, key=lambda d: abs(d - day))}       # (each stands for one split only)
        else:
            out.append(day)
    return out


def _cut(p: _Parts, cuts: Dict[str, List[Any]]) -> _Parts:
    """The chart's parts with those in `cuts` (_cuts) cut as it says. A tab that showed a part shows its first piece,
    and is still the one that shows the rest as well until _new_tabs finds they differ."""
    def put(parts) -> List[Any]:
        return [x for s in parts for x in cuts.get(s.dates(), [s])]
    return dataclasses.replace(p, spans=put(p.spans), main=put([p.main])[0], shown=[put(s) for s in p.shown])


def _matter(cuts: Dict[str, List[Any]], filled: Dict[Any, Layout]) -> Dict[str, List[Any]]:
    """The `cuts` that change the berthing: some location shows two pieces of the part differently."""
    from . import engine as E

    def looks(part) -> list:
        return [E._sheet_sig(sh) for sh in filled[part].sheets]
    return {d: c for d, c in cuts.items() if any(looks(s) != looks(c[0]) for s in c[1:])}


def _put_cuts(chart: Layout, was: _Parts, p: _Parts, cuts: Dict[str, List[Any]]) -> Dict[str, str]:
    """The chart's own tabs put right for the parts cut in two or more (`was`: its parts before): the Runs line of
    every tab that names one, the name of a tab made from its dates, and the Calendar's colours. Returns the colour of
    each part's tabs, by the part's label."""
    from rstools import datesplit as DS

    from .layout import RED_TAB
    tabs = [(n, sh) for n, sh in enumerate(chart.sheets) if isinstance(sh, GridSheet)]
    colours = dict(chart.calendar)
    if not colours:                                     # (no Calendar tab: a part's own tabs say its colour)
        base_tab = {sh.name: sh.tab for _n, sh in tabs}
        colours = {was.shown[n][0].label(): sh.tab for n, sh in tabs
                   if sh.base and sh.tab and sh.tab != base_tab.get(sh.base)}
    if not cuts:
        return colours
    for n, sh in tabs:
        if sh.runs and any(s.dates() in cuts for s in was.shown[n]):
            own, now = was.shown[n][0], p.shown[n][0]
            _runs_line(sh, p.shown[n])
            tail = re.search(r" \(\d+\)$", sh.name)
            stem = sh.name[:tail.start()] if tail else sh.name
            if sh.base and own != now and stem.endswith(" " + own.tab()):       # (a name the planner gave stays)
                sh.name = DS.tab_name(sh.base, now, [x.name for x in chart.sheets if x is not sh])
    for d, pieces in cuts.items():
        part = next(s for s in was.spans if s.dates() == d)
        if part.label() in colours:
            colours[pieces[0].label()] = colours.pop(part.label())
    if colours:
        kept = {s.dates(): colours[s.label()] for s in p.spans if s.label() in colours}
        near = sorted({sh.tab.upper()[-6:] for _n, sh in tabs if sh.tab and not sh.base}) + [RED_TAB]
        used = {c.fill.upper()[-6:] for _n, sh in tabs for b in sh.blocks for row in b.units.values() for c in row
                if c is not None and c.fill} - {c.upper() for c in kept.values()}
        weighed = [dataclasses.replace(s, days=10 ** 6) if s == p.main else s for s in p.spans]
        given = DS.colours_for(weighed, kept, sorted(used | set(near)), near)
        for d in cuts:
            for s in cuts[d][1:]:
                colours[s.label()] = given[s.dates()]
    if chart.calendar:
        chart.calendar = colours
    return colours


def split(f: Fill, original: Sequence[str], updated: Sequence[str]):
    """Both sides of a round on a chart split by date, each tab filled from its own part's diagrams: (updated xmls,
    before, after, warnings). A part the changes make differ at a location where it had no tab of its own is given
    one, on both sides, so its changes are the only ones marked there; so are the dates of a split that is new or has
    moved, and the tab that showed them keeps only the others (5.0.36, the owner)."""
    from . import engine as E
    chart = f.chart
    empty, where = _by_place(chart)
    table = E._table()
    extra = E._others(f.others, f.log)
    f.log("Original timetable:")
    f.progress(0.1, "Reading the original timetable...")
    old = E._read_all(original, f.log)
    was = E.on_chart(old, f.operator, empty, table)
    asked = _parts(chart, was)
    _covers(asked, chart, was, "original")
    f.log("Updated timetable:")
    f.progress(0.15, "Reading the updated timetable...")
    new = E._read_all(updated, f.log)
    seen = E.on_chart(new, f.operator, empty, table)
    _covers(asked, chart, seen, "updated")

    p = asked
    found = E.shown_parts(seen, p.short_weeks)[0]
    names = {s.dates(): s.name for s in p.spans}            # (a part's name stays with its first piece)
    cuts = {d: [c[0].named(names[d]), *c[1:]] for d, c in _cuts(p.spans, found).items()
            if len(c) > 1 and all(_has(x, s) for x in (was, seen) for s in c)}
    after: Optional[Dict[Any, Layout]] = None
    warnings: List[str] = []
    if cuts:                                    # (a new or moved split: kept only where it changes the berthing)
        after, warnings = _fill_parts(f, _cut(asked, cuts), empty, updated, new, f.next_day, extra, 0.2)
        matter = _matter(cuts, after)
        p = _cut(asked, matter)
        if len(matter) < len(cuts):
            after, cuts = None, matter
    if after is None:
        after, warnings = _fill_parts(f, p, empty, updated, new, f.next_day, extra, 0.35)
    before = _fill_parts(f, p, empty, original, old, "berths" if f.next_day == "berths" else "", extra, 0.5)[0]
    colours = _put_cuts(chart, asked, p, cuts)
    pieces = {s.dates(): c[0] for c in cuts.values() for s in c[1:]}
    warnings += _new_tabs(chart, p, where, before, after, pieces, colours)
    now, _hidden = E.shown_parts(seen)
    has = _firsts(asked.spans)
    if _same_parts(p.spans, {}, seen) is None and (not _fits(asked.spans, found)
                                                   or _gone(has, asked.original if p.same else has, _firsts(found))):
        warnings.append(f"The updated timetable's date splits are not the chart's: it has {plural(len(now), 'part')} ("
                        + ", ".join(s.dates() for s in now) + f") and the chart's tabs {len(p.spans)} ("
                        + ", ".join(s.dates() for s in p.spans) + "). Each tab still shows the dates on it, so a "
                        "change in other weeks may not be on the chart. Make a new chart to split it by the new dates.")
    elif not p.same or asked.original - has - _firsts(found) and has - asked.original:
        warnings.append("The original timetable's date splits are not the chart's, so each tab was filled for the week "
                        "on its Runs line. Check the original XML is the one the chart was made from.")
    warnings += E.split_flags(new, now)

    def side(filled) -> Layout:
        return dataclasses.replace(chart, sheets=[
            _filled(sh, filled[parts[0]].sheets[i]) for sh, i, parts in zip(chart.sheets, where, p.shown)])
    first, last = side(before), side(after)
    _order_lines(last)
    return new, first, last, warnings


def _fill_parts(f: Fill, p: _Parts, empty: Layout, paths: Sequence[str], xmls, next_day: str, extra, at: float):
    """One side's sheets filled for each part of the split, as engine.generate fills them: ({part: layout},
    warnings)."""
    from . import engine as E
    out: Dict[Any, Layout] = {}
    warnings: List[str] = []
    notes: List[str] = []
    for part in [p.main] + [s for s in p.spans if s != p.main]:
        f.progress(at, f"Filling the {part.label()} part...")
        keep = E._keep_for(part, p.spans)
        if not p.same:                          # (the rest of its dates after its week's)
            keep = keep + [E._runs_in(dataclasses.replace(part, core=None))]
        read = E._stays(paths, f.log if part == p.main else lambda m: None, next_day, keep, xmls)
        _x, out[part], more = E._fill(empty, paths, lambda m: None, f.fleets, read, extra, f.maint)
        said = f"{part.label()}: " if part != p.main else ""
        warnings += [said + w for w in more if w not in warnings]
        notes += [said + n for n in read[1].notes if not said or not n.endswith(":") and n not in notes]
    return out, warnings + notes


def _has(seen, part) -> bool:
    """Whether an XML has any diagram in the week a part is shown for."""
    from . import engine as E
    runs = E._runs_in(E.week_of(part) or part)
    return any(runs(d) for x in seen for d in x.diagrams)


def _covers(p: _Parts, chart: Layout, seen, what: str) -> None:
    """BerthingError when an XML has no diagrams on the dates of a part the chart shows: its tabs would be filled
    with another part's."""
    for part in p.spans:
        if not _has(seen, part):
            tabs = [sh.name for sh, shown in zip(chart.sheets, p.shown) if shown[0] == part]
            raise BerthingError(f"The {what} XML has no diagrams for {part.dates()}"
                                + (f", which the chart shows on {', '.join(tabs[:3])}" if tabs else "")
                                + (f" and {plural(len(tabs) - 3, 'more tab')}" if len(tabs) > 3 else "")
                                + ". Choose the XML of the timetable the chart is for.")


def _new_tabs(chart: Layout, p: _Parts, where: List[int], before: Dict[Any, Layout],
              after: Dict[Any, Layout], pieces: Dict[str, Any], colours: Dict[str, str]) -> List[str]:
    """A tab of its own for each part that the changes make differ from the tab that showed it so far (the 'Runs ...'
    lines put right), added to the chart, `p` and `where` after its location's tabs. `pieces`: the first piece of
    the part each new split's later piece was cut from, by the piece's dates: one that differs from it now is given a
    tab though its own berthing is as it was. `colours`: each part's tab colour, by its label. Returns the Notes
    lines."""
    from rstools import datesplit as DS

    from . import engine as E
    lines = []
    names = [sh.name for sh in chart.sheets]
    for tab in list(chart.sheets):
        n = next(k for k, sh in enumerate(chart.sheets) if sh is tab)
        shown, i = p.shown[n], where[n]
        if not isinstance(tab, GridSheet):
            continue
        own = shown[0]
        now = E._sheet_sig(after[own].sheets[i])

        def moved(s, sig, i=i) -> bool:
            first = pieces.get(s.dates())
            return sig != E._sheet_sig(before[s].sheets[i]) or (
                first is not None and sig != E._sheet_sig(after[first].sheets[i]))
        apart = {s: sig for s in shown[1:] if (sig := E._sheet_sig(after[s].sheets[i])) != now and moved(s, sig)}
        if not apart:
            continue
        p.shown[n] = [s for s in shown if s not in apart]
        fresh = [copy.deepcopy(tab) for _g in range(len(set(apart.values())))]
        _runs_line(tab, p.shown[n])
        at = n + 1
        while at < len(chart.sheets) and where[at] == i:
            at += 1
        for new, parts in zip(fresh, DS.grouped(own, apart, apart.get)[1:]):
            new.base = tab.base or tab.name
            new.name = DS.tab_name(new.base, parts[0], names)
            new.tab = colours.get(parts[0].label(), "")
            names.append(new.name)
            _runs_line(new, parts)
            chart.sheets.insert(at, new)
            p.shown.insert(at, list(parts))
            where.insert(at, i)
            at += 1
            lines.append(f"{new.name} is a new tab: with these changes {DS.parts_words(parts)} "
                         f"{agree(len(parts), 'is', 'are')} no longer the same as on the {tab.name} tab.")
    return lines


def _runs_line(tab: GridSheet, parts: Sequence[Any]) -> None:
    """A tab's 'Runs ...' line for the parts it shows (its own first), in place of the one it had."""
    from .engine import runs_words
    line = runs_words(parts)
    tab.preface = [(line, "")] + [(a, b) for a, b in tab.preface if parse_runs(a) is None]
    tab.runs = parse_runs(line) or Runs(list(parts))


def _order_lines(filled: Layout) -> None:
    """The line on each split tab that differs from its base tab only in the order of its units (left out as a chart is
    read), put back under its 'Runs ...' line where that is so."""
    from .engine import _order_only
    tabs = {sh.name: sh for sh in filled.sheets}
    for sh in filled.sheets:
        base = tabs.get(sh.base) if isinstance(sh, GridSheet) and sh.runs else None
        if isinstance(sh, GridSheet) and base is not None and _order_only(base, sh):
            sh.preface.insert(1, (ORDER_ONLY_LINE.format(base=base.name), ""))


def calendar(chart: Layout) -> Optional[Callable[[Any, int], Any]]:
    """The writer's Calendar tab for a round on a chart that had one, in its colours; None for any other."""
    from rstools import datesplit as DS

    from . import splitother
    tabs = [sh.runs for sh in chart.sheets if isinstance(sh, GridSheet) and sh.runs]
    if not chart.calendar or not tabs:
        return None
    spans = sorted({s.dates(): s for runs in tabs for s in runs.spans}.values(), key=lambda s: s.start)
    main = next((sh.runs.own for sh in chart.sheets if isinstance(sh, GridSheet) and sh.runs and not sh.base),
                DS.main(spans))
    colours = {s.dates(): chart.calendar.get(s.label(), "") for s in spans}
    return lambda wb, at: splitother.calendar(wb, spans, main, spans[0].start, spans[-1].end, colours, at)
