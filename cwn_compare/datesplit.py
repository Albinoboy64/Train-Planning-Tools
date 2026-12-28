"""Split a CWN into its date splits: where the Attune XML's unit diagrams change part way through the timetable,
each location tab that differs gets a tab for each part beside it.

A CWN's rows carry no dates, so each train's units are matched to the XML's diagrams by headcode and diagram
number (rstools.datesplit finds the parts). In a part where a unit's diagram does not run, the diagram that works
the same place in the same train then is put in its place (highlighted); a train no diagram works in that part is
left off that part's tab. A row the XML has nothing for (another day's, or a train not in it) is the same on
every tab. Every tab a part changes, the CWN's own included, is named with its part's dates (or the name the
planner gave it), and its title says when it runs.
"""
from __future__ import annotations

import os
import re
from collections import defaultdict
from dataclasses import dataclass, field, replace
from typing import Callable, Dict, FrozenSet, Iterable, List, Optional, Sequence, Set, Tuple

from rstools import datesplit as DS
from rstools.naming import agree, plural

Log = Callable[[str], None]
_NUM = re.compile(r"\d+[A-Z]?")


class SplitError(Exception):
    """A CWN that cannot be split (shown as it is)."""


@dataclass
class _Unit:
    row: int
    text: str                    # the DIAG cell as shown
    num: str                     # its diagram number, e.g. '175' or '102A'
    letter: str = ""             # a letter the CWN adds to the XML's number ('102A' for diagram 102), kept on a change


@dataclass
class TabPlan:
    """What one part of the timetable changes on one tab: new DIAG text by row, and train blocks left off."""
    diag: Dict[int, str] = field(default_factory=dict)
    drop: List[Tuple[int, int]] = field(default_factory=list)      # (first row, last row) of each train left off
    bare: List[int] = field(default_factory=list)       # DIAG rows no diagram covers then, though the train runs

    def __bool__(self) -> bool:
        return bool(self.diag or self.drop or self.bare)


@dataclass
class Plan:
    spans: List[DS.Span]
    main: Optional[DS.Span]                                          # the part the CWN itself shows
    tabs: Dict[str, Dict[str, TabPlan]]                              # sheet title -> span dates -> its changes
    unmatched: int = 0                                               # unit rows the XML has nothing for
    days: FrozenSet[int] = frozenset()                               # the weekdays of the diagrams its rows match
    hidden: List[DS.Span] = field(default_factory=list)              # short weeks and small splits left out

    def changed(self) -> List[str]:
        return [t for t, parts in self.tabs.items() if any(parts.values())]


def _num(key: str) -> str:
    """A diagram's number without its depot letters: 'BI102A' -> '102A'."""
    m = re.search(r"\d.*$", key or "")
    return m.group(0).upper() if m else ""


def _cell_num(text: str) -> str:
    m = _NUM.search((text or "").upper())
    return m.group(0) if m else ""


def _dated(d) -> DS.Dated:
    return DS.Dated(DS.parse(d.start), DS.parse(d.end), frozenset(d.days), d.key)


def split_causes(xmls, spans, days: Iterable[int] = range(7)) -> str:
    """The run's note on what each part changes against the main part (rstools.splitcause: its cause where it is a
    summer timetable or leaf fall, else what changes) and the area, on the weekdays `days` only (those of the CWN's
    rows: an SO CWN hears only of Saturdays' changes)."""
    from rstools import splitcause as SC
    from rstools.days import DAY_LABELS, weekdays_text
    days = frozenset(days)
    versions = [replace(v, days=v.days & days) for v in SC.from_xml(xmls) if v.days & days]
    found = SC.details(versions, spans, SC.names_for(xmls))
    main = DS.main(spans)
    said = [f"{s.label()}: " + ((c.cause or c.what()) + (f" ({c.area(2)})" if c.area(2) else "") if c.slots
                                else "no change on these days")
            for s in spans if s != main for c in [found.get(s.dates())] if c is not None]
    said_days = weekdays_text(days)
    if said_days[:3] not in DAY_LABELS:                  # ('every day but Sun', 'weekends' in a sentence; 'Sat' stays)
        said_days = said_days[0].lower() + said_days[1:]
    on = "" if len(days) == 7 else f" on the CWN's days ({said_days})"
    return (f"The main part is {main.label()}. What the other parts change{on}: "
            + "; ".join(said) + ".") if said else f"The main part is {main.label()}."


