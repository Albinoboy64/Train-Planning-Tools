"""What changed in a station working book since an earlier timetable (features plan phase 8): the book made from the
earlier XML with the same choices, compared with the new one row by row. In the book the changed words are bold in a
darker shade of the highlight colour (rstools.richmark), and a Changes tab lists every change, the trains taken out
included, which the book itself cannot show.

The trains of the two timetables are paired as every other comparison pairs them (rstools.trainchange.matched), day by
day and over the whole timetable, so a train that has moved to another platform or no longer calls is said to have,
not listed as taken out. Only what the book prints is compared: a train whose working times moved and public times did
not has the same row."""
from __future__ import annotations

import os
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from rstools import trainchange as TC
from rstools.days import DAY_NAMES
from rstools.naming import nonzero
from rstools.stationbook import Builder, Row, SheetRow, StationBookError, Train, days_phrase, plan_rank

ADDED, REMOVED, CHANGED = "Added", "Removed", "Changed"
TAB = "Changes"
HEADERS = ["Sheet", "Days", "Train", "Departs", "Destination", "Change", "What changed"]
WIDTHS = [8, 26, 10, 10, 24, 10, 90]
STOP = re.compile(r"([^ \n]+)\xa0\((\d{4})\)")            # a calling point as the book writes it
MOST_NAMED = 4                                              # calling points named in one change


def check_file(xml: str, earlier: str) -> None:
    """Refuse an earlier timetable the book cannot be compared with. StationBookError in plain words."""
    from rstools.fsutil import no_file
    if not os.path.isfile(earlier):
        raise StationBookError(no_file(earlier))
    kinds = [p.lower().endswith(".vpt") for p in (xml, earlier)]
    if not earlier.lower().endswith((".xml", ".vpt")):
        raise StationBookError(f"{os.path.basename(earlier)} is not an Attune XML (.xml) or VPT (.vpt).")
    if kinds[0] != kinds[1]:
        raise StationBookError("Compare two Attune XMLs or two VPTs. A VPT has no unit diagrams, so against an XML "
                               "every train's stock and inward working would show as changed.")


@dataclass
class Line:
    """A line of the Changes tab."""
    sheet: str
    days: List[int]
    train: str
    departs: str
    dest: str
    change: str
    what: str
    sort: Tuple


@dataclass
class Changes:
    """What `compare` found: the places of the changed words of each sheet's cells, by (row, column) from 0, and the
    Changes tab's lines."""
    colour: str
    marks: List[Dict[Tuple[int, int], Set[int]]]
    lines: List[Line]
    heading: str
    note: str
    counts: Dict[str, int]
    warnings: List[str] = field(default_factory=list)

    @property
    def summary(self) -> str:
        """'Since the earlier timetable: 3 trains changed, 1 added, 2 removed.'"""
        c = self.counts
        return "Since the earlier timetable: " + nonzero(
            [(c[CHANGED], lambda n: "train changed" if n == 1 else "trains changed"), (c[ADDED], lambda n: "added"),
             (c[REMOVED], lambda n: "removed")], "no changes") + "."

    def add_tab(self, wb: Any) -> None:
        from rstools.placelist import STATUS_FILLS
        from rstools.timetable.xlstyle import add_sheet
        rows = [[ln.sheet, days_text(ln.days, ln.sheet), ln.train, ln.departs, ln.dest, ln.change, ln.what]
                for ln in self.lines]
        add_sheet(wb, TAB, HEADERS, rows, WIDTHS, fills={i: STATUS_FILLS[ln.change] for i, ln in enumerate(self.lines)},
                  heading=self.heading, note=self.note)


def days_text(days: Sequence[int], sheet: str) -> str:
    """The days a change is on: blank when it is all the sheet's."""
    from rstools.stationbook import DAY_GROUPS, SINGLE_DAYS
    whole = DAY_GROUPS.get(sheet) or SINGLE_DAYS.get(sheet) or ()
    return "" if set(days) == set(whole) else days_phrase(days).removesuffix(" only")


def flat(text: str) -> str:
    """A cell's text on one line."""
    return " ".join((text or "").split())


def _version(versions: Sequence[Train], day: int) -> Optional[Train]:
    on = [t for t in versions if day in t.days]
    return max(on, key=lambda t: plan_rank(t.plan)) if on else None


