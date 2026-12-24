"""The date splits report's other tabs: Stations and platforms, Stock and stabling, Calendar and Service groups,
each comparing every part with the main part on the weekdays both have (splitcrew.Parts)."""
from __future__ import annotations

import datetime
from collections import Counter, defaultdict
from typing import Dict, List, Optional, Set, Tuple

from rstools import trainchange as TC

from .layout import CALENDAR, NO_COLOUR
from .splitcrew import Parts

ACTIVITY_NAMES = {"CET": "CET", "WASH": "Wash", "FUEL": "Fuel", "STABLD": "Stable", "ATTACH": "Attach",
                  "DETACH": "Detach"}


def station_rows(p: Parts) -> List[list]:
    """Stations and platforms: for each part and station, the trains (headcodes) whose call there is added,
    removed or retimed, or whose platform changes. Stopping calls only."""
    out = []
    for s in p.spans:
        if s == p.main:
            continue
        got: Dict[str, Dict[str, Set[str]]] = defaultdict(lambda: defaultdict(set))
        for wd in p.days(p.main, s):
            paired, gone, new = TC.pairs(p.runs(p.main, wd), p.runs(s, wd))
            # (audit 5, EN-7) a train renumbered, the same journey at the same times, is compared call by call as
            # the Train changes tab names it 'Renumbered', not counted as calls added and removed everywhere
            for b in list(new):
                a = next((g for g in gone if g.same_run(b)), None)
                if a is not None:
                    gone.remove(a)
                    new.remove(b)
                    paired.append((a, b))
            for r in gone:
                for c in r.calls:
                    if c.stops:
                        got[c.loc]["removed"].add(r.headcode)
            for r in new:
                for c in r.calls:
                    if c.stops:
                        got[c.loc]["added"].add(r.headcode)
            for a, b in paired:
                ca = {c.loc: c for c in a.calls if c.stops}
                cb = {c.loc: c for c in b.calls if c.stops}
                for loc in set(ca) - set(cb):
                    got[loc]["removed"].add(b.headcode)
                for loc in set(cb) - set(ca):
                    got[loc]["added"].add(b.headcode)
                for loc in set(ca) & set(cb):
                    if (ca[loc].arr, ca[loc].dep) != (cb[loc].arr, cb[loc].dep):
                        got[loc]["retimed"].add(b.headcode)
                    if ca[loc].plat and cb[loc].plat and ca[loc].plat != cb[loc].plat:
                        got[loc]["platform"].add(b.headcode)
        rows: List[list]
        rows = [[s.label(), p.name(loc), len(k["added"]), len(k["removed"]), len(k["retimed"]), len(k["platform"])]
                for loc, k in got.items()]
        out += sorted(rows, key=lambda r: (-(r[2] + r[3] + r[4] + r[5]), r[1]))
    return out


def stock_rows(p: Parts) -> List[list]:
    """Stock and stabling: for each part against the main part, on the weekdays both have, the diagram-days of
    each unit type, where diagrams stable overnight, and their activities (CET, wash, fuel...)."""
    from rstools.berthing import engine
    out = []
    base = engine.versions(p.main, p.xmls)
    for s in p.spans:
        if s == p.main:
            continue
        here = engine.versions(s, p.xmls)
        days = p.days(p.main, s)
        for what, count in (("Diagram-days by unit type", lambda d: [d.fleet]),
                            ("Stabling overnight", lambda d: [p.name(d.static_loc)] if d.static_loc else []),
                            ("Activities", lambda d: [ACTIVITY_NAMES.get(i, i) for _n, _l, ids in d.stops
                                                      for i in ids if i in ACTIVITY_NAMES and i != "STABLD"])):
            a: Counter = Counter()
            b: Counter = Counter()
            for vs, tally in ((base, a), (here, b)):
                for ds in vs.values():
                    for d in ds:
                        for wd in days:
                            if wd in d.days:
                                tally.update(count(d))
            for item in sorted(set(a) | set(b), key=lambda k: (-(abs(b[k] - a[k])), str(k))):
                if a[item] != b[item]:
                    out.append([s.label(), what, item, a[item], b[item], b[item] - a[item]])
    return out


def group_rows(p: Parts) -> List[list]:
    """Service groups: for each part and service group (a headcode's first two characters), the trains added,
    removed, retimed, with another formation, and changed in other ways."""
    out = []
    for s in p.spans:
        if s == p.main:
            continue
        got: Dict[str, Counter] = defaultdict(Counter)
        for r in p.rows(s):
            kinds = r.what.split(", ")
            c = got[r.headcode[:2].upper()]
            if TC.ADDED in kinds:
                c["added"] += 1
            elif TC.REMOVED in kinds:
                c["removed"] += 1
            else:
                c["retimed"] += TC.RETIMED in kinds
                c["formation"] += TC.FORMATION in kinds
                c["other"] += bool(set(kinds) - {TC.RETIMED, TC.FORMATION})
        out += [[s.label(), g, c["added"], c["removed"], c["retimed"], c["formation"], c["other"]]
                for g, c in sorted(got.items())]
    return out