def plan(model, xmls, short_weeks: bool = False, cwn_days: Optional[Iterable[int]] = None) -> Plan:
    """What each part of the timetable changes on each tab of the CWN `model` (cwn_compare.model.parse_workbook),
    from the Attune XML(s) `xmls` (rstools.berthing.xmlread.read_xml). A short week (datesplit.short_weeks) is
    left out, and a small split taken into the part beside it, unless `short_weeks`: `hidden` lists them.
    `cwn_days`: the weekdays the CWN is for (cwn_compare.days.coverage), when it says: a row is matched to the
    diagrams of that number running on those days, where there are any, so a weekday diagram of the same number
    cannot split a Saturday CWN's tab; `days` is then those days."""
    from rstools.berthing.engine import shown_parts
    spans, hidden = shown_parts(xmls, short_weeks)
    if len(spans) < 2:
        return Plan(spans, spans[0] if spans else None, {}, hidden=hidden)
    # (headcode, diagram number) -> its diagrams and the move on that train
    by: Dict[Tuple[str, str], List[tuple]] = defaultdict(list)
    legs: Dict[Tuple[str, str, int, str], List[tuple]] = defaultdict(list)
    trains: Dict[str, List[DS.Dated]] = defaultdict(list)
    for x in xmls:
        for t in x.trains.values():
            trains[t.id.upper()].append(DS.Dated(DS.parse(t.start), DS.parse(t.end), frozenset(t.days), t.key))
        for d in x.diagrams:
            for m in d.moves:
                by[(m.train.upper(), _num(d.key))].append((d, m))
                legs[(m.train.upper(), m.origin, m.dep, m.dest)].append((d, m))
    tabs: Dict[str, Dict[str, TabPlan]] = {}
    unmatched = 0
    days: Set[int] = set()
    on = frozenset(cwn_days) if cwn_days is not None else frozenset()
    for sm in model.sheets.values():
        col = sm.cols.get("diag")
        if not col or not sm.blocks:
            continue
        parts = {s.dates(): TabPlan() for s in spans}
        for b in sm.blocks:
            head = (b.base_id or "").upper()
            units = [_Unit(u.row, u.raw.get("diag", "") or u.diag, _cell_num(u.raw.get("diag", "") or u.diag))
                     for u in b.units if _cell_num(u.raw.get("diag", "") or u.diag)]
            found = [(u, _on_days(_diagrams(by, head, u), on)) for u in units]
            unmatched += sum(1 for _u, f in found if not f)
            known = [(u, f) for u, f in found if f]
            if not known:
                continue
            days.update(day for _u, f in known for d, _m in f for day in d.days)
            for s in spans:
                plan_s = parts[s.dates()]
                runs = [any(DS.runs_in(_dated(d), s) for d, _m in f) for _u, f in known]
                if all(runs):
                    continue
                # (a train the XML does not have, or has without dates, is taken to run)
                train_runs = not trains.get(head) or any(DS.runs_in(t, s) for t in trains[head])
                gone = []
                for (u, f), ok in zip(known, runs):
                    if ok:
                        continue
                    new = _instead(f, s, legs)
                    if new is None:
                        gone.append(u.row)
                    elif new != u.num:
                        plan_s.diag[u.row] = (_NUM.sub(new + u.letter, u.text.upper(), count=1) if u.text
                                              else new + u.letter)
                if len(gone) == len(known) and not train_runs:
                    for u, _f in known:
                        plan_s.diag.pop(u.row, None)
                    plan_s.drop.append((b.start_row, b.end_row))
                else:
                    plan_s.bare += gone
        tabs[sm.title] = parts
    main = DS.main(spans)               # the same main part as every other date-split output
    for parts in tabs.values():
        parts.pop(main.dates(), None)
    return Plan(spans, main, tabs, unmatched, days=on or frozenset(days))


def _on_days(found: List[tuple], on: FrozenSet[int]) -> List[tuple]:
    """The diagrams `found` that run on the weekdays `on`, where there are any; else all of them."""
    return [f for f in found if set(f[0].days) & on] or found if on else found