class _Pairs:
    """The earlier timetable's train each new one was, and the other way round, by calendar day."""

    def __init__(self, before: Builder, after: Builder):
        self.sides = before.plan, after.plan
        self.name = after.name
        self.by_day: Dict[int, Tuple[Dict[int, Train], Dict[int, Train]]] = {}

    def on(self, day: int) -> Tuple[Dict[int, Train], Dict[int, Train]]:
        """(new train -> earlier train, earlier train -> new train) on a day, by the trains' id()."""
        if day not in self.by_day:
            of: List[Dict[int, Train]] = []
            runs: List[List[TC.Run]] = []
            for plan in self.sides:
                trains = [t for vs in plan.trains.values() for t in [_version(vs, day)] if t is not None and t.calls
                          and not t.operator]
                made = [TC.Run(t.id[:4], TC.stops_of(t.calls)) for t in trains]
                of.append({id(r): t for r, t in zip(made, trains)})
                runs.append(made)
            was: Dict[int, Train] = {}
            now: Dict[int, Train] = {}
            for a, b, _kinds in TC.matched(runs[0], runs[1]):
                if a is not None and b is not None:
                    old, new = of[0][id(a)], of[1][id(b)]
                    was[id(new)], now[id(old)] = old, new
            self.by_day[day] = was, now
        return self.by_day[day]


def _rows_of(builder: Builder, platforms: Optional[Set[str]] = None) -> Dict[Tuple[int, int], List[Row]]:
    """A week's rows at the station (whatever the platform, unless `platforms`), by the calendar day and the id() of
    their train: a train after midnight belongs to the day before only when a unit diagram says so."""
    chosen, builder.platforms = builder.platforms, platforms
    try:
        out: Dict[Tuple[int, int], List[Row]] = defaultdict(list)
        for d in range(7):
            for r in builder.build(d):
                out[(r.cal, id(r.train))].append(r)
        return out
    finally:
        builder.platforms = chosen


def _beside(row: Row, own: Sequence[Row], other: Sequence[Row]) -> Optional[Row]:
    """The other timetable's row for the same call: a train that leaves the station twice has two."""
    at = next((n for n, r in enumerate(own) if r.call == row.call), 0)
    return other[min(at, len(other) - 1)] if other else None


def compare(before: Builder, after: Builder, groups: Sequence[Tuple[str, Sequence[int]]],
            sheets: Sequence[Sequence[SheetRow]], colour: str = "") -> Changes:
    """The new book's sheets against the earlier timetable's book with the same choices. `before`: its builder;
    `sheets`: the new book's rows, a list for each day type of `groups`."""
    from rstools.stationbook import sheet_rows
    pairs = _Pairs(before, after)
    marks: List[Dict[Tuple[int, int], Set[int]]] = []
    lines: List[Line] = []
    plans = before.plan, after.plan
    unrun = [{d for d in range(7) if not any(d in t.days for vs in p.trains.values() for t in vs if not t.operator)}
             for p in plans]                                        # (a file exported without some days)
    undrawn = {d for d in range(7) if any(all(d not in dg.days for dg in p.diagrams) for p in plans)}
    olds, news = _rows_of(before), _rows_of(after)
    shown = {(*key, r.call) for key, rs in _rows_of(after, after.platforms).items() for r in rs}
    left: Set[int] = set()
    bare: Set[int] = set()
    for (sheet, every), rows in zip(groups, sheets):
        days = {d for d in range(7) if d not in unrun[0] | unrun[1]}      # (calendar days)
        left |= set(every) - days - (unrun[0] & unrun[1])
        marked: Dict[Tuple[int, int], Set[int]] = {}
        marks.append(marked)
        old_rows, _none = sheet_rows(before, every)
        bare |= undrawn & set(every) & days
        for n, e in enumerate(rows):
            if e.rows[0][1].train is not None and e.rows[0][1].train.operator:
                continue                                            # (another operator's: its file is not compared)
            for col, places in _compare_row(e, sheet, pairs, olds, news, lines, days, undrawn).items():
                if places:
                    marked[(n, col)] = places
        still = {r.cells[1].split("\n")[0] for e in rows for _d, r in e.rows}
        thinned = _taken_out(old_rows, sheet, pairs, olds, news, shown, still, days, lines)
        for n, e in enumerate(rows):                                # (a row on fewer days: its day note is marked)
            if e.day_note and e.cells[1].split("\n")[0] in thinned:
                marked[(n, 6)] = marked.get((n, 6), set()) | _note_words(e)
    lines = _joined(lines)
    how: Dict[Tuple[str, str], Set[str]] = defaultdict(set)         # (each train of a sheet counted once)
    for ln in lines:
        how[(ln.sheet, ln.train)].add(ln.change)
    counts = {ADDED: 0, REMOVED: 0, CHANGED: 0}
    for kinds in how.values():
        counts[next(iter(kinds)) if len(kinds) == 1 else CHANGED] += 1
    lines.sort(key=lambda ln: ([g[0] for g in groups].index(ln.sheet), ln.sort))
    old, new = (os.path.basename(b.plan.path) for b in (before, after))
    from rstools.rules import show_date

    def dates(b: Builder) -> str:
        return (f" ({show_date(b.plan.start[:10])} to {show_date(b.plan.end[:10])})"
                if b.plan.start and b.plan.end else "")
    res = Changes(colour or "FFFF00", marks, lines, f"{after.station_name}: {new} compared with {old}",
                  f"New timetable: {new}{dates(after)}. Earlier timetable: {old}{dates(before)}. In the book, changed "
                  "words are bold in colour. Only what the book shows is compared. Days are given where a change is "
                  "not on every day of the sheet.", counts)
    if any(t.operator for vs in after.plan.trains.values() for t in vs):
        res.note += " Other operators' trains are not compared."
    if left:
        res.warnings.append(f"Not compared on {_and([DAY_NAMES[d] for d in sorted(left)])}: one of the two timetables "
                            "has no trains at all then. Check that both were exported for every day.")
    if bare and any(p.diagrams for p in plans):
        res.warnings.append("Stock, inward workings and dividing trains are not compared on "
                            f"{_and([DAY_NAMES[d] for d in sorted(bare)])}: one of the two timetables has no unit "
                            "diagrams then.")
    if res.warnings:
        res.note += " " + " ".join(res.warnings)
    return res