def left_out_line(spans) -> str:
    """The Calendar key's line for the dates in no part, those between two parts ('' when there are none): the short
    weeks a chart leaves out (5.0.36, the owner's words)."""
    day = datetime.timedelta(days=1)
    gaps = [(a.end + day, b.start - day) for a, b in zip(spans, spans[1:]) if b.start - a.end > day]
    if not gaps:
        return ""
    said = ", ".join(f"{a:%d/%m/%y}" + (f" to {b:%d/%m/%y}" if b != a else "") for a, b in gaps)
    return f"{NO_COLOUR} {'a short week' if len(gaps) == 1 else 'short weeks'} left out ({said})"


def calendar(wb, spans, main, first: datetime.date, last: datetime.date, colours: Dict[str, str],
             index: Optional[int] = None) -> None:
    """The Calendar tab: a row for each week (Monday first), each date filled in its part's colour, and a key, which
    also says which dates have no colour (left_out_line).
    `index`: where the tab goes (None: last). Used by the date splits report, the berthing chart (after its cover)
    and the split CWN (4.37.31)."""
    from openpyxl.styles import Alignment, Font, PatternFill

    from rstools.timetable.xlstyle import print_setup
    ws = wb.create_sheet("Calendar")
    ws.cell(1, 1, CALENDAR).font = Font(size=13, bold=True)
    fills = {s.dates(): PatternFill("solid", fgColor="FF" + (colours.get(s.dates()) or "E2EFDA")) for s in spans}
    heads = ["Week from", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    for c, h in enumerate(heads, start=1):
        ws.cell(3, c, h).font = Font(bold=True)
        ws.column_dimensions[chr(64 + c)].width = 12 if c == 1 else 8
    day = first - datetime.timedelta(days=first.weekday())
    row = 4
    while day <= last:
        ws.cell(row, 1, day).number_format = "dd/mm/yyyy"
        for i in range(7):
            d = day + datetime.timedelta(days=i)
            if first <= d <= last:
                cell = ws.cell(row, 2 + i, f"{d:%d/%m}")
                cell.alignment = Alignment(horizontal="center")
                part = next((s for s in spans if s.start <= d <= s.end), None)
                if part is not None:
                    cell.fill = fills[part.dates()]
        row += 1
        day += datetime.timedelta(days=7)
    row += 1
    ws.cell(row, 1, "Key").font = Font(bold=True)
    for s in spans:
        row += 1
        ws.cell(row, 1).fill = fills[s.dates()]
        ws.cell(row, 2, s.label() + (" (main part)" if s == main else ""))
    left = left_out_line(spans)
    if left:
        ws.cell(row + 1, 2, left)
    ws.freeze_panes = "B4"
    ws.sheet_view.showGridLines = False
    print_setup(ws, 3)
    if index is not None:
        wb.move_sheet(ws, index - (len(wb.sheetnames) - 1))


def add_calendar(wb, spans, index: Optional[int] = None, colours: Optional[Dict[str, str]] = None) -> bool:
    """The Calendar tab for a timetable's date splits (`spans`, more than one), in each part's colour (`colours`,
    a part's dates -> 'RRGGBB'; None: the planner's part colours, datesplit.load_colours). False when there is
    only one part (no tab)."""
    from rstools import datesplit as DS
    if len(spans) < 2:
        return False
    calendar(wb, spans, DS.main(spans), spans[0].start, spans[-1].end,
             colours if colours else DS.colours_for(spans, DS.load_colours()), index)
    return True


def sheets(p: Parts, chosen) -> List[Tuple[str, list, list, list, str, str]]:
    """The chosen tabs (TABS keys) but the calendar, in this order: (title, headings, rows, widths, heading,
    note) each."""
    made = {
        "stations": lambda: ("Stations and platforms", ["Part", "Station", "Calls added", "Calls removed",
                                                        "Calls retimed", "Platform changes"], station_rows(p),
                             [24, 34, 12, 12, 12, 14],
                     "Stations and platforms",
                     "For each part and station, the trains (headcodes) that call there in the part and not in the "
                     "main part, or the other way round, that call at other times, and that use another platform, "
                     "on the weekdays both have. Stopping calls only; the busiest first."),
        "stock": lambda: ("Stock and stabling", ["Part", "What", "Item", "Main part", "This part", "Change"],
                          stock_rows(p), [24, 26, 30, 12, 12, 10], "Stock and stabling",
                  "For each part, counted in diagram-days (a diagram on one weekday) over the weekdays it shares "
                  "with the main part: the diagrams of each unit type, where they stable overnight and their "
                  "activities. Only what changes is listed."),
        "groups": lambda: ("Service groups", ["Part", "Service group", "Trains added", "Trains removed",
                                              "Trains retimed", "Formation changes", "Other changes"], group_rows(p),
                           [24, 14, 12, 12, 12, 14, 12], "Service groups",
                   "For each part and service group (a headcode's first two characters), the trains that change "
                   "from the main part, as the Train changes tab lists them."),
    }
    return [made[k]() for k in made if k in chosen]