def _diagrams(by, head: str, u: _Unit) -> list:
    """The diagrams (and moves) of the XML on train `head` with the unit's number: the number as the CWN writes
    it, else without the letter the CWN may add ('102A' is diagram 102 when the XML has no 102A; u.num and
    u.letter are set to say so)."""
    found = by.get((head, u.num), [])
    if not found and u.num[-1:].isalpha():
        found = by.get((head, u.num[:-1]), [])
        if found:
            u.num, u.letter = u.num[:-1], u.num[-1]
    return found


def _instead(found: List[tuple], span: DS.Span, legs) -> Optional[str]:
    """The number of the diagram that, in `span`, works the place in the same train that a unit's diagram works
    outside it (the same leg, the same place in the formation), or None when no diagram works that train then."""
    for d, m in found:
        place = m.coupled.index(d.key) if d.key in m.coupled else 0
        there = [(d2, m2) for d2, m2 in legs.get((m.train.upper(), m.origin, m.dep, m.dest), ())
                 if DS.runs_in(_dated(d2), span) and set(d2.days) & set(d.days)]
        if not there:
            continue
        order: List[str] = next((m2.coupled for _d2, m2 in there if m2.coupled), [])
        if order and place < len(order):
            key = order[place]
        else:
            key = there[0][0].key
        return _num(key)
    return None


# ------------------------------------------------------------------------------------------------ writing
# a tab named in a link or formula: quoted ('St John''s'!, an apostrophe doubled) or bare (BTN!, never the end of
# another name such as XBTN!)
_TAB_REF = re.compile(r"'((?:[^']|'')+)'!|(?<![\w.'\]])([\w.]+)!")


def _title_cell(ws):
    for row in ws.iter_rows(min_row=1, max_row=1):
        for c in row:
            if isinstance(c.value, str) and c.value.strip():
                return c
    return None


def _apply(ws, part: TabPlan, col: int, colour: str, when: str, only_changed: bool = False) -> None:
    """A part's tab: each changed diagram cell given its new text and filled (only_changed: its changed words bold
    in a darker shade of the colour, no fill: rstools.richmark), a unit with no diagram filled with a note, and the
    trains it does not run taken off."""
    from openpyxl.comments import Comment
    from openpyxl.styles import PatternFill
    fill = PatternFill("solid", fgColor="FF" + colour.upper()[-6:])
    for row, text in part.diag.items():
        c = ws.cell(row, col)
        if only_changed:
            from rstools.fsutil import clean_cell
            from rstools.richmark import marked_text
            c.value = marked_text(clean_cell(text), None if c.value is None else str(c.value), colour[-6:], c.font)
        else:
            c.value = text
            c.fill = fill
    for row in part.bare:
        c = ws.cell(row, col)
        c.fill = fill
        c.comment = Comment(f"No unit diagram in the XML works this {when}, though the train runs then.",
                            "Train Planning Tools")
    if part.drop:
        _drop_rows(ws, part.drop)


def _copy_sheet(wb, ws):
    """A copy of tab `ws` with what openpyxl's copy_worksheet leaves behind: frozen headings and the view, print
    titles, print area, page header and footer, page breaks, the filter, protection, data validations and
    conditional formats."""
    import copy
    out = wb.copy_worksheet(ws)
    out.views = copy.deepcopy(ws.views)
    for view in out.views.sheetView:
        view.tabSelected = False
    out._print_rows, out._print_cols = copy.copy(ws._print_rows), copy.copy(ws._print_cols)
    out._print_area = copy.deepcopy(ws._print_area)
    out.HeaderFooter = copy.deepcopy(ws.HeaderFooter)
    out.row_breaks, out.col_breaks = copy.deepcopy(ws.row_breaks), copy.deepcopy(ws.col_breaks)
    out.auto_filter = copy.deepcopy(ws.auto_filter)
    out.protection = copy.copy(ws.protection)
    for dv in ws.data_validations.dataValidation:
        out.add_data_validation(copy.deepcopy(dv))
    for cf in ws.conditional_formatting:
        for rule in cf.rules:
            out.conditional_formatting.add(str(cf.sqref), copy.copy(rule))
    return out