def _without_units(old: Sequence[str], new: Sequence[str]) -> List[str]:
    """An earlier row's cells with what comes from the unit diagrams taken from the new one, so only the rest is
    compared: on a day one of the timetables has no unit diagrams."""
    train = old[1].partition("\n")[0] + "".join(new[1].partition("\n")[1:])
    same_calls = STOP.findall(old[6].casefold()) == STOP.findall(new[6].casefold())
    divides = any("The train divides at" in x for x in (old[6], new[6]))
    return [new[0], train, *old[2:6], new[6] if same_calls or divides else old[6]]


def _compare_row(e: SheetRow, sheet: str, pairs: _Pairs, olds, news, lines: List[Line], days: Set[int],
                 undrawn: Set[int]) -> Dict[int, Set[int]]:
    """A row of the new book against what each of its days had, its changes added to `lines`: the places of the words
    to mark in each cell."""
    from rstools.richmark import changed_pieces, pieces
    was: Dict[Tuple[str, ...], List[int]] = defaultdict(list)       # the earlier row's cells -> the days it had them
    fresh: List[int] = []
    on = [(d, r) for d, r in e.rows if r.cal in days]
    if not on:
        return {}
    for d, r in on:
        old = pairs.on(r.cal)[0].get(id(r.train))
        row = (_beside(r, news.get((r.cal, id(r.train)), ()), olds.get((r.cal, id(old)), ()))
               if old is not None else None)
        if row is None:
            fresh.append(d)
        else:
            was[tuple(_without_units(row.cells, r.cells) if {d, r.cal} & undrawn else row.cells)].append(d)
    new = e.rows[0][1]
    if not was:
        lines.append(_line(sheet, fresh, new, ADDED, _elsewhere(fresh, e, pairs, "It did not call here")))
        return {c: _words(pieces(t)) for c, t in enumerate(e.cells)}
    changed = [(cells, days) for cells, days in was.items() if list(cells) != new.cells]
    words: Dict[int, Set[int]] = defaultdict(set)
    for cells, had in changed:
        for c, (x, y) in enumerate(zip(cells, new.cells)):
            words[c] |= changed_pieces(x, y)
            if x != y and not words[c]:                             # (words only taken out: the whole cell says so)
                words[c] |= _words(pieces(y))
        lines.append(_line(sheet, had, new, CHANGED, "; ".join(what_changed(cells, new.cells))))
    if fresh:
        lines.append(_line(sheet, fresh, new, CHANGED, "Now runs on " + _and([DAY_NAMES[d] for d in sorted(fresh)])))
        if e.day_note:
            words[6] |= _note_words(e)
    return words


def _note_words(e: SheetRow) -> Set[int]:
    """The places of a row's 'Runs ... only' in its last cell."""
    from rstools.richmark import pieces
    at = len(pieces(e.cells[6][:len(e.cells[6]) - len(e.day_note)]))
    return {at + i for i in _words(pieces(e.day_note))}


def _joined(lines: Sequence[Line]) -> List[Line]:
    """Lines that say the same of a train on different days as one (the book has a row for each different working)."""
    out: Dict[tuple, Line] = {}
    for ln in lines:
        key = (ln.sheet, ln.train, ln.departs, ln.dest, ln.change, ln.what)
        if key in out:
            out[key].days = sorted({*out[key].days, *ln.days})
        else:
            out[key] = ln
    return list(out.values())


