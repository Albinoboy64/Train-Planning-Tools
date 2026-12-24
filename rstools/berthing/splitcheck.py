"""Check the date splits: a report of the parts of an Attune XML's timetable (or LTP and STP XMLs) where the
diagrams change (rstools.datesplit), to see them before making a chart, list or CWN from it.

The Parts tab has a row per part: its dates, how long it runs and its kind (the main part, the one most of the
diagrams run in; a crossover week at the start or end of the export; a short week in the middle; a small split,
which a run takes into the part beside it; or another part), then what it changes against the main part and
against the part before, side by side: the diagrams, weekdays, cause (a summer timetable or leaf fall only) and
the area it touches (rstools.splitcause). A staggered change (one that starts on different weekdays) is folded
into the part it belongs to, as a run does, unless `show_staggers`. Then what needs checking (timetable periods
that overlap, parts that change only one or two diagrams, diagrams with no version in a part), how the diagrams run
across the parts (their patterns) and every diagram that changes, with what it does in each part."""
from __future__ import annotations

import dataclasses
import os
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence

from rstools import made, naming
from rstools.naming import plural

from . import engine
from .xmlread import read_xml

Log = Callable[[str], None]
FEW = 2                     # a part that changes this many diagrams or fewer is flagged: a one-off, or a mistake?
KINDS = engine.PART_KINDS
PART_HEADERS = ["From", "To", "Days", "Kind", "A run",
                "Diagrams", "With no version in it", "Weekdays", "Cause", "What changes", "Area",
                "Diagrams", "Diagram-days", "Weekdays", "Cause", "What changes", "Area",
                "Operators", "Service groups"]
PART_WIDTHS = [11, 11, 7, 16, 18, 10, 12, 12, 18, 34, 24, 10, 12, 12, 18, 34, 24, 14, 24]     # (one A3 page wide)
MAIN_COLS, BEFORE_COLS = (6, 11), (12, 17)          # the two groups of columns, 1-based, without a Part column
# The tabs a report may add (none unless chosen; cwn_compare.stock_state.SPLIT_TABS names them in the window)
TABS = ("trains", "crew", "stations", "stock", "calendar", "groups")
FILLS = {"main": "E2EFDA", "crossover": "FCE4D6", "short": "FFF2CC", "stagger": "DDEBF7", "small": "EDEDED"}
RUN = {"crossover": "Leaves it out", "short": "Leaves it out", "stagger": "Takes it into its period",
       "small": "Takes it into the part beside it", "": "Shows it"}


def default_name(timetable: str = "") -> str:
    """The report's name when none is typed: 'Date splits December 2026'."""
    return f"Date splits {timetable or naming.today()}"


def flags(xmls, spans, info: Optional[dict] = None) -> List[str]:
    """What needs checking in the date splits `spans` (every part, short weeks included): periods that overlap,
    temporary changes, parts changing very few diagrams and diagrams with no version in a part."""
    out = engine.split_flags(xmls, spans)
    info = info if info is not None else engine.split_details(xmls, spans)
    for s in spans:
        i = info.get(s.dates())
        if i is None or i.main:
            continue
        if 0 < i.diagrams <= FEW:
            out.append(f"{s.label()}: only {plural(i.diagrams, 'diagram')} "
                       f"{naming.agree(i.diagrams, 'differs', 'differ')} from the main part. Check it is meant, and "
                       "not a version left with the wrong dates.")
        if i.missing:
            out.append(f"{s.label()}: {plural(i.missing, 'diagram')} of the main part "
                       f"{naming.agree(i.missing, 'has', 'have')} no version in these dates. Check "
                       f"{naming.agree(i.missing, 'it is', 'they are')} meant to stop running then.")
    return out


def diagram_rows(xmls, spans) -> List[list]:
    """Every diagram that differs between the parts: its key, operator, unit type and, for each part, 'Main part',
    'Same', 'Changed' or 'Not running'."""
    from rstools import datesplit as DS
    main = DS.main(spans)
    vs = {s.dates(): engine.versions(s, xmls) for s in spans}
    base = vs[main.dates()]
    keys = set()
    for s in spans:
        days = s.shown().weekdays() & main.shown().weekdays()
        keys |= engine._changed(engine._on_days(base, days), engine._on_days(vs[s.dates()], days))
    rows = []
    for k in sorted(keys, key=lambda k: (engine.key_operator(k), k)):
        some = next((d for s in spans for d in vs[s.dates()].get(k, [])), None)
        cells = [k, engine.key_operator(k), some.fleet if some is not None else ""]
        for s in spans:
            here = vs[s.dates()]
            days = s.shown().weekdays() & main.shown().weekdays()        # (a short part lacks some weekdays)
            cells.append("Not running" if k not in here else "Main part" if s == main
                         else "Changed" if engine._changed(engine._on_days({k: base.get(k, [])}, days),
                                                           engine._on_days({k: here[k]}, days)) else "Same")
        rows.append(cells)
    return rows