def _drop_rows(ws, ranges: Sequence[Tuple[int, int]]) -> None:
    """Rows taken out of a sheet and those below moved up, in one pass (openpyxl's delete_rows moves every cell
    below for each range): cells, row heights, merged cells, links' cell references, data validations, conditional
    formats and the filter."""
    import bisect
    spans = sorted(ranges)
    starts = [a for a, _b in spans]
    before: List[int] = []                         # rows taken out above each range's first row
    total = 0
    for a, b in spans:
        before.append(total)
        total += b - a + 1

    def new_row(r: int) -> Optional[int]:
        i = bisect.bisect_right(starts, r) - 1
        if i < 0:
            return r
        a, b = spans[i]
        if r <= b:
            return None
        return r - before[i] - (b - a + 1)
    cells = {}
    for (r, col), c in ws._cells.items():
        to = new_row(r)
        if to is None:
            continue
        c.row = to
        cells[(to, col)] = c
        if c.hyperlink is not None:
            c.hyperlink.ref = c.coordinate
    ws._cells = cells
    dims = {}
    for r, dim in list(ws.row_dimensions.items()):
        to = new_row(r)
        if to is not None:
            dim.index = to
            dims[to] = dim
    ws.row_dimensions.clear()
    ws.row_dimensions.update(dims)
    for rng in list(ws.merged_cells.ranges):
        top, bottom = new_row(rng.min_row), new_row(rng.max_row)
        if top is None or bottom is None or bottom - top != rng.max_row - rng.min_row:
            ws.merged_cells.remove(rng)
        elif top != rng.min_row:
            rng.shift(0, top - rng.min_row)
    from openpyxl.worksheet.cell_range import MultiCellRange
    from .sheetrows import _moved, move_ranges
    move_ranges(ws, new_row)
    if ws.auto_filter.ref:
        kept = _moved(MultiCellRange(ws.auto_filter.ref), new_row)
        ws.auto_filter.ref = kept[0] if kept else None


