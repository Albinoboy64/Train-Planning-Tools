"""Check the date splits: a report of the parts of an Attune XML's timetable (or LTP and STP XMLs) where the
diagrams change (rstools.datesplit), to see them before making a chart, list or CWN from it.

Each part with its dates, how long it runs, its kind (the main part, the one most of the diagrams run in; a
crossover week at the start or end of the export; a short week in the middle; or another part) and what it
changes from the main part. Then what needs checking: timetable periods that overlap, temporary changes that go
back as they were, parts that change only one or two diagrams, and diagrams with no version in a part. Then every
diagram that changes, with what it does in each part."""
from __future__ import annotations

import datetime
import os
from typing import Callable, Dict, List, Optional, Sequence

from rstools import naming
from rstools.naming import plural

from . import engine
from .xmlread import read_xml

Log = Callable[[str], None]
FEW = 2                     # a part that changes this many diagrams or fewer is flagged: a one-off, or a mistake?
KINDS = {"main": "Main part", "crossover": "Crossover week", "short": "Short week", "": "Part"}
PART_HEADERS = ["Date split", "From", "To", "Days", "Kind", "Diagrams that differ from the main part",
                "With no version in it", "Operators", "Service groups"]
PART_WIDTHS = [26, 11, 11, 7, 16, 18, 16, 14, 60]
FILLS = {"main": "E2EFDA", "crossover": "FCE4D6", "short": "FFF2CC"}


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
        keys |= engine._changed(base, vs[s.dates()])
    rows = []
    for k in sorted(keys, key=lambda k: (engine.key_operator(k), k)):
        some = next((d for s in spans for d in vs[s.dates()].get(k, [])), None)
        cells = [k, engine.key_operator(k), some.fleet if some is not None else ""]
        for s in spans:
            here = vs[s.dates()]
            cells.append("Not running" if k not in here else "Main part" if s == main
                         else "Changed" if engine._changed({k: base.get(k, [])}, {k: here[k]}) else "Same")
        rows.append(cells)
    return rows


def check(xml_paths: Sequence[str], out_dir: str = "", name: str = "", names: Optional[Dict[str, str]] = None,
          log: Log = lambda m: None, progress: Callable[[float, str], None] = lambda f, m: None) -> engine.Result:
    """The date splits report of an XML (or LTP and STP XMLs); `names`: the planner's names for parts."""
    from rstools import datesplit as DS
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    engine._check_paths(list(xml_paths), "Attune XML")
    xmls = []
    for n, p in enumerate(xml_paths):
        log(f"Reading {os.path.basename(p)}")
        xmls.append(read_xml(p, n))
    progress(0.4, "Finding the date splits...")
    spans = DS.name_all(engine.date_spans(xmls), names or {})
    info = engine.split_details(xmls, spans) if len(spans) > 1 else {}
    found = flags(xmls, spans, info) if len(spans) > 1 else []
    main = DS.main(spans) if spans else None
    progress(0.7, "Writing the report...")
    wb = new_workbook()
    about = [["Made from", ", ".join(os.path.basename(p) for p in xml_paths)],
             ["Made", f"{datetime.datetime.now():%d/%m/%Y %H:%M}"],
             ["Date splits", str(len(spans)) if len(spans) > 1 else "None: the diagrams are the same throughout"]]
    if main is not None and len(spans) > 1:
        about.append(["Main part", f"{main.label()} ({main.dates()})" if main.name else main.dates()])
        short = DS.short_weeks(spans)
        if short:
            about.append(["Short weeks (left out unless shown)", ", ".join(s.dates() for s in short)])
    about += [["To check", f] for f in found] or ([["To check", "Nothing"]] if len(spans) > 1 else [])
    add_sheet(wb, "Summary", ["Item", "Detail"], about, [34, 110], heading="Date splits",
              note="The parts of the timetable where the diagrams change. A chart, next-day list or CWN split shows "
                   "the main part, or each part with Split tabs by date; short weeks are left out unless shown.")
    rows: List[list] = []
    fills: Dict[int, str] = {}
    for s in spans:
        si = info.get(s.dates())
        kind = "main" if (si is not None and si.main) or len(spans) == 1 else (si.short if si is not None else "")
        if kind:
            fills[len(rows)] = FILLS.get(kind, "")
        rows.append([s.name or s.dates(), s.start, s.end, (s.end - s.start).days + 1, KINDS[kind],
                     si.diagrams if si is not None and not si.main else None,
                     si.missing if si is not None and not si.main else None,
                     ", ".join(si.operators) if si is not None else "", ", ".join(si.groups) if si is not None else ""])
    add_sheet(wb, "Parts", PART_HEADERS, rows, PART_WIDTHS, formats={2: "dd/mm/yyyy", 3: "dd/mm/yyyy"},
              fills={k: v for k, v in fills.items() if v}, heading="The parts of the timetable",
              note="Green: the main part. Orange: a crossover week. Yellow: a short week in the middle.")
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
