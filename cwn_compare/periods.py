"""Combine CWNs by timetable period (stage 8b of the plan to 5.0): TRENT makes a CWN for one week of each period;
this lays them out together, the first (base) period against each later one.

Trains are matched within each location tab by headcode (a berth row by its inward), day by day: day versions
grouped differently in two periods are not a change, only what a train does on a day is. A change is anything
that shows on the sheet (the DAYS cell apart), with unit diagram numbers counted or not.

Layouts:
- merged: each base tab once, a train another period changes followed by that period's version (its days, in the
  period's colour), a train a period adds put in at its time, and a note on the right of what changed and for
  which period (detailed or short);
- separate: each base tab, then beside it a tab for each period that differs there, with the period's full working
  or only its changes.
The later periods can be other CWNs made in TRENT, or the date-split parts of the Attune XML laid onto TRENT's CWN
of the first week (each part's week built from the XML, cwn_compare.fromxml, and compared with the first week's,
so only what the XML changes shows). Every part of a train can be checked too (each period's VPT, or the XML's
parts): a train that changes only where the CWN does not show has its headcode marked and a note.
In both layouts, a base train another period changes is highlighted in that period's colour (cells changed, or the whole
row), with a note naming every period that changes it. Highlighting can be turned off. The day-order function
(cwn_compare.reorder) can be run on each CWN first."""
from __future__ import annotations

import datetime
import os
import re
import shutil
import tempfile
from collections import defaultdict
from dataclasses import dataclass, field, replace
from typing import AbstractSet, Any, Callable, Dict, FrozenSet, List, Optional, Sequence, Set, Tuple

from rstools.clock import CWN_DAY_FROM, cwn_run_minutes
from rstools.naming import nonzero, plural

from .model import TWO_KINDS, is_ecs, no_letter, same_diagram, time_text

Log = Callable[[str], None]
LAYOUTS = ("merged", "separate")
SHORT = {"time": "retimed", "inwards": "inward retimed", "dep": "inward retimed", "plat": "platform",
         "dest": "destination", "unit": "units", "diag": "unit diagrams", "am": "berths", "pm": "berths",
         "from": "inward working", "in_id": "inward working", "fp": "inward working", "loc": "start, call or pass",
         "id": "headcode"}


class PeriodsError(Exception):
    """CWNs that cannot be combined (shown as it is)."""


class PartNotKnown(Exception):
    """Which part of the XML the first period's CWN is for cannot be told, so nothing is combined (its words are
    what the run says to look at)."""


@dataclass
class Period:
    path: str
    name: str
    dates: str
    model: Any
    wb: Any
    cover: Set[int]
    colour: str = ""
    assumed: bool = False               # its days had to be assumed (days.coverage)
    week: Optional[datetime.date] = None        # the Monday of the week the app made it for from an XML
    heads: Dict[str, List[str]] = field(default_factory=dict)   # tab -> its heading row, where a heading is not known
    titles: Dict[str, str] = field(default_factory=dict)        # tab -> the location's name, in its first cell
    without: Dict[str, Set[int]] = field(default_factory=dict)  # tab -> the base's columns this period's has not


@dataclass
class Diff:
    period: int                         # index into the later periods (0: the first after the base)
    kind: str                           # 'changed', 'added' or 'gone'
    base: Any                           # the base period's block (None when added)
    other: Any                          # the period's block (None when gone)
    days: Set[int]
    cells: Set[Tuple[int, int]] = field(default_factory=set)   # (row offset, column) that differ, in the base
    words: str = ""                     # what changed, in full
    short: str = ""                     # what changed, in a few words
    their_cells: Set[Tuple[int, int]] = field(default_factory=set)   # the cells that differ the period's version


# --------------------------------------------------------------------------- #
# Reading
# --------------------------------------------------------------------------- #
def read_period(path: str, progress: Callable[[float], None] = lambda f: None, formats: bool = True) -> Period:
    """A TRENT CWN and its period: the name and dates on its cover (rows 3 and 4 of the first tab). formats=False: a
    period whose looks are not copied (all but the base) is read for its trains alone, in a fraction of the memory."""
    from .days import coverage
    from .loader import LoadError, load_any
    from .model import parse_workbook
    try:
        wb = load_any(path, read_only=not formats, progress=progress)
    except LoadError as exc:
        raise PeriodsError(str(exc)) from exc
    try:
        return _period_of(path, wb, parse_workbook(wb, extra=True), coverage)
    finally:
        if not formats:
            wb.close()                            # (its tabs' names stay)


def _period_of(path: str, wb, model, coverage) -> Period:
    if not model.sheets:
        raise PeriodsError(f"No CWN location tabs (with an ID / TIME heading row) were found in "
                           f"'{os.path.basename(path)}'.")
    name, dates = "", ""
    week: Optional[datetime.date] = None
    if model.other_sheets:
        ws = wb[model.other_sheets[0]]
        lines = [_clean(ws.cell(r, 1).value) for r in range(1, 8)]
        dated = re.compile(r"\d{2}/\d{2}/\d{2,4}\s+to\s+\d{2}/\d{2}/\d{2,4}$", re.I)
        found = [i for i, t in enumerate(lines) if dated.match(t)]
        if found and found[0] > 0:
            name, dates = lines[found[0] - 1], lines[found[0]]
        week = _made_for(lines)
    cover, guessed = coverage(model, path)
    if guessed and name:                          # the cover's name says which days ('SX May 27')
        cover, guessed = coverage(model, name + ".xlsx")
        if guessed:
            cover = coverage(model, path)[0]
    _times_as_text(model)
    return Period(path, name or os.path.splitext(os.path.basename(path))[0], dates, model, wb, cover,
                  assumed=guessed, week=week, heads=_heads(wb, model),
                  titles={k: str(wb[sm.title].cell(1, 1).value or "") for k, sm in model.sheets.items()})


def _times_as_text(model) -> None:
    """Times kept as real Excel times (read as fractions of a day) made the text a CWN writes, '06.05' or '06+05', so
    they are compared with another CWN's text, written and noted as times (CWN-14)."""
    for sm in model.sheets.values():
        inward = {sm.cols[f] for f in ("dep", "inwards") if f in sm.cols}
        times = inward | ({sm.cols["time"]} if "time" in sm.cols else set())
        for b in sm.blocks:
            out_ecs = is_ecs(b.raw.get("id", ""))
            for r in b.rows:
                own = _clean(r["v"][sm.cols["in_id"] - 1]) if 0 < sm.cols.get("in_id", 0) <= len(r["v"]) else ""
                clocks = {int(i) + 1 for i in r.get("nf") or ()}
                for c, v in enumerate(r["v"], 1):
                    if isinstance(v, float) and 0 <= v < 1 and (c in times or c in clocks):
                        r["v"][c - 1] = time_text(v, is_ecs(own) if c in inward and own else out_ecs)


def _made_for(lines: Sequence[str]) -> Optional[datetime.date]:
    """The Monday a CWN this app made from an XML was made for ('Made from the Attune XML, week of 01/03/2027'); its
    cover's dates are the whole timetable's."""
    for line in lines:
        m = re.match(r"Made from the Attune XML\b.*\bweek of (\d{2}/\d{2}/\d{4})$", line)
        if m:
            try:
                return datetime.datetime.strptime(m.group(1), "%d/%m/%Y").date()
            except ValueError:
                return None
    return None


def _heads(wb, model) -> Dict[str, List[str]]:
    """The heading row of each tab with a column the CWN reader has no name for."""
    out: Dict[str, List[str]] = {}
    for key, sm in model.sheets.items():
        if len(set(sm.cols.values())) < sm.max_col:
            row = next(iter(wb[sm.title].iter_rows(min_row=sm.header_row, max_row=sm.header_row, max_col=sm.max_col,
                                                   values_only=True)), ())
            out[key] = [_clean(v) for v in row]
    return out


def _clean(v) -> str:
    return " ".join(str(v if v is not None else "").split())


def ident(b) -> Tuple[str, str]:
    return ("B", _clean(b.raw.get("in_id")).upper()) if b.is_berth else ("T", (b.base_id or "").upper())


def days_of(b, cover: Set[int], on: Optional[int] = None) -> Set[int]:
    """The days a block runs within the CWN's days; on a tab for one day (platform workings' MO, SO...), that
    day."""
    from .days import block_days
    if on is not None:
        return {on}
    return block_days(_clean(b.raw.get("days")) or b.variant or "", cover)