def split_cwn(path: str, xml_paths: Sequence[str], out_dir: str = "", name: str = "", colour: str = "FFFF00",
              names: Optional[Dict[str, str]] = None, log: Log = lambda m: None,
              progress: Callable[[float, str], None] = lambda f, m: None, short_weeks: bool = False,
              separate: bool = False, calendar: bool = False, only_changed: bool = False) -> dict:
    """A copy of the CWN at `path` with every location tab a date split changes given a tab for each part beside
    it. `names`: the planner's names for parts (a part's dates -> name). A short week is left out unless
    `short_weeks`. separate: a copy of the CWN for each part instead (short weeks only with `short_weeks`), each
    changed tab as that part runs it. Returns {'path' ('' when the timetable has no date splits or none changes a
    tab; the first file when separate), 'paths' (every file saved), 'summary', 'warnings', 'notes' (each part's
    likely cause), 'spans'}. calendar: a Calendar tab at the end of each copy, every date in its part's colour
    (4.37.31). only_changed: a changed diagram cell's changed words bold in a darker shade of `colour`, with no
    fill (4.37.31)."""
    from rstools.berthing.xmlread import BerthingError, read_xml
    from rstools.fsutil import output_folder, save_output, unique_stem
    from rstools.naming import output_stem
    from rstools.xlsave import save_workbook
    from .loader import LoadError, load_any
    from .model import parse_workbook
    if not path or not os.path.isfile(path):
        from rstools.fsutil import no_file
        raise SplitError(no_file(path))
    if not xml_paths:
        raise SplitError("Choose the Attune XML the CWN was made from: its diagrams give the date splits.")
    for xp in xml_paths:
        if not os.path.isfile(xp):
            from rstools.fsutil import no_file
            raise SplitError(no_file(xp))
    progress(0.05, "Reading the timetable...")
    try:
        xmls = []
        for i, xp in enumerate(xml_paths):
            log(f"Reading {os.path.basename(xp)}")
            xmls.append(read_xml(xp, i))
    except BerthingError as exc:
        raise SplitError(str(exc)) from exc
    log(f"Reading {os.path.basename(path)}")
    progress(0.2, "Reading the CWN...")
    try:
        wb = load_any(path, progress=lambda f: progress(0.2 + 0.4 * f, "Reading the CWN..."))
    except LoadError as exc:
        raise SplitError(str(exc)) from exc
    model = parse_workbook(wb)
    if not model.sheets:
        raise SplitError(f"No CWN location tabs (with an ID / TIME heading row) were found in "
                         f"{os.path.basename(path)}.")
    _unlink_rows(wb, model)
    progress(0.6, "Matching trains to the diagrams...")
    from .days import coverage
    cover, assumed = coverage(model, path)
    p = plan(model, xmls, short_weeks, None if assumed else cover)
    warnings: List[str] = []
    from rstools.berthing.engine import short_weeks_note, split_flags
    if p.hidden:
        warnings.append(short_weeks_note(p.hidden, p.spans))
    warnings += split_flags(xmls, p.spans)
    if len(p.spans) < 2 or p.main is None:
        return {"path": "", "summary": "The XML has no date splits: its diagrams are the same on every date, so "
                "the CWN needs no splitting and no copy was saved.", "warnings": warnings, "spans": p.spans}
    spans = DS.name_all(p.spans, names or {})
    main = next(s for s in spans if s.dates() == p.main.dates())
    changed = p.changed()
    if p.unmatched:
        warnings.append(f"{plural(p.unmatched, 'unit row')} could not be matched to a diagram in the XML (another "
                        f"day's, or a train it does not have), so {agree(p.unmatched, 'it is', 'they are')} the "
                        "same on every tab. Use an XML covering every day of the CWN.")
    notes = [split_causes(xmls, spans, p.days or range(7))]
    if not changed:
        return {"path": "", "summary": f"The XML has date splits ({', '.join(s.dates() for s in spans)}), but no "
                "tab of the CWN differs between them, so no copy was saved.", "warnings": warnings, "spans": spans,
                "notes": notes}
    if separate:
        return dict(_each_part(path, wb, model, p, spans, main, changed, out_dir, name, colour, log, progress,
                               calendar, only_changed, warnings), notes=notes)
    taken = list(wb.sheetnames)
    bare = 0
    for n, title in enumerate(changed):
        progress(0.65 + 0.25 * n / len(changed), f"Splitting {title}...")
        ws = wb[title]
        col = model.sheets[next(k for k, sm in model.sheets.items() if sm.title == title)].cols["diag"]
        head = _title_cell(ws)
        base = str(head.value) if head is not None else title
        at = wb.sheetnames.index(title)
        on_tab = p.tabs[title]
        groups = DS.grouped(main, spans, lambda s: _plan_key(on_tab.get(s.dates())))  # noqa: B023
        placed = 0
        for group in groups[1:]:
            part = p.tabs[title][group[0].dates()]
            placed += 1
            copy = _copy_sheet(wb, ws)
            copy.title = DS.tab_name(title, group[0], taken)
            taken.append(copy.title)
            copy.sheet_properties.tabColor = ws.sheet_properties.tabColor
            _apply(copy, part, col, colour, _when(group), only_changed)
            c = _title_cell(copy)
            if c is not None:
                c.value = f"{base} – {DS.parts_words(group)}"
            wb.move_sheet(copy, at + placed - (len(wb.sheetnames) - 1))
            bare += len(part.bare)
            log(f"{title}: {DS.parts_words(group)} tab added ({plural(len(part.diag), 'diagram')} changed, "
                f"{plural(len(part.drop), 'train')} not run"
                + (f", {plural(len(part.bare), 'unit')} with no diagram" if part.bare else "") + ")")
        if head is not None:
            head.value = f"{base} – {DS.parts_words(groups[0])}"
    if bare:
        warnings.append(f"{plural(bare, 'unit')} on the other parts' tabs {agree(bare, 'has', 'have')} no diagram in "
                        "the XML, though the train runs then: the diagram cell is highlighted with a note. Check the "
                        "XML has every diagram for those dates.")
    folder = output_folder(out_dir)
    stem = output_stem(name) or default_stem(path)
    out = os.path.join(folder, unique_stem(folder, stem, (".xlsx",)) + ".xlsx")
    progress(0.9, "Saving...")
    if calendar:
        from rstools.berthing import splitother
        splitother.add_calendar(wb, spans)
    save_output(lambda: save_workbook(wb, out, trim="data", quick=True), out, SplitError)
    log(f"Saved: {out}")
    progress(1.0, "Done")
    return {"path": out, "paths": [out], "spans": spans, "warnings": warnings, "notes": notes,
            "summary": f"Date splits: {', '.join(s.label() for s in spans)}. {plural(len(changed), 'tab')} "
                       f"{agree(len(changed), 'is', 'are')} not the same in every part. Each keeps its own tab for the "
                       "base timetable and has another beside it for every different version, with the changed "
                       "diagrams highlighted."}