def only_operators(x, operators: Sequence[str]):
    """An XML's diagrams of `operators` only (engine.key_operator), and the trains they work; all when none."""
    if not operators:
        return x
    kept = [d for d in x.diagrams if engine.key_operator(d.key) in operators]
    keys = {m.key for d in kept for m in d.moves}
    return dataclasses.replace(x, diagrams=kept, trains={k: t for k, t in x.trains.items() if k in keys})


def train_rows(parts) -> List[list]:
    """The Train changes tab's rows: each train that changes in each part other than the main one
    (rstools.trainchange.part_rows, through splitcrew.Parts)."""
    from rstools.days import weekdays_text
    rows = []
    for s in parts.spans:
        if s == parts.main:
            continue
        for r in sorted(parts.rows(s), key=lambda r: (r.headcode, r.dep, r.days)):
            rows.append([s.label(), r.headcode, weekdays_text(r.days), r.origin, r.dest, r.dep, r.what, r.detail])
    return rows


@dataclass
class Survey:
    """The date splits of an XML (or LTP and STP XMLs), as the report and Side by side show them."""
    xmls: list
    spans: list                 # every part, named (short weeks included)
    info: dict                  # part's dates -> engine.SplitInfo (empty with no date splits)
    found: List[str]            # what needs checking (flags)
    main: Any                   # the main part (None for an empty XML)
    shown: list                 # the parts a run shows
    hidden: list                # the parts a run leaves out or takes in, each with its kind

    def kind(self, span) -> str:
        """'main', 'crossover', 'short', 'stagger', 'small' or '' (another part)."""
        si = self.info.get(span.dates())
        if (si is not None and si.main) or len(self.spans) == 1:
            return "main"
        hid = {s.dates(): s.kind for s in self.hidden}
        return hid.get(span.dates(), "") or (si.kind if si is not None else "")


def survey(xml_paths: Sequence[str], names: Optional[Dict[str, str]] = None, log: Log = lambda m: None,
           progress: Callable[[float, str], None] = lambda f, m: None, show_staggers: bool = False,
           operators: Sequence[str] = ()) -> Survey:
    """Read the XMLs and find their date splits: what the report and Side by side's task both show. A staggered
    change is folded into the part it belongs to (datesplit.without_staggers, as a run does), which then shows
    its overall dates, unless `show_staggers`. `operators`: only their diagrams (by depot, SNGX, TLGN or Other;
    none: all), and the trains they work."""
    from rstools import datesplit as DS
    engine._check_paths(list(xml_paths), "Attune XML")
    xmls = []
    for n, p in enumerate(xml_paths):
        log(f"Reading {os.path.basename(p)}")
        xmls.append(only_operators(read_xml(p, n), operators))
    if not any(x.diagrams for x in xmls):
        raise engine.BerthingError(f"The XML has no unit diagrams of {', '.join(operators)}. Choose other operators.")
    progress(0.4, "Finding the date splits...")
    items = engine._items(xmls)
    parts, _folded = DS.without_staggers(engine.date_spans(xmls), items, show_staggers)
    spans = DS.name_all(DS.with_main(parts, items), names or {})
    info = engine.split_details(xmls, spans, engine.part_kinds(xmls)) if len(spans) > 1 else {}
    found = flags(xmls, spans, info) if len(spans) > 1 else []
    shown, hidden = engine.shown_parts(xmls)
    return Survey(xmls, spans, info, found, DS.main(spans) if spans else None,
                  DS.name_all(shown, names or {}), hidden)