# --------------------------------------------------------------------------- #
# Columns: a period's laid out as the base period's, by their headings
# --------------------------------------------------------------------------- #
def _column_map(sm, to, heads: Sequence[str] = (), to_heads: Sequence[str] = ()) -> Dict[int, int]:
    """Which column of tab `to` each column of tab `sm` is: by what its heading means ('TIME' or 'DEP'), else by the
    heading's own words; a column with no heading, by its place."""
    out = {c: to.cols[f] for f, c in sm.cols.items() if f in to.cols}
    free = [c for c in range(1, to.max_col + 1) if c not in to.cols.values()]

    def head(texts: Sequence[str], c: int) -> str:
        return texts[c - 1].casefold() if c <= len(texts) else ""
    for c in range(1, sm.max_col + 1):
        if c in sm.cols.values():
            continue
        own = head(heads, c)
        hit = next((f for f in free if head(to_heads, f) == own and (own or f == c)), None)
        if hit is not None:
            out[c] = hit
            free.remove(hit)
    return out


def _as_base(sm, to, heads: Sequence[str] = (), to_heads: Sequence[str] = ()
             ) -> Tuple[Any, Set[int], List[str]]:
    """Tab `sm` with its columns in the places of the base period's tab `to` (itself when they are there already),
    the columns of `to` it does not have, and the headings of the columns with anything in them that only one of
    the two has (nothing to compare them with; DAYS is never compared as a cell)."""
    from .model import FIELD_LABELS, SheetModel
    there = _column_map(sm, to, heads, to_heads)

    missing = {c for c in range(1, to.max_col + 1) if c not in there.values()}

    def alone(tab, texts: Sequence[str], columns: Set[int]) -> List[str]:
        used = {c for c in columns if c != tab.cols.get("days")
                and any(c <= len(r["v"]) and _clean(r["v"][c - 1]) for b in tab.blocks for r in b.rows)}
        known = {at: FIELD_LABELS.get(f, f) for f, at in tab.cols.items()}
        return [known.get(c) or (texts[c - 1] if c <= len(texts) else "") or f"column {c}" for c in sorted(used)]
    lone = list(dict.fromkeys(alone(sm, heads, {c for c in range(1, sm.max_col + 1) if c not in there})
                              + alone(to, to_heads, missing)))
    if sm.max_col == to.max_col and all(a == b for a, b in there.items()) and len(there) == sm.max_col:
        return sm, missing, lone
    blocks = []
    for b in sm.blocks:
        rows = []
        for r in b.rows:
            values: List[Any] = [""] * to.max_col
            for c, at in there.items():
                if c <= len(r["v"]):
                    values[at - 1] = r["v"][c - 1]
            rows.append({**r, "v": values})
        blocks.append(replace(b, rows=rows))
    cols = {f: to.cols[f] for f in sm.cols if f in to.cols}
    return SheetModel(sm.key, sm.title, sm.header_row, cols, to.max_col, blocks, sm.footer), missing, lone


def _line_up(base: Period, p: Period) -> List[str]:
    """Lays period `p`'s tabs out in the base period's columns. Returns the headings only one of them has."""
    lone: List[str] = []
    sheets = {}
    for key, sm in p.model.sheets.items():
        if key in base.model.sheets:
            sm, p.without[key], only = _as_base(sm, base.model.sheets[key], p.heads.get(key, ()),
                                                base.heads.get(key, ()))
            lone += only
        sheets[key] = sm
    p.model = replace(p.model, sheets=sheets)
    return list(dict.fromkeys(lone))


def _named_columns(sm) -> Dict[Tuple[str, int], int]:
    """The planner's own columns of a tab by heading and which of that heading it is (one with no heading: by its place
    after the table). The app's own Change notes column (a comparison's) is not one."""
    from .writer import NOTES_HEADING
    nth: Dict[str, int] = defaultdict(int)
    out = {}
    for c, heading in sm.extra.items():
        if heading != NOTES_HEADING:
            nth[heading.casefold()] += 1
            out[(heading.casefold(), nth[heading.casefold()] if heading else c - sm.max_col)] = c
    return out


def _own_columns(base: Period, others: Sequence[Period], every_row: bool, warnings: List[str]
                 ) -> Dict[str, Dict[int, str]]:
    """The planner's own columns right of the table (Remarks...): the base's keep their places, and a later period's go
    under the base's of the same heading or in columns after them, which are returned for each tab ({column: heading}).
    They are shown, never compared, so a warning says which of a later period's rows show theirs (`every_row`: its
    tabs have all of them). Done before the periods are laid out in the base's columns (_line_up)."""
    after: Dict[str, Dict[int, str]] = {}
    said: Dict[int, Dict[str, None]] = defaultdict(dict)
    for key, sm in base.model.sheets.items():
        names = _named_columns(sm)
        sm.extra = {c: sm.extra[c] for c in names.values()}
        after[key] = {}
        for n, p in enumerate(others):
            psm = p.model.sheets.get(key)
            if psm is None or not psm.extra:
                continue
            to: Dict[int, int] = {}
            for name, c in _named_columns(psm).items():
                if name not in names:
                    names[name] = max(sm.max_col, *names.values(), 0) + 1
                    after[key][names[name]] = psm.extra[c]
                to[c] = names[name]
            used = set()
            for r in (r for b in psm.blocks for r in b.rows if r.get("x")):
                used |= to.keys() & r["x"].keys()
                r["x"] = {to[c]: v for c, v in r["x"].items() if c in to}
            said[n].update((psm.extra[c] or "with no heading", None) for c in sorted(used))
    for n, heads in said.items():
        if heads:
            one = len(heads) == 1
            warnings.append(f"{others[n].name}'s own {'column' if one else 'columns'} {', '.join(heads)} "
                            f"{'is' if one else 'are'} not compared, and {'is' if one else 'are'} shown only on "
                            f"{'the tabs it has here' if every_row else 'the trains it changes or adds'}.")
    return after


# --------------------------------------------------------------------------- #
# Comparing
# --------------------------------------------------------------------------- #
def _values(b) -> List[List[str]]:
    return [[_clean(v) for v in r["v"]] for r in b.rows]


def _row_pairs(va: List[List[str]], vb: List[List[str]], unit_cols: Set[int], diag_col: int = 0
               ) -> List[Tuple[Optional[int], Optional[int]]]:
    """The rows of two versions of a train paired up: the main rows together, then rows the same in both (lines
    in another order are no change), then those the same but for a diagram's letter, then unit rows by diagram and
    note rows in order; a row left over has None for its partner."""
    def key(row):
        return tuple(x.casefold() for x in row)

    def bare(row):
        return tuple(no_letter(x) if c == diag_col else x for c, x in enumerate(key(row), 1))

    def is_unit(row):
        return any(c - 1 < len(row) and row[c - 1] for c in unit_cols)

    pairs: List[Tuple[Optional[int], Optional[int]]] = [(0, 0)] if va and vb else []
    left_a = list(range(1, len(va)))
    left_b = list(range(1, len(vb)))
    for by in (key, bare) if diag_col else (key,):
        for i in list(left_a):
            for j in left_b:
                if by(va[i]) == by(vb[j]):
                    pairs.append((i, j))
                    left_a.remove(i)
                    left_b.remove(j)
                    break
    for unit in (True, False):
        ka = [i for i in left_a if is_unit(va[i]) == unit]
        kb = [j for j in left_b if is_unit(vb[j]) == unit]
        for n in range(max(len(ka), len(kb))):
            pairs.append((ka[n] if n < len(ka) else None, kb[n] if n < len(kb) else None))
    return pairs


PORTION = re.compile(r" \[[^\[\]]*\]$")      # where the units' own portion ends or started: 'Horsham [Victoria]'


def _only_portion(x: str, y: str) -> bool:
    """One destination or start, with where its units' portion ends or started given in one of the two only."""
    return x != y and PORTION.sub("", x) == PORTION.sub("", y) and (PORTION.sub("", x) == x or PORTION.sub("", y) == y)