def _plan_key(part: Optional[TabPlan]):
    """How a part changes a tab, to group parts that change it alike; None when it does not change it."""
    if not part:
        return None
    return (tuple(sorted(part.diag.items())), tuple(part.drop), tuple(part.bare))


def _when(group: Sequence[DS.Span]) -> str:
    """A part (or parts) in a note: 'Autumn', 'from 16/09/27 to 11/12/27', or 'in A and B' for several."""
    if len(group) > 1:
        return f"in {DS.parts_words(group)}"
    s = group[0]
    return s.label() if s.name else f"from {s.dates()}"


def _unlink_rows(wb, model) -> None:
    """The trains' rows carry no link to another tab: copied to every part's tabs, 650,000 of them made the file slow
    to open (the owner's choice, 23 Dec 2026). The Cover's links to the tabs, and any above a tab's rows, stay."""
    from .writer import remove_hyperlinks
    first = {sm.title: min((b.start_row for b in sm.blocks), default=sm.header_row + 1) for sm in model.sheets.values()}
    remove_hyperlinks(wb, lambda title, row, col: title in first and row >= first[title])


def _each_part(path, wb, model, p: Plan, spans, main, changed, out_dir, name, colour, log, progress,
               calendar: bool, only_changed: bool, warnings: List[str]) -> dict:
    """split_cwn's separate files: a copy of the CWN for each part, each changed tab as the part runs it."""
    from rstools.fsutil import output_folder, save_output, unique_stem
    from rstools.naming import output_stem
    from rstools.xlsave import save_workbook
    from .loader import LoadError, load_any
    folder = output_folder(out_dir)
    stem = output_stem(name) or default_stem(path)
    outs: List[str] = []
    bare = 0
    groups = DS.grouped(main, spans, lambda s: (tuple(_plan_key(p.tabs[t].get(s.dates())) for t in changed)
                                                if any(p.tabs[t].get(s.dates()) for t in changed) else None))
    for k, group in enumerate(groups):
        s = group[0]
        progress(0.65 + 0.3 * k / len(groups), f"Saving the {s.label()} copy...")
        try:
            book = wb if k == 0 else load_any(path)
            if k:
                _unlink_rows(book, model)
        except LoadError as exc:
            raise SplitError(str(exc)) from exc
        for title in changed:
            ws = book[title]
            col = model.sheets[next(key for key, sm in model.sheets.items() if sm.title == title)].cols["diag"]
            head = _title_cell(ws)
            base = str(head.value) if head is not None else title
            part = p.tabs[title].get(s.dates())
            if k and part:
                _apply(ws, part, col, colour, _when(group), only_changed)
                bare += len(part.bare)
            if head is not None:
                head.value = f"{base} – {DS.parts_words(group)}"
        out = os.path.join(folder, unique_stem(folder, f"{stem} – {s.name or s.tab()}", (".xlsx",)) + ".xlsx")
        if calendar:
            from rstools.berthing import splitother
            splitother.add_calendar(book, spans)
        save_output(lambda b=book, o=out: save_workbook(b, o, trim="data", quick=True), out, SplitError)
        log(f"Saved: {out}")
        outs.append(out)
    if bare:
        warnings.append(f"{plural(bare, 'unit')} in the other parts' copies {agree(bare, 'has', 'have')} no diagram "
                        "in the XML, though the train runs then: the diagram cell is highlighted with a note. Check "
                        "the XML has every diagram for those dates.")
    progress(1.0, "Done")
    return {"path": outs[0], "paths": outs, "spans": spans, "warnings": warnings,
            "summary": f"Date splits: {', '.join(s.label() for s in spans)}. "
                       f"{plural(len(outs), 'copy', 'copies')} of the CWN saved, one for the base timetable "
                       "and one for each different version. "
                       f"{plural(len(changed), 'tab')} {agree(len(changed), 'is', 'are')} not the same in every "
                       "part; the changed diagrams are highlighted."}


def default_stem(path: str) -> str:
    return f"{os.path.splitext(os.path.basename(path or '[CWN]'))[0]} – date splits"