def check(xml_paths: Sequence[str], out_dir: str = "", name: str = "", names: Optional[Dict[str, str]] = None,
          log: Log = lambda m: None, progress: Callable[[float, str], None] = lambda f, m: None,
          show_staggers: bool = False, operators: Sequence[str] = (), tabs: Sequence[str] = (),
          put_away: bool = False) -> engine.Result:
    """The date splits report of an XML (or LTP and STP XMLs); `names`: the planner's names for parts;
    `show_staggers`: a staggered change as a part of its own (as before 4.37.28); `operators`: only their
    diagrams (none: all); `tabs`: the tabs added to it (TABS), none by default; `put_away`: on the Crew turns
    tab, the turns that detach, berth, dispose of or immobilise a train too."""
    from rstools import splitcause as SC
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    got = survey(xml_paths, names, log, progress, show_staggers, operators)
    xmls, spans, info, found, main, hidden = got.xmls, got.spans, got.info, got.found, got.main, got.hidden
    kind_of = {s.dates(): s.kind for s in hidden}
    versions = SC.from_xml(xmls)
    name_of = SC.names_for(xmls)
    progress(0.7, "Writing the report...")
    wb = new_workbook()
    about = [["Made from", ", ".join(os.path.basename(p) for p in xml_paths)],
             ["Made", made.text()]]
    if operators:
        about.append(["Operators", ", ".join(operators) + " only"])
    about.append(["Date splits", str(len(spans)) if len(spans) > 1 else "None: the diagrams are the same throughout"])
    if len(spans) < 2 and _comparing(tabs):
        about.append(["Tabs left out", f"{_comparing(tabs)}: the timetable has no date splits"])
    if main is not None and len(spans) > 1:
        about.append(["Main part", f"{main.label()} ({main.dates()})" if main.name else main.dates()])
        about.append(["A run shows", ", ".join(s.label() for s in got.shown)])
        about += engine.left_out_rows(hidden)
    about += [["To check", f] for f in found] or ([["To check", "Nothing"]] if len(spans) > 1 else [])
    add_sheet(wb, "Summary", ["Item", "Detail"], about, [34, 110], heading="Date splits",
              note="The parts of the timetable where the diagrams change. A chart, next-day list or CWN split shows "
                   "the main part, or each part with Split tabs by date; short weeks are left out, and staggered "
                   "changes and small splits taken in, unless shown.")
    before = {s.dates(): c for s, c in SC.steps(versions, spans, name_of)} if len(spans) > 1 else {}
    named = any(s.name for s in spans)
    rows: List[list] = []
    fills: Dict[int, str] = {}
    for s in spans:
        si = info.get(s.dates())
        kind = got.kind(s)
        if kind:
            fills[len(rows)] = FILLS.get(kind, "")
        o = si if si is not None and not si.main else None
        c = before.get(s.dates())
        rows.append(([s.name] if named else [])
                    + [s.start, s.end, (s.end - s.start).days + 1, KINDS[kind],
                       "Shows it" if kind == "main" else RUN.get(kind_of.get(s.dates(), ""), "Shows it"),
                       o.diagrams if o else None, o.missing if o else None, o.days if o else "",
                       o.cause if o else "", o.changes if o else "", o.area if o else "",
                       c.diagrams if c else None, c.slots if c else None, c.days_text() if c else "",
                       c.cause if c else "", c.what() if c else "", c.area() if c else "",
                       ", ".join(si.operators) if si is not None else "",
                       ", ".join(si.groups) if si is not None else ""])
    lead = 1 if named else 0
    add_sheet(wb, "Parts", (["Part"] if named else []) + PART_HEADERS, rows, ([24] if named else []) + PART_WIDTHS,
              formats={1 + lead: "dd/mm/yyyy", 2 + lead: "dd/mm/yyyy"},
              fills={k: v for k, v in fills.items() if v}, heading="The parts of the timetable",
              groups=[("Against the main part", MAIN_COLS[0] + lead, MAIN_COLS[1] + lead),
                      ("Against the part before", BEFORE_COLS[0] + lead, BEFORE_COLS[1] + lead)],
              note="Green: the main part. Orange: a crossover week. Yellow: a short week in the middle. Blue: a "
                   "staggered change (a change starting on different weekdays), shown only when asked for: "
                   "otherwise it is part of the part it belongs to, as in a chart. Grey: a small split. Each part "
                   "is compared with the main part and with the part before, on the weekdays both have, counted "
                   "in diagrams, diagram-days (a diagram on one weekday) and trains (headcodes). The cause is "
                   "given only for a summer timetable or leaf fall.")
    from . import splitcrew
    parts = splitcrew.Parts(xmls, spans, main, name_of)
    if "trains" in tabs and len(spans) > 1:
        progress(0.8, "Comparing the trains...")
        add_sheet(wb, "Train changes", ["Part", "Train", "Days", "From", "To", "Departs", "What changed", "Detail"],
                  train_rows(parts), [24, 9, 14, 26, 26, 9, 28, 80],
                  heading="The trains that change in each part",
                  note="Each train (headcode) that runs differently in a part from the main part, on the weekdays "
                       "both have, as the unit diagrams work it: added, removed, renumbered (the same journey and "
                       "times under another headcode), retimed (from its first call, and the most at any call), "
                       "rerouted, turned short or running further, its platforms, the places it calls at, its "
                       "formation (units) and its unit type.")
    pats = SC.patterns(versions, spans) if len(spans) > 1 else []
    add_sheet(wb, "Patterns", ["Diagram-days", "Diagrams", "Weekdays"] + [s.name or s.dates() for s in spans],
              [[n, k, days] + p.split(" ") for p, n, k, days in pats], [12, 10, 14] + [14] * len(spans),
              heading="How the diagrams run across the parts",
              note="Each row is a pattern that diagram-days (a diagram on one weekday) follow: A is the version a "
                   "diagram-day runs first, B the next different one and so on; – where it does not run, and "
                   "blank where the part has no such weekday. 'A B B A' is a change that goes back, as a summer "
                   "timetable does.")
    changed = diagram_rows(xmls, spans) if len(spans) > 1 else []
    add_sheet(wb, "Diagrams", ["Diagram", "Operator", "Unit type"] + [s.name or s.dates() for s in spans],
              changed, [10, 10, 10] + [16] * len(spans), heading="The diagrams that change",
              note="What each diagram does in each part: the same as in the main part, changed, or not running.")
    crew = splitcrew.load_crew() if "crew" in tabs else None
    if crew is not None:
        crew.put_away = put_away
    if crew is not None and len(spans) > 1:
        progress(0.85, "Working out the crew tabs...")
        for title, heads, rows_, widths, heading, note in splitcrew.sheets(parts, crew):
            add_sheet(wb, title, heads, rows_, widths, heading=heading, note=note)
        wb["Summary"].append(["Crew prints", splitcrew.summary(crew)])
    if crew is not None and spans:              # (none when the XML gives no dates)
        (title, heads, rows_, widths, heading, note), said = splitcrew.split_sheet(
            crew, spans[0].start.isoformat(), spans[-1].end.isoformat())
        add_sheet(wb, title, heads, rows_, widths, heading=heading, note=note)
        wb["Summary"].append(["Crew turn splits", said])
    if len(spans) > 1 and set(tabs) & {"stations", "stock", "groups", "calendar"}:
        from rstools import datesplit as DS

        from . import splitother
        progress(0.9, "Working out the other tabs...")
        for title, heads, rows_, widths, heading, note in splitother.sheets(parts, tabs):
            add_sheet(wb, title, heads, rows_, widths, heading=heading, note=note)
        if "calendar" in tabs:
            splitother.calendar(wb, spans, main, spans[0].start, spans[-1].end,
                                DS.colours_for(spans, DS.load_colours()))
    stem = name or default_name(engine._timetable(xmls))
    path = engine._out(out_dir, stem, stem)
    engine._save(lambda: save(wb, path, "Date splits"), path)
    log(f"Saved: {path}")
    progress(1.0, "Done")
    if len(spans) < 2:
        summary = "The XML has no date splits: its diagrams are the same throughout."
    else:
        summary = (f"{plural(len(spans), 'date split')}: {', '.join(s.label() for s in spans)}; "
                   f"{plural(len(changed), 'diagram')} {naming.agree(len(changed), 'changes', 'change')}"
                   + (f"; {plural(len(found), 'thing')} to check." if found else "."))
    return engine.Result(path, "", summary, found, look=_nothing_to_compare(tabs) if len(spans) < 2 else [])


def _comparing(tabs: Sequence[str]) -> str:
    """The chosen tabs that compare parts, so are left out of a report with one part: 'Calendar and Service groups',
    '' for none (the crew's Crew turn splits tab needs no split)."""
    from cwn_compare.stock_state import SPLIT_TABS
    asked = [SPLIT_TABS[k] for k in SPLIT_TABS if k in tabs and k != "crew"]
    return ", ".join(asked[:-1]) + " and " + asked[-1] if len(asked) > 1 else "".join(asked)


def _nothing_to_compare(tabs: Sequence[str]) -> List[str]:
    """What a run with one part says of them in the window."""
    said = _comparing(tabs)
    return [f"The XML has no date splits, so there is nothing to show on {said}."] if said else []