def _differ(a, b, skip: Set[int], unit_cols: Set[int], diag_col: int = 0,
            portion_cols: AbstractSet[int] = frozenset()
            ) -> Tuple[Set[Tuple[int, int]], Set[Tuple[int, int]], List[str]]:
    """The cells that differ between two versions of a train, as (row offset, column) in each, and what kind of
    change each pair of rows shows ('main:COLUMN', 'units', 'notes'). `diag_col`: the unit diagrams' column, where a
    letter TRENT adds is no change. `portion_cols`: DESTINATION and FROM, given where both are weeks built from
    the XML: a week with no unit for the train cannot say where its portion ends or started, which is no change."""
    va, vb = _values(a), _values(b)
    if all(any(c - 1 < len(r) and r[c - 1] for r in v for c in unit_cols) for v in (va, vb)):
        portion_cols = frozenset()
    in_a: Set[Tuple[int, int]] = set()
    in_b: Set[Tuple[int, int]] = set()
    what: List[str] = []
    width = max([len(r) for r in va + vb] or [0])
    for i, j in _row_pairs(va, vb, unit_cols, diag_col):
        ra = va[i] if i is not None else []
        rb = vb[j] if j is not None else []
        unit_row = any(c - 1 < len(r) and r[c - 1] for r in (ra, rb) for c in unit_cols)
        for c in range(1, width + 1):
            if c in skip:
                continue
            x = ra[c - 1] if c - 1 < len(ra) else ""
            y = rb[c - 1] if c - 1 < len(rb) else ""
            if x.casefold() == y.casefold() or c == diag_col and same_diagram(x.casefold(), y.casefold()):
                continue
            if c in portion_cols and i == 0 and j == 0 and _only_portion(x.casefold(), y.casefold()):
                continue
            if i is not None and x:
                in_a.add((i, c))
            if j is not None and y:
                in_b.add((j, c))
            what.append(f"main:{c}" if i == 0 and j == 0 else "units" if unit_row else "notes")
    return in_a, in_b, what


def _describe(a, b, what: List[str], cols: Dict[str, int]) -> Tuple[str, str]:
    """What changed from block a to block b: in full ('Time 06.33 (was 06.35)') and in short ('retimed')."""
    from .model import FIELD_LABELS
    name_of = {c: f for f, c in cols.items()}
    va, vb = _values(a), _values(b)
    full: List[str] = []
    short: List[str] = []
    for item in dict.fromkeys(what):
        if item.startswith("main:"):
            c = int(item[5:])
            f = name_of.get(c, "")
            old = va[0][c - 1] if c - 1 < len(va[0]) else ""
            new = vb[0][c - 1] if c - 1 < len(vb[0]) else ""
            label = FIELD_LABELS.get(f, f or f"column {c}")
            full.append(f"{label} {new or 'blank'} (was {old or 'blank'})")
            short.append(SHORT.get(f, label.lower()))
        elif item == "units":
            full.append("Units")
            short.append("units")
        else:
            full.append("Route or note lines")
            short.append("notes")
    return "; ".join(dict.fromkeys(full)) or "Rows changed", ", ".join(dict.fromkeys(short)).capitalize() or "Changed"


def compare_tab(base_sm, other_sm, base_cover: Set[int], other_cover: Set[int], period: int,
                count_diagrams: bool = True, without: AbstractSet[int] = frozenset(), built: bool = False
                ) -> List[Diff]:
    """Every difference between a base tab and a period's (its columns in the base's places: _as_base), train by
    train and day by day. `without`: the base's columns the period does not have, which are not compared. `built`:
    both are weeks built from the XML."""
    skip = {base_sm.cols.get("days"), *without}
    if not count_diagrams:
        skip.add(base_sm.cols.get("diag"))
    skip.discard(None)
    units = {base_sm.cols[k] for k in ("unit", "diag", "am", "pm") if base_sm.cols.get(k)}
    portions = {base_sm.cols[k] for k in ("dest", "from") if built and base_sm.cols.get(k)}
    from .days import sheet_day
    on = sheet_day(base_sm)
    mine: Dict[tuple, list] = defaultdict(list)
    theirs: Dict[tuple, list] = defaultdict(list)
    for b in base_sm.blocks:
        mine[ident(b)].append((b, days_of(b, base_cover, on)))
    for b in (other_sm.blocks if other_sm is not None else ()):
        theirs[ident(b)].append((b, days_of(b, other_cover, on)))
    out: List[Diff] = []
    on_both = base_cover & other_cover if on is None else {on}
    for key in list(mine) + [k for k in theirs if k not in mine]:
        ours, others = mine.get(key, []), theirs.get(key, [])
        # a headcode can be on a tab more than once on a day (a train passing twice): each version is paired with
        # the other period's closest one, fewest differences first, and each day is used once on each side
        tried = []
        for x, (b, bd) in enumerate(ours):
            for y, (o, od) in enumerate(others):
                if bd & od:
                    cells, theirs_cells, what = _differ(b, o, skip, units, base_sm.cols.get("diag") or 0,
                                                        portions)
                    tried.append((len(what), x, y, cells, theirs_cells, what))
        tried.sort(key=lambda t: (t[0], t[1], t[2]))
        used_b: Dict[int, Set[int]] = defaultdict(set)
        used_o: Dict[int, Set[int]] = defaultdict(set)
        for _count, x, y, cells, theirs_cells, what in tried:
            (b, bd), (o, od) = ours[x], others[y]
            both = (bd & od) - used_b[x] - used_o[y]
            if not both:
                continue
            used_b[x] |= both
            used_o[y] |= both
            if what:
                words, short = _describe(b, o, what, base_sm.cols)
                out.append(Diff(period, "changed", b, o, both, cells, words, short, theirs_cells))
        for x, (b, bd) in enumerate(ours):
            gone = (bd & on_both) - used_b[x]
            if gone:
                out.append(Diff(period, "gone", b, None, gone, set(), "Does not run", "Does not run"))
        for y, (o, od) in enumerate(others):
            added = (od & on_both) - used_o[y]
            if added:
                out.append(Diff(period, "added", None, o, added, set(), "Added", "Added"))
    return out


# --------------------------------------------------------------------------- #
# Every part of a train (the owner's second kind of change: one the CWN may not show)
# --------------------------------------------------------------------------- #
Runs = Dict[int, List[tuple]]           # weekday -> [(trainchange.Run, everything else about it)]


def vpt_runs(path: str) -> Runs:
    """Each weekday's trains in a VPT, with every field of their legs and headers (times, platforms, lines,
    allowances, activities, timing load, speed...), so any change to a train is seen."""
    from rstools.timetable import vpt as V
    from rstools.trainchange import Run, Stop
    _top, heads, legs = V._records(path)
    out: Runs = defaultdict(list)
    for h in heads:
        rows = sorted(legs.get(h[6], []), key=lambda r: V._num(r[2], "leg order"))
        calls: List[Stop] = []
        arrival: Optional[int] = None
        for r in rows:
            frm, to = r[3].strip(), r[4].strip()
            if frm == to:
                continue
            start, end = V._num(r[11], "time"), V._num(r[9], "time")
            calls.append(Stop(frm, arrival if calls else None, start, r[19].strip(), r[26].strip() == "S"
                              or not calls))
            arrival = end
            last = to
        if calls and arrival is not None:
            calls.append(Stop(last, arrival, None))
        run = Run(h[1].strip()[:4].upper(), tuple(calls))
        extra = (tuple(tuple(x.strip() for x in r[3:27]) for r in rows),
                 tuple(h[i].strip() for i in (11, 34, 46, 47)))
        for day in V.days_from_bits(V._num(h[13], "days field")):
            out[day].append((run, extra))
    return out


def xml_runs(xmls, span) -> Runs:
    """Each weekday's trains in one part of the XML (rstools.trainchange.runs: calls, platforms, units, unit
    types)."""
    from rstools.trainchange import runs
    return {wd: [(r, ()) for r in runs(xmls, span, wd)] for wd in span.weekdays()}


def full_changes(before: Runs, after: Runs, days: Set[int]) -> Dict[str, List[Tuple[Set[int], str, str]]]:
    """Every train that differs in any way between two timetables, on `days`: {headcode: [(days, in full,
    short)]}, each different change with the days it is made on."""
    from rstools.trainchange import compare, pairs
    found: Dict[Tuple[str, str, str], Set[int]] = defaultdict(set)
    for wd in sorted(days):
        a = {id(r): x for r, x in before.get(wd, [])}
        b = {id(r): x for r, x in after.get(wd, [])}
        paired, gone, new = pairs([r for r, _x in before.get(wd, [])], [r for r, _x in after.get(wd, [])])
        for ra, rb in paired:
            if ra == rb and a[id(ra)] == b[id(rb)]:
                continue
            kinds = compare(ra, rb)
            full = "; ".join(f"{k} {d}".strip() for k, d in kinds) or "Other details"
            short = ", ".join(k for k, _d in kinds).capitalize() or "Other details"
            found[(ra.headcode, full, short)].add(wd)
        for r in gone:
            found[(r.headcode, "Does not run", "Does not run")].add(wd)
        for r in new:
            found[(r.headcode, "Added", "Added")].add(wd)
    out: Dict[str, List[Tuple[Set[int], str, str]]] = defaultdict(list)
    for (hc, full, short), on in found.items():
        out[hc].append((on, full, short))
    return dict(out)