def _taken_out(old_rows: Sequence[SheetRow], sheet: str, pairs: _Pairs, olds, news, shown: Set[tuple],
               still: Set[str], days: Set[int], lines: List[Line]) -> Set[str]:
    """The earlier book's trains with nothing in the new one on some day, listed with where they went (removed when
    the train is gone from the sheet, else changed). Returns their IDs."""
    found: Dict[tuple, Tuple[Row, Set[int]]] = {}
    for e in old_rows:
        for d, r in e.rows:
            if r.cal not in days:
                continue
            new = pairs.on(r.cal)[1].get(id(r.train))
            row = (_beside(r, olds.get((r.cal, id(r.train)), ()), news.get((r.cal, id(new)), ()))
                   if new is not None else None)
            if row is not None and (r.cal, id(row.train), row.call) in shown:
                continue
            why = ("" if new is None else "It runs, but no longer leaves from here" if row is None
                   else f"Now leaves from {_platform(row.cells[5])}")
            key = (r.cells[1].split("\n")[0], r.cells[5].split("\n")[0], r.cells[4], why)
            found.setdefault(key, (r, set()))[1].add(d)
    for (train, _dep, _dest, why), (r, gone) in found.items():
        if train in still and not why:
            why = "No longer runs on " + _and([DAY_NAMES[d] for d in sorted(gone)])
        lines.append(_line(sheet, sorted(gone), r, CHANGED if train in still else REMOVED, why))
    return {key[0] for key in found}


def _elsewhere(days: Sequence[int], e: SheetRow, pairs: _Pairs, words: str) -> str:
    """'' for a new train, `words` for one that ran in the earlier timetable without leaving from here."""
    return words if all(id(r.train) in pairs.on(r.cal)[0] for d, r in e.rows if d in days) else ""


def _words(parts: Sequence[str]) -> Set[int]:
    return {i for i, p in enumerate(parts) if p.strip(" \n")}


def _and(names: Sequence[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + f" and {names[-1]}"


def _platform(cell: str) -> str:
    """'platform 12' from a departure cell ('05 34' over '(12)')."""
    m = re.search(r"\n\((.+)\)$", cell)
    return f"platform {m.group(1)}" if m else "no platform given"


def _line(sheet: str, days: Sequence[int], r: Row, change: str, what: str) -> Line:
    return Line(sheet, sorted(days), r.cells[1].split("\n")[0], r.cells[5].split("\n")[0], r.cells[4], change, what,
                r.sort)


def what_changed(old: Sequence[str], new: Sequence[str]) -> List[str]:
    """What differs between two rows' cells, in words, in the order a planner looks: the departure, its platform, the
    train itself, its stock, where it comes from and goes to, its inward working and its calls."""
    def parts(cells: Sequence[str]) -> Dict[str, str]:
        time, _nl, plat = cells[5].partition("\n")
        train, _nl, stock = cells[1].partition("\n")
        return {"Departs": time, "Platform": plat.strip("()"), "Train ID": train, "Stock": flat(stock),
                "Origin time": cells[2], "Origin": cells[3], "Destination": cells[4], "Inward working": flat(cells[0])}
    a, b = parts(old), parts(new)
    said = [f"{k} {a[k] or 'none'} → {b[k] or 'none'}" for k in a if a[k] != b[k]]
    return said + (_calls(old, new) if old[6] != new[6] else [])


def _calls(was: Sequence[str], now: Sequence[str]) -> List[str]:
    """What changed in the calling points (a train's last is in capitals in the book: named as its destination)."""
    ends = {x[4].casefold(): x[4] for x in (was, now)}
    old, new = was[6], now[6]

    def named(text: str) -> str:
        text = text.replace("\xa0", " ")
        return ends.get(text.casefold(), text.title()) if text.isupper() else text
    a, b = ({n.replace("\xa0", " ").casefold(): (named(n), t) for n, t in STOP.findall(x)} for x in (old, new))

    def some(names: List[str]) -> str:
        return ", ".join(names[:MOST_NAMED]) + (f" and {len(names) - MOST_NAMED} more" if len(names) > MOST_NAMED
                                                else "")
    out = []
    more, fewer = [b[k][0] for k in b if k not in a], [a[k][0] for k in a if k not in b]
    times = [f"{b[k][0]} {a[k][1]} → {b[k][1]}" for k in b if k in a and a[k][1] != b[k][1]]
    if more:
        out.append(f"Now calls at {some(more)}")
    if fewer:
        out.append(f"No longer calls at {some(fewer)}")
    if times:
        out.append(f"Calls retimed: {some(times)}")
    if not out and ("The train divides at" in old) != ("The train divides at" in new):
        out.append("Now divides" if "The train divides at" in new else "No longer divides")
    return out or ["Calling points or portions changed"]
