"""Check the date splits: a report of the parts of an Attune XML's timetable (or LTP and STP XMLs) where the
diagrams change (rstools.datesplit), to see them before making a chart, list or CWN from it.

Each part with its dates, how long it runs, its kind (the main part, the one most of the diagrams run in; a
crossover week at the start or end of the export; a short week in the middle; a staggered change or a small split,
which a run takes into the part beside it; or another part), what it changes from the main part, its likely cause
and the area it touches (rstools.splitcause). Then each change from the part before, what needs checking
(timetable periods that overlap, temporary changes that go back as they were, parts that change only one or two
diagrams, diagrams with no version in a part), how the diagrams run across the parts (their patterns) and every
diagram that changes, with what it does in each part."""
from __future__ import annotations

import datetime
import os
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence

from rstools import naming
from rstools.naming import plural

from . import engine
from .xmlread import read_xml

Log = Callable[[str], None]
FEW = 2                     # a part that changes this many diagrams or fewer is flagged: a one-off, or a mistake?
KINDS = engine.PART_KINDS
PART_HEADERS = ["Date split", "From", "To", "Days", "Kind", "Diagrams that differ from the main part",
                "With no version in it", "Likely cause", "What changes", "Weekdays", "Area", "Operators",
                "Service groups"]
PART_WIDTHS = [26, 11, 11, 7, 16, 18, 16, 34, 70, 12, 60, 14, 40]
FILLS = {"main": "E2EFDA", "crossover": "FCE4D6", "short": "FFF2CC", "stagger": "DDEBF7", "small": "EDEDED"}
CHANGE_HEADERS = ["From", "To", "Days", "Weekdays", "Diagrams", "Diagram-days", "Likely cause", "What changes",
                  "Area", "A run"]
CHANGE_WIDTHS = [11, 11, 7, 12, 10, 12, 40, 80, 60, 34]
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
           progress: Callable[[float, str], None] = lambda f, m: None) -> Survey:
    """Read the XMLs and find their date splits: what the report and Side by side's task both show."""
    from rstools import datesplit as DS
    engine._check_paths(list(xml_paths), "Attune XML")
    xmls = []
    for n, p in enumerate(xml_paths):
        log(f"Reading {os.path.basename(p)}")
        xmls.append(read_xml(p, n))
    progress(0.4, "Finding the date splits...")
    spans = DS.name_all(DS.with_main(engine.date_spans(xmls), engine._items(xmls)), names or {})
    info = engine.split_details(xmls, spans, engine.part_kinds(xmls)) if len(spans) > 1 else {}
    found = flags(xmls, spans, info) if len(spans) > 1 else []
    shown, hidden = engine.shown_parts(xmls)
    return Survey(xmls, spans, info, found, DS.main(spans) if spans else None,
                  DS.name_all(shown, names or {}), hidden)


def check(xml_paths: Sequence[str], out_dir: str = "", name: str = "", names: Optional[Dict[str, str]] = None,
          log: Log = lambda m: None, progress: Callable[[float, str], None] = lambda f, m: None) -> engine.Result:
    """The date splits report of an XML (or LTP and STP XMLs); `names`: the planner's names for parts."""
    from rstools import splitcause as SC
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    got = survey(xml_paths, names, log, progress)
    xmls, spans, info, found, main, hidden = got.xmls, got.spans, got.info, got.found, got.main, got.hidden
    kind_of = {s.dates(): s.kind for s in hidden}
    versions = SC.from_xml(xmls)
    name_of = SC.names_for(xmls)
    progress(0.7, "Writing the report...")
    wb = new_workbook()
    about = [["Made from", ", ".join(os.path.basename(p) for p in xml_paths)],
             ["Made", f"{datetime.datetime.now():%d/%m/%Y %H:%M}"],
             ["Date splits", str(len(spans)) if len(spans) > 1 else "None: the diagrams are the same throughout"]]
    if main is not None and len(spans) > 1:
        about.append(["Main part", f"{main.label()} ({main.dates()})" if main.name else main.dates()])
        about.append(["A run shows", ", ".join(s.label() for s in got.shown)])
        about += engine.left_out_rows(hidden)
    about += [["To check", f] for f in found] or ([["To check", "Nothing"]] if len(spans) > 1 else [])
    add_sheet(wb, "Summary", ["Item", "Detail"], about, [34, 110], heading="Date splits",
              note="The parts of the timetable where the diagrams change. A chart, next-day list or CWN split shows "
                   "the main part, or each part with Split tabs by date; short weeks are left out, and staggered "
                   "changes and small splits taken in, unless shown.")
    rows: List[list] = []
    fills: Dict[int, str] = {}
    for s in spans:
        si = info.get(s.dates())
        kind = got.kind(s)
        if kind:
            fills[len(rows)] = FILLS.get(kind, "")
        o = si if si is not None and not si.main else None
        rows.append([s.name or s.dates(), s.start, s.end, (s.end - s.start).days + 1, KINDS[kind],
                     o.diagrams if o else None, o.missing if o else None,
                     o.cause if o else "", o.changes if o else "", o.days if o else "", o.area if o else "",
                     ", ".join(si.operators) if si is not None else "", ", ".join(si.groups) if si is not None else ""])
    add_sheet(wb, "Parts", PART_HEADERS, rows, PART_WIDTHS, formats={2: "dd/mm/yyyy", 3: "dd/mm/yyyy"},
              fills={k: v for k, v in fills.items() if v}, heading="The parts of the timetable",
              note="Green: the main part. Orange: a crossover week. Yellow: a short week in the middle. Blue: a "
                   "staggered change (a change starting on different weekdays). Grey: a small split. Each is "
                   "compared with the main part; the likely cause is a guess from the diagrams alone.")
    steps = []
    for s, c in SC.steps(versions, spans, name_of):
        steps.append([s.start, s.end, (s.end - s.start).days + 1, c.days_text(), c.diagrams, c.slots, c.cause,
                      c.what(), c.area(), RUN.get(kind_of.get(s.dates(), ""), "Shows it")])
    add_sheet(wb, "Changes", CHANGE_HEADERS, steps, CHANGE_WIDTHS, formats={1: "dd/mm/yyyy", 2: "dd/mm/yyyy"},
              heading="Each change from the part before",
              note="What changes where each part starts, counted in diagram-days (a diagram on one weekday) and in "
                   "trains (headcodes), on the weekdays both parts have. The likely cause is a guess from the "
                   "diagrams alone: check it with the timetable's planners.")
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
    return engine.Result(path, "", summary, found)