# --------------------------------------------------------------------------- #
# Periods from the XML, laid onto TRENT's CWN of the first week
# --------------------------------------------------------------------------- #
def monday_in(span) -> "datetime.date":
    """The Monday of a week in the part: its first whole week where it has one, else the week it starts in."""
    import datetime as dt
    first = span.start + dt.timedelta(days=(7 - span.start.weekday()) % 7)
    if first + dt.timedelta(days=6) <= span.end:
        return first
    return span.start - dt.timedelta(days=span.start.weekday())


def cover_dates(base: Period) -> Any:
    """The dates the base CWN is for (a datesplit.Span): the week the app made it for, else those on its cover; None
    without any that can be read."""
    from rstools import datesplit as DS
    if base.week is not None and base.cover:
        return DS.Span(base.week + datetime.timedelta(days=min(base.cover)),
                       base.week + datetime.timedelta(days=max(base.cover)))
    text = re.sub(r"(\d{2}/\d{2}/)\d{2}(\d{2})\b", r"\1\2", base.dates)
    return DS.span_of(re.sub(r"\s+to\s+", " to ", text, flags=re.I)) if text else None


Facts = Dict[tuple, FrozenSet[tuple]]


def _facts(model, cover: Set[int]) -> List[Facts]:
    """What a CWN says of each train on each tab on each day, for telling which part it is for: its times; its times
    and platforms; its times and unit diagrams."""
    from .model import norm_bracket
    out: List[Dict[tuple, Set[tuple]]] = [defaultdict(set) for _ in range(3)]
    for key, sm in model.sheets.items():
        for b in sm.blocks:
            at = _sort_minutes(b)
            at = at if at == NO_TIME else at % 1440
            diags = tuple(sorted(norm_bracket(_clean(u.raw.get("diag"))) for u in b.units))
            for day in days_of(b, cover):
                for facts, fact in zip(out, ((at,), (at, _clean(b.raw.get("plat")).casefold()), (at, *diags))):
                    facts[(key, ident(b), day)].add(fact)
    return [{k: frozenset(v) for k, v in facts.items()} for facts in out]


CLEARLY = 2         # the CWN's trains tell its part when they agree with it at least this many times for each time they
#                     agree with another part instead


def _agrees(mine: List[Facts], one: List[Facts], other: List[Facts], listed: bool) -> int:
    """How often the base CWN agrees with one part where another differs: on the trains it lists, or (not `listed`)
    on those it does not have either."""
    none: FrozenSet[tuple] = frozenset()
    return sum((k in m) == listed and a.get(k, none) != b.get(k, none) and m.get(k, none) == a.get(k, none)
               for m, a, b in zip(mine, one, other) for k in a.keys() | b.keys())


def _telling(facts: List[List[Facts]]) -> List[List[Facts]]:
    """The parts' facts less those all of them share, which tell nothing: most of a timetable."""
    out: List[List[Facts]] = [[] for _ in facts]
    for kinds in zip(*facts):
        first, *rest = kinds
        shared = {k for k, v in first.items() if all(one.get(k) == v for one in rest)}
        for mine, one in zip(out, kinds):
            mine.append({k: v for k, v in one.items() if k not in shared})
    return out


def _leaning(mine: List[Facts], facts: List[List[Facts]]) -> Tuple[Optional[int], bool]:
    """(The part, as its place in `facts`, the base CWN's trains agree with clearly more than with every other, or
    None; whether they agree with another more than with the first.) The trains it lists tell first; those it does
    not have only where they say nothing, as a CWN may leave some out."""
    parts = range(len(facts))
    facts = _telling(facts)
    for listed in (True, False):
        by = [[_agrees(mine, a, b, listed) if a is not b else 0 for b in facts] for a in facts]
        for n in parts:
            if all(by[n][m] > 0 and by[n][m] >= CLEARLY * by[m][n] for m in parts if m != n):
                return n, False
        if any(any(row) for row in by):
            return None, any(by[m][0] > by[0][m] for m in parts)
    return None, False


def _part_of(base: Period, spans: Sequence[Any], week: Callable[[Any], Any], log: Log) -> Any:
    """The part of the XML the base CWN is for: the only one its dates touch; else the one its trains agree with
    clearly more than with any other (`week` builds a part's week from the XML); else, where nothing speaks against
    it, the one its dates start in. PartNotKnown when none of these tells."""
    dates = cover_dates(base)
    near = [s for s in spans if dates is not None and s.start <= dates.end and s.end >= dates.start]
    if len(near) == 1:
        return near[0]
    among = near or list(spans)
    n, against_first = _leaning(_facts(base.model, base.cover), [_facts(week(s), base.cover) for s in among])
    if n is not None:
        log(f"The first period's CWN is for {among[n].dates()} of the XML, going by its trains.")
        return among[n]
    if near and dates.start >= near[0].start and not against_first:
        log(f"The first period's CWN is for {near[0].dates()} of the XML, going by the first date on its cover.")
        return near[0]
    raise PartNotKnown(
        "It cannot be told which part of the Attune XML the first period's CWN is for "
        f"({' or '.join(s.dates() for s in among)}) from its cover or its trains, so nothing was combined. Put the "
        "dates of its part on its cover, on the row under its name, and combine them again.")


SAME_VISIT = 5          # minutes: day variants of one visit to a place may be this far apart; another visit is further


def _onto(diffs: List[Diff], against_sm, sm, cover: Set[int]) -> Tuple[List[Diff], int]:
    """Differences between two built weeks laid onto TRENT's tab `sm`: each changed or dropped train is the CWN's
    own row for it on those days (its changed cells by column name), an added one only where the CWN has no
    such train then. A train on the tab more than once a day (it calls twice) is laid on the row of that visit, by
    its time. Returns (those differences, how many the CWN has no row for)."""
    by: Dict[tuple, list] = defaultdict(list)
    for b in sm.blocks:
        by[ident(b)].append((b, days_of(b, cover)))
    built: Dict[tuple, List[Set[int]]] = defaultdict(list)
    for b in against_sm.blocks:
        built[ident(b)].append(days_of(b, cover))
    to_col = {against_sm.cols[f]: sm.cols[f] for f in against_sm.cols if f in sm.cols}
    out: List[Diff] = []
    missed = 0
    for d in diffs:
        if d.kind == "added":
            # (as many rows as the first week built has: this one is new, a second visit perhaps)
            key = ident(d.other)
            if sum(bool(bd & d.days) for _b, bd in by.get(key, [])) <= sum(bool(bd & d.days)
                                                                           for bd in built.get(key, [])):
                out.append(d)
            continue
        at = _sort_minutes(d.base)
        cands = [(_apart(_sort_minutes(b), at), b, bd) for b, bd in by.get(ident(d.base), []) if bd & d.days]
        if not cands:
            missed += 1
            continue
        near = min(c[0] for c in cands) + SAME_VISIT
        _gap, b, bd = min((c for c in cands if c[0] <= near), key=lambda c: (-len(c[2] & d.days), c[0]))
        cells = {(0, to_col[c]) for r, c in d.cells if r == 0 and c in to_col}
        out.append(Diff(d.period, d.kind, b, d.other, d.days & bd, cells, d.words, d.short, d.their_cells))
    return out, missed


# --------------------------------------------------------------------------- #
# Writing
# --------------------------------------------------------------------------- #
class _Writer:
    """A fresh workbook in the CWNs' own look: the base's cover, then the tabs as asked."""

    def __init__(self, base: Period):
        from openpyxl import Workbook

        from rstools.xlsave import Looks
        self.wb = Workbook(write_only=True)
        self.base = base
        self.taken: List[str] = []
        self.fonts: Dict[tuple, object] = {}
        self.fills: Dict[str, object] = {}
        self.looks = Looks()

    def font(self, name: str, size: float, bold: bool, italic: bool):
        from openpyxl.styles import Font
        key = (name, size, bold, italic)
        if key not in self.fonts:
            self.fonts[key] = Font(name=name, size=size, bold=bold, italic=italic)
        return self.fonts[key]

    def fill(self, colour: str):
        from openpyxl.styles import PatternFill
        if colour not in self.fills:
            self.fills[colour] = PatternFill("solid", fgColor="FF" + colour[-6:])
        return self.fills[colour]

    def sheet(self, name: str):
        from rstools.fsutil import sheet_title
        title = sheet_title(name, self.taken)
        self.taken.append(title)
        return self.wb.create_sheet(title)

    def copy_cover(self):
        from openpyxl.styles import Alignment

        from rstools.xlrows import rows_for
        from rstools.xlsave import text_cell
        for title in self.base.model.other_sheets[:1]:
            src = self.base.wb[title]
            ws = self.sheet(title.strip() or "Cover")
            for col, dim in src.column_dimensions.items():
                if dim.width:
                    ws.column_dimensions[col].width = dim.width
            from rstools.printfit import fit
            fit(ws)                          # (before the first row: a write-only sheet writes its set-up then)
            merged = {(m.min_row, m.min_col): m for m in src.merged_cells.ranges if m.max_row <= 200}
            for m in merged.values():
                ws.merged_cells.add(m.coord)
            made = rows_for(ws, self.looks)
            for row in src.iter_rows(min_row=1, max_row=min(src.max_row, 200)):
                cells = []
                for c in row:
                    cell = text_cell(ws, c.value)
                    if c.value is not None:
                        cell.font = self.font(c.font.name or "Calibri", float(c.font.sz or 11), bool(c.font.b),
                                              bool(c.font.i))
                        if (c.row, c.column) in merged and c.alignment.horizontal:
                            cell.alignment = Alignment(horizontal=c.alignment.horizontal)
                    cells.append(cell)
                made.row(cells)
            made.done()

    def tab(self, name: str, src_title: str, sm, rows: List[Tuple[list, dict, Dict[int, str], str]],
            title_suffix: str = "", after: Optional[Dict[int, str]] = None) -> None:
        """rows: (values, the row's spec, {column: fill colour}, note). `after`: a later period's own columns, each
        shown where a row has something in it (_own_columns)."""
        from openpyxl.styles import Alignment, Border, Side

        from rstools.xlrows import rows_for
        from rstools.xlsave import text_cell
        src = self.base.wb[src_title] if src_title in self.base.wb.sheetnames else None
        ws = self.sheet(name)
        width = sm.max_col
        used = {c for _v, spec, _f, _n in rows for c in spec.get("x", ())}
        shown = {c: c for c in sm.extra}                # the planner's own columns: {its number: where it goes}
        heads: Dict[int, str] = {}
        for c in sorted(used & set(after or ())):
            shown[c] = max(width, *shown.values(), 0) + 1
            heads[shown[c]] = (after or {})[c]
        note_col = max(width, *shown.values(), 0) + 1
        if src is not None:
            for col, dim in src.column_dimensions.items():
                if dim.width:
                    ws.column_dimensions[col].width = dim.width
        from openpyxl.utils import get_column_letter
        for at in heads:
            ws.column_dimensions[get_column_letter(at)].width = 30
        ws.column_dimensions[get_column_letter(note_col)].width = 60
        ws.freeze_panes = f"A{sm.header_row + 1}"
        from rstools.printfit import fit
        fit(ws)                              # (before the first row: a write-only sheet writes its set-up then)
        sample = src.cell(sm.header_row + 1, 1) if src is not None else None
        fname = (sample.font.name if sample is not None else None) or "Courier New"
        fsize = float((sample.font.sz if sample is not None else None) or 12)
        aligns = {}
        if src is not None:
            for c in range(1, width + 1):
                h = src.cell(sm.header_row + 1, c).alignment.horizontal
                aligns[c] = Alignment(horizontal=h) if h else None
        hair = Border(bottom=Side(style="hair"))
        made = rows_for(ws, self.looks)
        for r in range(1, sm.header_row + 1):          # the title and heading rows as they are
            cells = []
            for c in range(1, note_col + 1):
                v = src.cell(r, c).value if src is not None and (c <= width or c in sm.extra) else None
                if r == sm.header_row and c in heads:
                    v = heads[c] or None
                if r == 1 and c == 1 and title_suffix:
                    v = f"{_clean(v)} – {title_suffix}"
                if r == sm.header_row and c == note_col:
                    v = "NOTES"
                cell = text_cell(ws, v)
                if v is not None:
                    cell.font = self.font(fname, fsize, True, False)
                cells.append(cell)
            made.row(cells)
        for values, spec, fills, note in rows:
            font = self.font(fname, fsize, bool(spec.get("b")), bool(spec.get("i")))
            base_fill = spec.get("fill")
            own = {shown[c]: v for c, v in spec.get("x", {}).items() if c in shown}
            whole = str(base_fill)[-6:] if base_fill else ""
            row: list = []
            for c in range(1, note_col):
                if c > width and c not in own:
                    row.append(None)
                    continue
                v, number_format = own[c] if c in own else (values[c - 1] if c <= len(values) else None, "")
                colour = fills.get(c) or whole
                row.append((v if v != "" else None, font, hair, aligns.get(c), self.fill(colour) if colour else None,
                            number_format))
            if note:                                # no format on an empty cell (Excel counts each one)
                beside = fills.get(note_col)
                row.append((note, font, None, None, self.fill(beside) if beside else None, ""))
            made.row(row)
        if src is not None and src.auto_filter.ref:     # its filter buttons, over the rows and columns there are now
            first = src.auto_filter.ref.split(":")[0].replace("$", "")
            ws.auto_filter.ref = f"{first}:{get_column_letter(note_col)}{sm.header_row + len(rows)}"
        made.done()

    def save(self, path: str):
        from rstools.fsutil import atomic_new_path
        from rstools.xlsave import save_written
        with atomic_new_path(path) as tmp:     # never over a file that appeared meanwhile, never half-written
            save_written(self.wb, tmp)


def _code(days: Set[int], cover: Set[int]) -> str:
    """A DAYS code within the CWN's days; blank for every day of it, as TRENT writes it."""
    from rstools.days import code_within
    if set(days) >= set(cover):
        return ""
    return code_within(set(days), set(cover), sx_style=5 not in cover and 6 not in cover)


def _block_rows(b, fills: Dict[Tuple[int, int], str], note: str, whole: Optional[str] = None,
                days: Optional[str] = None, days_col: Optional[int] = None) -> list:
    out = []
    for n, r in enumerate(b.rows):
        values = list(r["v"])
        if days is not None and n == 0 and days_col:
            while len(values) < days_col:
                values.append("")
            values[days_col - 1] = days
        row_fills = {c: colour for (o, c), colour in fills.items() if o == n}
        if whole:
            row_fills = {c: whole for c in range(1, len(values) + 1)}
        out.append((values, r, row_fills, note if n == 0 else ""))
    return out


def _note(diffs: List[Diff], periods: Sequence[Period], cover: Set[int], detailed: bool) -> str:
    parts = []
    for d in diffs:
        what = d.words if detailed else d.short
        parts.append(f"{periods[d.period].name} ({_code(d.days, cover) or 'every day'}): {what}")
    return " | ".join(parts)


def _base_marks(diffs: List[Diff], periods: Sequence[Period], whole: bool, highlight: bool
                ) -> Tuple[Dict[Tuple[int, int], str], Optional[str]]:
    """How a base block is highlighted: the cells each period changes, in its colour (the first period's where
    two change the same cell), or the whole block in the first changing period's colour."""
    if not highlight or not diffs:
        return {}, None
    first = periods[min(d.period for d in diffs)].colour
    if whole:
        return {}, first
    marks: Dict[Tuple[int, int], str] = {}
    for d in sorted(diffs, key=lambda d: -d.period):
        for cell in d.cells:
            marks[cell] = periods[d.period].colour
    return marks, None


NO_TIME = 99999


def _sort_minutes(b) -> int:
    """A row's time (a berth's arrival) in minutes, '+1' counted on past midnight; NO_TIME without one."""
    m = cwn_run_minutes(_clean(b.raw.get("time")) or _clean(b.raw.get("inwards")))
    return NO_TIME if m is None else m


def _apart(a: int, b: int) -> int:
    """Minutes between two rows' times, the way round midnight that is shorter."""
    from .reorder import time_gap
    return abs(a - b) if NO_TIME in (a, b) else time_gap(a, b)


def _run_on(blocks: Sequence[Any]) -> List[int]:
    """The rows' times as they run down a tab: one before 03:00 with no '+1' is after midnight when it follows a train
    over six hours later (at the top of a tab it is the morning's), and a row with no time goes with the one above
    it."""
    out: List[int] = []
    for b in blocks:
        m = _sort_minutes(b)
        if m == NO_TIME:
            m = out[-1] if out else 0
        elif m < CWN_DAY_FROM and out and out[-1] - m > 360:
            m += 1440
        out.append(m)
    return out


def _places(sm) -> Tuple[Dict[str, Tuple[int, int]], bool]:
    """Where each of a tab's rows belongs in it: {block key: (0, or 1 for a berth on a tab that lists its berths
    after its trains, minutes)}, and whether the tab is one of those (a CWN made from the XML; TRENT's lists them
    among the trains by time)."""
    times = _run_on(sm.blocks)
    trains = [b for b in sm.blocks if not b.is_berth]
    berths = sm.blocks[len(trains):]
    apart = times != sorted(times) and all(b.is_berth for b in berths)
    if apart:
        times = _run_on(trains) + _run_on(berths)
    return {b.key: (int(apart and b.is_berth), m) for b, m in zip(sm.blocks, times)}, apart


@dataclass(frozen=True)
class _Look:
    """How the combined workbook is laid out and marked (combine's choices)."""
    layout: str
    only_changes: bool
    highlight: bool
    whole_row: bool
    detailed: bool


def _check_choices(layout: str, base_path: str, other_paths: Sequence[str], xml_path: str, vpt_path: str,
                   vpts: Sequence[str], all_changes: bool) -> None:
    """Refuses choices that do not go together, and a file that is not there."""
    if layout not in LAYOUTS:
        raise PeriodsError("Choose how to lay the periods out: merged or separate.")
    if not other_paths and not xml_path:
        raise PeriodsError("Choose the CWN of at least one other timetable period, or the Attune XML.")
    if other_paths and xml_path:
        raise PeriodsError("Choose either the other periods' CWNs or the Attune XML, not both.")
    if all_changes and not xml_path and len(vpts) != 1 + len(other_paths):
        raise PeriodsError("To check every part of each train, choose a VPT for each period, the first one first.")
    for given_path in [base_path, *other_paths, *([xml_path] if xml_path else []), *([vpt_path] if vpt_path else []),
                       *vpts]:
        if not os.path.isfile(given_path):
            from rstools.fsutil import no_file
            raise PeriodsError(no_file(given_path))
    from rstools.fsutil import given_twice
    for paths, what in (([base_path, *other_paths], "CWN"), (vpts, "VPT")):
        twice = given_twice(paths)
        if twice:
            raise PeriodsError(f"The same {what} is given for two periods ({os.path.basename(twice)}). Choose each "
                               "period's own.")


def _read_periods(base_path: str, other_paths: Sequence[str], reorder: bool, log: Log,
                  progress: Callable[[float, str], None]) -> List[Period]:
    """Each period's CWN read, the base first (put in day order first when asked)."""
    temp = tempfile.mkdtemp(prefix="tpt-periods-") if reorder else ""
    try:
        periods: List[Period] = []
        paths = [base_path, *other_paths]
        for n, path in enumerate(paths):
            progress(0.05 + 0.5 * n / len(paths), f"Reading {os.path.basename(path)}...")
            log(f"Reading {os.path.basename(path)}")
            use = path
            if reorder:
                from .reorder import ReorderError, reorder_cwn
                try:
                    use = reorder_cwn(path, temp, f"period {n}", merge=True)["path"] or path   # '': in order
                except ReorderError as exc:
                    raise PeriodsError(str(exc)) from exc
            periods.append(read_period(use, formats=n == 0))
            periods[-1].path = path
        if len({p.model.workings() for p in periods}) > 1:
            raise PeriodsError(TWO_KINDS)
    finally:
        if temp:
            shutil.rmtree(temp, ignore_errors=True)
    return periods


def _later_parts(base: Period, periods: List[Period], xml_path: str, vpt_path: str, vpts: Sequence[str],
                 all_changes: bool, log: Log, progress: Callable[[float, str], None], warnings: List[str]
                 ) -> Tuple[List[object], List[Dict[str, List[Tuple[Set[int], str, str]]]]]:
    """Adds the Attune XML's date-split parts to `periods`, when there is an XML. Returns (what each later period
    is compared against, None for the base CWN; each period's changes from the full check, [] without it)."""
    against: List[object] = [None] * (len(periods) - 1)
    full: List[Dict[str, List[Tuple[Set[int], str, str]]]] = []
    if xml_path:
        parts = _xml_periods(base, xml_path, vpt_path, all_changes, log, progress, warnings)
        periods += [p for p, _a, _f in parts]
        against = [a for _p, a, _f in parts]
        full = [f for _p, _a, f in parts]
    elif all_changes:
        from rstools.timetable.prints import PrintError
        try:
            progress(0.55, "Reading the VPTs...")
            runs = [vpt_runs(v) for v in vpts]
        except PrintError as exc:
            raise PeriodsError(str(exc)) from exc
        full = [full_changes(runs[0], r, base.cover & p.cover) for r, p in zip(runs[1:], periods[1:])]
    return against, full


def _named_others(base: Period, periods: List[Period], names: Optional[Sequence[str]],
                  colours: Optional[Sequence[str]], xml_path: str, warnings: List[str]) -> List[Period]:
    """The later periods, each with its given name and its colour; warns of tabs the base period lacks."""
    from rstools import datesplit as DS
    for n, given in enumerate(names or ()):
        if n < len(periods) and given.strip():
            periods[n].name = given.strip()
    others = periods[1:]
    _told_apart(others)
    if not others:
        raise PeriodsError("The Attune XML has no date splits: the whole timetable is one part, so there is "
                           "nothing to lay onto the CWN.")
    palette = list(colours or ()) + [c for c in DS.COLOURS if c not in (colours or ())]
    for n, p in enumerate(others):
        p.colour = palette[n % len(palette)][-6:]
    for p in others:
        extra = sorted(set(p.model.sheets) - set(base.model.sheets))
        if extra and not xml_path:
            warnings.append(f"{p.name} has {plural(len(extra), 'tab')} the base period does not have, so "
                            f"{'it is' if len(extra) == 1 else 'they are'} left out: {', '.join(extra)}.")
    return others


def _say_columns(base: Period, others: Sequence[Period], warnings: List[str]) -> None:
    """Lays each later CWN out in the base's columns; warns of columns only one of the two has."""
    for p in others:
        lone = _line_up(base, p)
        if lone:
            warnings.append(f"{p.name} and {base.name} do not both have {plural(len(lone), 'column')}, so "
                            f"{'it was' if len(lone) == 1 else 'they were'} left out of the comparison: "
                            f"{', '.join(lone)}.")


def _told_apart(others: Sequence[Period]) -> None:
    """Later periods with the same name numbered from the second on ('SX Dec 27 (2)'), so the notes, tabs, counts and
    summary say which is meant."""
    given = {p.name.casefold() for p in others}
    used: Set[str] = set()
    for p in others:
        if p.name.casefold() in used:
            p.name = next(name for name in (f"{p.name} ({n})" for n in range(2, len(others) + 2 + len(given)))
                          if name.casefold() not in used | given)
        used.add(p.name.casefold())


def _same_days(base: Period, others: Sequence[Period], warnings: List[str]) -> List[str]:
    """What to say first of a later CWN with no tab or no day in common with the base's (nothing is compared); warns of
    days only one of the two covers. Platform workings have a tab for each day, so their tabs say it."""
    from .days import label
    look = []
    for p in others:
        if not set(p.model.sheets) & set(base.model.sheets):
            look.append(f"{p.name} has no tab in common with {base.name}, so nothing was compared with it.")
        elif base.model.workings():
            continue
        elif not base.cover & p.cover:
            look.append(f"{p.name} is for {label(p.cover)} and {base.name} for {label(base.cover)}, so nothing was "
                        "compared with it.")
        elif base.cover != p.cover and not base.assumed and not p.assumed:
            only = [f"{a.name} does not cover {label(b.cover - a.cover)}" for a, b in ((base, p), (p, base))
                    if b.cover - a.cover]
            warnings.append(f"{' and '.join(only)}, so {p.name} was compared on {label(base.cover & p.cover)} only.")
    return look


def _no_trains(base: Period, others: Sequence[Period], against: Sequence[Any]) -> List[str]:
    """What to say first when the weeks built from the XML hold no trains on the base CWN's tabs and days."""
    from .days import label
    if any(sm.blocks for model in [*against, *(p.model for p in others)] if model is not None
           for sm in model.sheets.values()):
        return []
    return [f"The Attune XML has no trains at the locations of {base.name} on its days ({label(base.cover)}), so "
            "nothing was compared."]


def _tab_diffs(base: Period, others: List[Period], against: List[object],
               full: List[Dict[str, List[Tuple[Set[int], str, str]]]], count_diagrams: bool,
               warnings: List[str]) -> Dict[str, List[Diff]]:
    """Each base tab's differences from every later period; warns of changes the CWN has no row for."""
    by_tab: Dict[str, List[Diff]] = {}
    not_on: Dict[int, int] = defaultdict(int)
    no_tab: Dict[int, List[str]] = defaultdict(list)    # later CWN -> the base's tabs it does not have
    for key, sm in base.model.sheets.items():
        found: List[Diff] = []
        for n, p in enumerate(others):
            ag = against[n]
            if ag is None:
                if key not in p.model.sheets:           # (it may only have been left out: not 'Does not run')
                    no_tab[n].append(sm.title.strip())
                    continue
                found += compare_tab(sm, p.model.sheets.get(key), base.cover, p.cover, n, count_diagrams,
                                     p.without.get(key, frozenset()))
                continue
            asm = ag.sheets.get(key)          # type: ignore[attr-defined]
            if asm is None:
                continue
            laid, missed = _onto(compare_tab(asm, p.model.sheets.get(key), base.cover, base.cover, n,
                                             count_diagrams, built=True), asm, sm, base.cover)
            found += laid
            not_on[n] += missed
        for n, changes in enumerate(full):
            if against[n] is not None or key in others[n].model.sheets:
                found += _elsewhere(sm, found, changes, n, base.cover)
        by_tab[key] = found
    for n, titles in no_tab.items():
        # (with no tab or no day in common, that is said first: _same_days)
        if len(titles) < len(base.model.sheets) and (base.model.workings() or base.cover & others[n].cover):
            warnings.append(f"{others[n].name} has no {'tab' if len(titles) == 1 else 'tabs'} for {', '.join(titles)}, "
                            "so the trains there were not compared.")
    for n, missed in not_on.items():
        if missed:
            warnings.append(f"{others[n].name}: {plural(missed, 'change')} to trains this CWN has no row for "
                            f"{'was' if missed == 1 else 'were'} left out.")
    return by_tab


def _base_tab_rows(sm, diffs: List[Diff], base: Period, others: List[Period], look: _Look) -> list:
    """A base tab's rows: its trains highlighted and noted and, merged, each period's versions and added trains."""
    layout, highlight, whole_row, detailed = look.layout, look.highlight, look.whole_row, look.detailed
    on_base: Dict[str, List[Diff]] = defaultdict(list)
    for d in diffs:
        if d.base is not None:
            on_base[d.base.key].append(d)
    added = [d for d in diffs if d.kind == "added"]
    rows: list = []
    days_col = sm.cols.get("days")
    place, berths_last = _places(sm)
    theirs = {}
    for n in {d.period for d in added}:
        for blk, (_group, minutes) in _places(others[n].model.sheets[sm.key])[0].items():
            theirs[(n, blk)] = minutes

    def goes(d: Diff) -> Tuple[int, int]:
        return int(berths_last and d.other.is_berth), theirs[(d.period, d.other.key)]
    inserts = sorted(added, key=lambda d: (goes(d), d.period))
    k = 0
    for b in sm.blocks:
        if layout == "merged":
            while k < len(inserts) and goes(inserts[k]) < place[b.key]:
                rows += _added_rows(inserts[k], others, base.cover, highlight, detailed, days_col)
                k += 1
        mine = on_base.get(b.key, [])
        marks, whole = _base_marks([d for d in mine if d.kind in ("changed", "elsewhere")], others, whole_row,
                                   highlight)
        if highlight and not whole and any(d.kind == "gone" for d in mine) and not marks:
            whole = others[min(d.period for d in mine)].colour
        rows += _block_rows(b, marks, _note(mine, others, base.cover, detailed), whole)
        if layout == "merged":
            for d in sorted((d for d in mine if d.kind == "changed"), key=lambda d: d.period):
                colour = others[d.period].colour
                fills = {cell: colour for cell in d.their_cells} if highlight and not whole_row else {}
                rows += _block_rows(d.other, fills, _note([d], others, base.cover, detailed),
                                    colour if highlight and whole_row else None,
                                    _code(d.days, base.cover), days_col)
    if layout == "merged":
        while k < len(inserts):
            rows += _added_rows(inserts[k], others, base.cover, highlight, detailed, days_col)
            k += 1
    return rows


def _period_tabs(w: _Writer, key: str, sm, diffs: List[Diff], base: Period, others: List[Period],
                 look: _Look, after: Dict[int, str]) -> None:
    """Separate layout: beside a base tab, a tab for each later period that differs there."""
    only_changes, highlight, whole_row, detailed = look.only_changes, look.highlight, look.whole_row, look.detailed
    for n, p in enumerate(others):
        mine_p = [d for d in diffs if d.period == n]
        if not mine_p:
            continue
        psm = p.model.sheets.get(key)
        if psm is None:
            continue
        by_other: Dict[str, List[Diff]] = defaultdict(list)
        for d in mine_p:
            if d.other is not None:
                by_other[d.other.key].append(d)
        prow: list = []
        for b in psm.blocks:
            ds = by_other.get(b.key, [])
            if only_changes and not ds:
                continue
            whole = p.colour if highlight and (whole_row or any(d.kind == "added" for d in ds)) and ds \
                else None
            fills = {cell: p.colour for d in ds for cell in d.their_cells} if highlight and not whole \
                else {}
            note = " | ".join(f"{_code(d.days, base.cover) or 'Every day'}: "
                              f"{d.words if detailed else d.short}" for d in ds)
            prow += _block_rows(b, fills, note, whole)
        # (the period's rows are in the base's columns by now, so its headings are the base tab's)
        w.tab(f"{sm.title} {p.name}", sm.title, sm, prow, p.name + (" (changes only)" if only_changes else ""),
              after)


def _summary(base: Period, others: List[Period], counts: Dict[str, Dict[str, int]], layout: str,
             nothing: bool = False) -> str:
    """The run's summary: the periods combined and each later period's counts in words (`nothing`: nothing could be
    compared with any of them)."""
    def none(p: Period) -> str:
        return "no changes" if base.cover & p.cover and not nothing else "nothing compared"

    def said(p: Period, c: dict) -> str:
        return nonzero([(c["changed"], lambda n: "train change" if n == 1 else "train changes"),
                        (c["added"], lambda n: "added train" if n == 1 else "added trains"),
                        (c["gone"], lambda n: "train not running" if n == 1 else "trains not running"),
                        (c["elsewhere"], lambda n: ("train" if n == 1 else "trains")
                         + " changed only where the CWN does not show")], none(p))
    parts = [f"{p.name}: {said(p, c)}" for p, c in zip(others, counts.values())]
    return (f"{base.name} combined with {', '.join(p.name for p in others)} ({layout}). " +
            "; ".join(parts) + ".")


def combine(base_path: str, other_paths: Sequence[str], names: Optional[Sequence[str]] = None,
            layout: str = "merged", only_changes: bool = False, highlight: bool = True, whole_row: bool = False,
            count_diagrams: bool = True, detailed: bool = True, reorder: bool = False,
            colours: Optional[Sequence[str]] = None, out_dir: str = "", name: str = "",
            log: Log = lambda m: None, progress: Callable[[float, str], None] = lambda f, m: None,
            xml_path: str = "", vpt_path: str = "", vpts: Sequence[str] = (), all_changes: bool = False) -> dict:
    """One workbook of the base period's CWN (`base_path`) laid out with each later period's (`other_paths`), or,
    with `xml_path`, with each date-split part of that Attune XML (`vpt_path` its VPT, for the builder's
    activities). names: the periods' names, base first ('' keeps the cover's or the part's dates).
    all_changes: also mark trains that change only where the CWN does not show, from each period's VPT (`vpts`,
    base first) or the XML's parts. Returns {'path', 'summary', 'warnings', 'counts', 'look'}: 'look' is what to
    look at first; no path when nothing could be combined."""
    from rstools.fsutil import output_folder, save_output, unique_stem
    from rstools.naming import output_stem
    _check_choices(layout, base_path, other_paths, xml_path, vpt_path, vpts, all_changes)
    periods = _read_periods(base_path, other_paths, reorder, log, progress)
    base = periods[0]
    warnings: List[str] = []
    try:
        against, full = _later_parts(base, periods, xml_path, vpt_path, vpts, all_changes, log, progress, warnings)
    except PartNotKnown as exc:
        return {"path": "", "summary": "Nothing was combined.", "warnings": [], "counts": {}, "look": [str(exc)]}
    others = _named_others(base, periods, names, colours, xml_path, warnings)
    if xml_path:
        say_first = _no_trains(base, others, against)
    else:
        say_first = _same_days(base, others, warnings)
    after = _own_columns(base, others, layout == "separate" and not only_changes, warnings)
    if not xml_path:
        _say_columns(base, others, warnings)
    progress(0.6, "Comparing the periods...")
    by_tab = _tab_diffs(base, others, against, full, count_diagrams, warnings)
    w = _Writer(base)
    w.copy_cover()
    counts = {p.name: {"changed": 0, "added": 0, "gone": 0, "elsewhere": 0} for p in others}
    trains: Dict[Tuple[int, str], Set[str]] = defaultdict(set)     # (period, kind) -> headcodes
    look = _Look(layout, only_changes, highlight, whole_row, detailed)
    progress(0.75, "Writing...")
    for key, sm in base.model.sheets.items():
        diffs = by_tab[key]
        for d in diffs:                     # each train once, however many tabs show it
            trains[(d.period, d.kind)].add(ident((d.base if d.base is not None else d.other))[1])
        w.tab(sm.title, sm.title, sm, _base_tab_rows(sm, diffs, base, others, look), after=after[key])
        if layout == "separate":
            _period_tabs(w, key, sm, diffs, base, others, look, after[key])
    folder = output_folder(out_dir)
    stem = output_stem(name) or default_stem(base, others)
    out = os.path.join(folder, unique_stem(folder, stem, (".xlsx",)) + ".xlsx")
    progress(0.9, "Saving...")
    save_output(lambda: w.save(out), out, PeriodsError)
    log(f"Saved: {out}")
    progress(1.0, "Done")
    for (n, kind), hcs in trains.items():
        counts[others[n].name][kind] = len(hcs)
    return {"path": out, "warnings": warnings, "counts": counts,
            "summary": _summary(base, others, counts, layout, nothing=bool(xml_path and say_first)),
            "look": say_first}


def _elsewhere(sm, found: List[Diff], changes: Dict[str, List[Tuple[Set[int], str, str]]], period: int,
               cover: Set[int]) -> List[Diff]:
    """A mark on the headcode of each train on this tab that changes on some day only where the CWN does not
    show (the full check found a change; the sheet shows none for that period then)."""
    shown: Dict[str, Set[int]] = defaultdict(set)
    for d in found:
        if d.period == period and d.base is not None:
            shown[(d.base.base_id or "").upper()] |= d.days        # (on either row, where it calls twice)
    from .days import sheet_day
    id_col = sm.cols.get("id", 1)
    tab_on = sheet_day(sm)
    out = []
    for b in sm.blocks:
        if b.is_berth:
            continue
        bd = days_of(b, cover, tab_on)
        for on, words, short in changes.get((b.base_id or "").upper(), []):
            days = (on & bd) - shown[(b.base_id or "").upper()]
            if days and words not in ("Added", "Does not run"):
                out.append(Diff(period, "elsewhere", b, None, days, {(0, id_col)},
                                f"Changed where the CWN does not show: {words}", f"Changed elsewhere: {short}"))
    return out


def read_plan(xml_path: str, vpt_path: str = "") -> Tuple[Any, Any]:
    """(the Attune XML, its VPT's activities or None): PeriodsError when one cannot be read."""
    from rstools.berthing.xmlread import BerthingError, read_xml
    try:
        xml = read_xml(xml_path)
    except BerthingError as exc:
        raise PeriodsError(str(exc)) from exc
    if not vpt_path:
        return xml, None
    from rstools.timetable import vpt as V
    from rstools.timetable.prints import PrintError
    try:
        return xml, V.activities(vpt_path)
    except PrintError as exc:
        raise PeriodsError(str(exc)) from exc


class XmlWeeks:
    """The weeks of an Attune XML as CWNs, made with a TRENT CWN's own names, tabs and route lines and in its columns,
    each part's built once (combining periods, and checking the CWN against the XML: cwn_compare.xmlcheck)."""

    def __init__(self, base: Period, xml_path: str, xml: Any, acts: Any, spans: Sequence[Any], log: Log,
                 progress: Callable[[float, str], None]):
        from . import fromxml as X
        self.base, self.path, self.xml, self.acts, self.spans = base, xml_path, xml, acts, spans
        self.log, self.progress = log, progress
        self.crs = X._crs()
        self.learned = X.learn(base.model, xml, base.titles, self.crs)
        self.done: Dict[Any, Period] = {}

    def week(self, s: Any) -> Period:
        """A part's week built from the XML (built once)."""
        from . import fromxml as X
        if s not in self.done:
            monday = monday_in(s)
            self.log(f"Building {s.label()} (the week of {monday:%d/%m/%Y}) from the XML")
            self.progress(0.3 + 0.3 * len(self.done) / len(self.spans), f"Building {s.label()} from the XML...")
            cover = frozenset(self.base.cover)
            tabs = X.build(self.xml, self.acts, self.learned, monday, cover, self.crs)
            model = X.read_built([t for t in tabs if t.blocks], cover)
            self.done[s] = Period(self.path, s.label(), s.dates(), model, None, set(self.base.cover))
            _line_up(self.base, self.done[s])
        return self.done[s]

    def part(self, log: Log) -> Any:
        """The part the CWN is for (_part_of; PartNotKnown when it cannot be told)."""
        return _part_of(self.base, self.spans, lambda s: self.week(s).model, log)


def _xml_periods(base: Period, xml_path: str, vpt_path: str, all_changes: bool, log: Log,
                 progress: Callable[[float, str], None], warnings: List[str]) -> list:
    """The date-split parts of the XML after the base CWN's: for each, (the part's period: its week built from
    the XML, the base part's week built the same way, its full changes or {})."""
    from rstools.berthing.engine import left_out_rows, shown_parts
    xml, acts = read_plan(xml_path, vpt_path)
    spans, hidden = shown_parts([xml])
    left_out = "; ".join(f"{title}: {dates}" for title, dates in left_out_rows(hidden))
    if len(spans) < 2:
        if left_out:
            raise PeriodsError(f"The Attune XML has no date split to lay onto the CWN. {left_out}.")
        return []
    if left_out:
        lost = any(s.kind in ("crossover", "short") for s in hidden)      # (what they run is in no part shown)
        warnings.append(f"{'' if lost else 'Note: '}{left_out}.")
    if not vpt_path:
        warnings.append("No VPT was given, so where a train reverses, attaches or detaches is not known in the "
                        "weeks built from the XML.")
    weeks = XmlWeeks(base, xml_path, xml, acts, spans, log, progress)
    week, out = weeks.week, []
    first = weeks.part(log)
    later = [s for s in spans if s.start > first.start]
    if not later:
        raise PeriodsError(f"The first period's CWN is for the last part of the Attune XML ({first.dates()}), so "
                           "there is no later part to lay onto it.")
    first_runs = xml_runs([xml], first) if all_changes else {}
    for s in later:
        full = full_changes(first_runs, xml_runs([xml], s), base.cover) if all_changes else {}
        out.append((week(s), week(first).model, full))
    return out


def _added_rows(d: Diff, others: Sequence[Period], cover: Set[int], highlight: bool, detailed: bool,
                days_col: Optional[int]) -> list:
    colour = others[d.period].colour if highlight else None
    return _block_rows(d.other, {}, _note([d], others, cover, detailed), colour, _code(d.days, cover), days_col)


def default_stem(base: Period, others: Sequence[Period]) -> str:
    return f"{base.name} – with {', '.join(p.name for p in others)}"[:120]
