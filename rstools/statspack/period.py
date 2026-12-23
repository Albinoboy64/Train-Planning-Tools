"""Mileage over a period: the whole timetable, one month, one rail period (rstools.raildate) or any dates.

Each date in the period is counted with the diagrams that run on it: those for its day of the week whose dates
(in the TRENT print) cover it, with an STP or draft version used in place of the LTP one only on the dates it is
valid for. The mileage tabs of each date are added up, so a week of STP diagrams counts only in that week."""
from __future__ import annotations

import calendar
import datetime as _dt
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

from rstools import raildate
from rstools.days import DAY_NAMES, DAYS

from .fleet import FleetTable
from .labels import DASH
from .model import build_day
from .stats import Row, Table, build_tables, weekly_tables
from .trent import TrentData, TrentDiagram
from rstools.naming import agree, plural
from .output import save_sink

MILEAGE_TABS = ["Mileage by Formation", "Mileage by Unit", "Mileage by Vehicle", "Formation Mileage by Service Co",
                "Unit Mileage by Service Code", "Vehicle Mileage by Service Code"]
KINDS = {"timetable": "The whole timetable", "month": "One month", "rail_period": "One rail period",
         "custom": "From one date to another"}
MAX_DAYS = 400                          # a period longer than this is not a timetable period


class PeriodError(ValueError):
    pass


@dataclass
class Period:
    start: _dt.date
    end: _dt.date
    label: str                          # 'December 2026 timetable', 'January 2027', '01/02/2027 – 28/02/2027'
    kind: str = ""                      # the KINDS key it was chosen as

    @property
    def days(self) -> int:
        return (self.end - self.start).days + 1

    def dates(self):
        d = self.start
        while d <= self.end:
            yield d
            d += _dt.timedelta(days=1)


def _date(text: str) -> Optional[_dt.date]:
    try:
        return _dt.datetime.strptime(text.strip(), "%d/%m/%Y").date()
    except (AttributeError, ValueError):
        return None


def parse_date(text: str, what: str = "date") -> _dt.date:
    """A date typed as YYYY-MM-DD or DD/MM/YYYY."""
    t = (text or "").strip()
    if not t:
        raise PeriodError(f"Type the {what}, e.g. 01/02/2027.")
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return _dt.datetime.strptime(t, fmt).date()
        except ValueError:
            continue
    raise PeriodError(f"'{t}' is not a date: type it as dd/mm/yyyy, e.g. 01/02/2027.")


def parse_month(text: str) -> Tuple[int, int]:
    """(year, month) from '2027-01', '01/2027', 'January 2027', 'Jan 2027' or 'Jan 27'."""
    t = (text or "").strip()
    for fmt in ("%Y-%m", "%m/%Y", "%B %Y", "%b %Y", "%B %y", "%b %y"):
        try:
            d = _dt.datetime.strptime(t, fmt)
            return d.year, d.month
        except ValueError:
            continue
    raise PeriodError(f"The month '{t}' is not a month: use e.g. January 2027 or 2027-01.")


def timetable_span(trent: TrentData) -> Tuple[Optional[_dt.date], Optional[_dt.date]]:
    """The first and last dates of the timetable: of the LTP diagrams (else of every diagram) in the print."""
    for pool in ([d for d in trent.diagrams if d.plan.upper() == "LTP"], trent.diagrams):
        starts = [x for x in (_date(d.start) for d in pool) if x]
        ends = [x for x in (_date(d.end) for d in pool) if x]
        if starts and ends:
            return min(starts), max(ends)
    return None, None


def months(trent: TrentData) -> List[str]:
    """The months the timetable runs in, e.g. ['December 2026', 'January 2027', ...]."""
    a, b = timetable_span(trent)
    if a is None or b is None:
        return []
    out: List[str] = []
    y, m = a.year, a.month
    while (y, m) <= (b.year, b.month) and len(out) < 24:
        out.append(f"{calendar.month_name[m]} {y}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def rail_periods(trent: TrentData) -> List[str]:
    """The rail periods the timetable runs in, e.g. ['2026-27 P09', '2026-27 P10', ...]."""
    a, b = timetable_span(trent)
    if a is None or b is None:
        return []
    return [raildate.period_label(y, p) for y, p in raildate.periods_between(a, b)][:30]


def resolve(trent: TrentData, kind: str, month: str = "", start: str = "", end: str = "",
            rail: str = "") -> Period:
    """The period chosen: the whole timetable, a month or a rail period (cut to the timetable's dates) or the dates
    typed."""
    a, b = timetable_span(trent)
    if kind == "timetable":
        if a is None or b is None:
            raise PeriodError("The TRENT print gives no diagram dates, so the timetable's period is not known. "
                              "Choose the dates instead.")
        return Period(a, b, f"{a:%d/%m/%Y} – {b:%d/%m/%Y} (whole timetable)", kind)
    if kind == "rail_period":
        try:
            year, number = raildate.parse_period(rail)
        except raildate.RailDateError as exc:
            raise PeriodError(str(exc) if (rail or "").strip() else "Choose or type the rail period, e.g. "
                              "2026-27 P09.")
        first, last = raildate.span(year, number)
        name = raildate.period_label(year, number)
        whole = f" ({first:%d/%m/%Y} – {last:%d/%m/%Y})"
        if a is not None and b is not None:
            if last < a or first > b:
                raise PeriodError(f"{name}{whole} is outside the timetable ({a:%d/%m/%Y} – {b:%d/%m/%Y}).")
            first, last = max(first, a), min(last, b)
        return Period(first, last, f"{name} ({first:%d/%m/%Y} – {last:%d/%m/%Y})", kind)
    if kind == "month":
        y, m = parse_month(month)
        first, last = _dt.date(y, m, 1), _dt.date(y, m, calendar.monthrange(y, m)[1])
        if a is not None and b is not None:
            if last < a or first > b:
                raise PeriodError(f"{calendar.month_name[m]} {y} is outside the timetable "
                                  f"({a:%d/%m/%Y} – {b:%d/%m/%Y}).")
            first, last = max(first, a), min(last, b)
        return Period(first, last, kind=kind, label=f"{calendar.month_name[m]} {y}"
                      + (f" ({first:%d/%m/%Y} – {last:%d/%m/%Y})" if (first.day != 1 or last.month != m
                                                                    or last.day != calendar.monthrange(y, m)[1])
                         else ""))
    if kind == "custom":
        s, e = parse_date(start, "first date"), parse_date(end, "last date")
        if e < s:
            from rstools.fsutil import DATES_WRONG_WAY
            raise PeriodError(DATES_WRONG_WAY)
        if (e - s).days + 1 > MAX_DAYS:
            raise PeriodError(f"Choose a period of at most {MAX_DAYS} days.")
        if a is not None and b is not None and (e < a or s > b):     # (the same words as for a month)
            raise PeriodError(f"{s:%d/%m/%Y} – {e:%d/%m/%Y} is outside the timetable ({a:%d/%m/%Y} – {b:%d/%m/%Y}).")
        return Period(s, e, f"{s:%d/%m/%Y} – {e:%d/%m/%Y}", kind)
    raise PeriodError(f"'{kind}' is not a period: use " + ", ".join(KINDS) + ".")


def _runs_on(d: TrentDiagram, date: _dt.date) -> bool:
    if date.weekday() not in d.days:
        return False
    a, b = _date(d.start), _date(d.end)
    return (a is None or a <= date) and (b is None or date <= b)


def _total(table: Table) -> Optional[list]:
    rows = [r for r in table.rows if r.kind == "total"]
    if rows:
        return list(rows[-1].cells)
    body = [r.cells for r in table.rows if r.kind == "body"]
    if not body:
        return None
    width = len(body[0])
    out: list = ["Total"]
    for ci in range(1, width):
        vals = [c[ci] for c in body]
        out.append(None if any(v is None for v in vals) else sum(v for v in vals if isinstance(v, (int, float))))
    return out


def build(trent: TrentData, attune, operators, fleets, period: Period, info: dict,
          progress: Callable[[float, str], None] = lambda f, m: None) -> Tuple[List[Table], Table, List[str]]:
    """(the mileage tabs added up over the period, the Mileage by Date tab, warnings)."""
    fleet = FleetTable.load()
    warnings: List[str] = [fleet.warning] if fleet.warning else []
    cache: Dict[tuple, Tuple[Optional[List[Table]], Set[str]]] = {}
    per_date: List[Tuple[str, List[Table]]] = []
    date_rows: List[Row] = []
    xml_days = attune.days() if attune is not None else set()
    empty: List[_dt.date] = []
    for i, date in enumerate(period.dates()):
        if i % 7 == 0:
            progress(0.1 + 0.75 * i / max(period.days, 1), f"Adding up {date:%d/%m/%Y}...")
        running = [d for d in trent.diagrams if _runs_on(d, date)]
        key = (date.weekday(), tuple(sorted(id(d) for d in running)))
        if key not in cache:
            tabs: Optional[List[Table]] = None
            ran: Set[str] = set()
            if running:
                day_trent = TrentData(trent.path, running, [], trent.layout)
                model = build_day(day_trent, attune, fleet, date.weekday(), operators, fleets,
                                  report_missing=date.weekday() in xml_days)
                warnings += [f"{DAY_NAMES[date.weekday()]} ({date:%d/%m/%Y}): {w}" for w in model.warnings
                             if "not found in the XML" in w]
                ran = {d.key for d in model.diagrams}
                if model.diagrams:
                    tabs = [t for t in build_tables(model, info) if t.name in MILEAGE_TABS or t.name == "Glossary"]
            cache[key] = tabs, ran
        tabs, ran = cache[key]
        day = DAYS[date.weekday()]
        if tabs is None:
            empty.append(date)
            date_rows.append(Row([date, day, 0, 0, 0.0, 0.0, 0.0, 0.0]))
            continue
        per_date.append((day, tabs))
        by = {t.name: t for t in tabs}
        unit = _total(by["Mileage by Unit"]) or [None] * 4
        veh = _total(by["Vehicle Mileage by Service Code"]) or [None] * 4
        # (of the operators and fleets chosen, as the miles are)
        stp = sum(1 for d in running if d.plan.upper() != "LTP" and d.key in ran)
        diagrams = len(ran)
        date_rows.append(Row([date, day, diagrams, stp, unit[1], unit[2], unit[3], veh[3]]))
    if not per_date:
        raise PeriodError("No diagrams run in the period for the selected operators and fleets.")
    progress(0.9, "Adding up the period...")
    totals = [t for t in weekly_tables(per_date, info) if t.name in MILEAGE_TABS]
    order = {n: i for i, n in enumerate(MILEAGE_TABS)}
    totals.sort(key=lambda t: order[t.name])
    sums: list = ["Total", None, None, None]
    for ci in range(4, 8):
        vals = [r.cells[ci] for r in date_rows]
        sums.append(None if any(v is None for v in vals) else round(sum(vals), 2))
    date_rows.append(Row(sums, "total"))
    if empty:
        warnings.append(f"{plural(len(empty), 'date')} in the period {agree(len(empty), 'has', 'have')} no diagrams "
                        "for the selected operators and fleets "
                        f"(e.g. {', '.join(f'{d:%d/%m/%Y}' for d in empty[:6])}); "
                        f"{agree(len(empty), 'it counts', 'they count')} as no miles.")
    return totals, Table("Mileage by Date", date_rows), warnings


RAIL_HEADERS = ["Rail period", "From", "To", "Days", "Empty (unit miles)", "In Service (unit miles)",
                "Total (unit miles)", "Total (vehicle miles)"]


def by_rail_period(by_date: Table) -> Table:
    """Mileage by Date added up for each rail period (the first and last cut to the dates counted)."""
    groups: Dict[Tuple[int, int], List[Row]] = {}
    for r in by_date.rows:
        if r.kind == "body" and isinstance(r.cells[0], _dt.date):
            got = raildate.rail_date(r.cells[0])
            groups.setdefault((got.year, got.period), []).append(r)
    rows: List[Row] = []
    for (year, number), group in groups.items():
        sums: list = []
        for ci in range(4, 8):
            vals = [g.cells[ci] for g in group]
            sums.append(None if any(v is None for v in vals) else round(sum(vals), 2))
        rows.append(Row([raildate.period_label(year, number), group[0].cells[0], group[-1].cells[0], len(group)]
                        + sums))
    total = [r for r in by_date.rows if r.kind == "total"]
    if total:
        rows.append(Row(["Total", None, None, sum(len(g) for g in groups.values())] + list(total[-1].cells[4:8]),
                        "total"))
    return Table("Mileage by Rail Period", rows)


SPLIT_HEADERS = ["Date split", "From", "To", "Days", "Total (unit miles)", "Total (vehicle miles)",
                 "Unit miles a week", "Vehicle miles a week", "Unit miles a week against the main part",
                 "Change (%)", "Likely cause"]


def date_splits(trent: TrentData) -> list:
    """The parts of the timetable where its LTP diagrams change (rstools.datesplit), short weeks left out and small
    splits taken into the part beside them (an STP week is not a scheme): one part when none change."""
    from rstools import datesplit as DS
    a, b = timetable_span(trent)
    if a is None or b is None:
        return []
    items = _split_items(trent)
    return DS.settle(DS.spans(items, a, b), items)[0]


def _split_items(trent: TrentData) -> list:
    from rstools import datesplit as DS
    return [DS.Dated(_date(d.start), _date(d.end), frozenset(d.days),
                     (d.key, d.fleet, tuple(sorted(d.days)), tuple((r.loc, r.dep, r.headcode) for r in d.rows)))
            for d in trent.diagrams if d.plan.upper() == "LTP"]


def split_key(trent: TrentData, parts: Sequence) -> Callable:
    """How each part's diagrams run, for rstools.datesplit.grouped (4.37.25, the owner's choice): None for a part
    that runs as the main part does (a return to the base timetable, say), so it shares the main part's row on
    Mileage by Date Split; parts that run alike share a row too."""
    from rstools import datesplit as DS
    items = _split_items(trent)
    main = DS.main(parts) if parts else None

    def key(part):
        if main is None or DS.changed(items, main, part) == 0:
            return None
        return frozenset(i.what for i in items if DS.runs_in(i, part))
    return key


def split_causes(trent: TrentData, parts: Sequence) -> Dict[str, str]:
    """Each part's likely cause against the main part (rstools.splitcause), by its dates."""
    from rstools import splitcause as SC
    if len(parts) < 2:
        return {}
    return {d: c.cause for d, c in SC.details(SC.from_trent(trent), parts, SC.names_for()).items()}


def by_date_split(by_date: Table, parts: Sequence, names: Optional[Dict[str, str]] = None,
                  causes: Optional[Dict[str, str]] = None, key: Optional[Callable] = None) -> Optional[Table]:
    """Mileage by Date added up for each part of the date splits the period takes in, with its miles a week
    (to compare parts of different lengths) and how they differ from the main part's (the longest): to see
    whether a scheme (a leaf-fall timetable, say) saves miles, and each part's likely cause (`causes`, by its
    dates: split_causes). None without two parts in the period."""
    from rstools import datesplit as DS
    if len(parts) < 2:
        return None
    main = DS.main(parts)
    carried_names = DS.carried(parts, names or {})
    rows: List[Row] = []
    weekly: Dict[object, Optional[float]] = {}
    found = []
    # the main part first with the parts that run as it does, then each other way, its parts in date order (key)
    groups = DS.grouped(main, parts, key) if key is not None else [[main]] + [[p] for p in parts if p != main]
    for group in groups:
        took = [r for r in by_date.rows if r.kind == "body" and isinstance(r.cells[0], _dt.date)
                and any(part.start <= r.cells[0] <= part.end for part in group)]
        if not took:
            continue
        unit = [g.cells[6] for g in took]
        veh = [g.cells[7] for g in took]
        u = None if any(v is None for v in unit) else round(sum(unit), 2)
        v = None if any(x is None for x in veh) else round(sum(veh), 2)
        weekly[group[0]] = None if u is None else u * 7 / len(took)
        found.append((group, took, u, v))
    if len(found) < 2:
        return None
    base = weekly.get(main)
    for group, took, u, v in found:
        week = weekly[group[0]]
        said = [carried_names.get(part.dates(), "") or part.dates() for part in sorted(group, key=lambda p: p.start)]
        label = said[0] if len(said) == 1 else ", ".join(said[:-1]) + " and " + said[-1]
        if group[0] == main:
            label += " (main part)"
        diff = None if week is None or base is None else round(week - base, 2)
        change = None if diff is None or not base else round(diff / base * 100, 1)
        rows.append(Row([label, took[0].cells[0], took[-1].cells[0], len(took), u, v,
                         None if week is None else round(week, 2),
                         None if v is None else round(v * 7 / len(took), 2), diff, change,
                         (causes or {}).get(group[0].dates(), "")]))
    return Table("Mileage by Date Split", rows)


def split_summary(split: Table) -> str:
    """The run's note on Mileage by Date Split: each part's unit miles a week against the main part's."""
    said = [f"{r.cells[0]}: {r.cells[8]:+,.0f} unit miles a week ({r.cells[9]:+.1f}%"
            + (f"; likely {str(r.cells[10])[0].lower() + str(r.cells[10])[1:]}" if len(r.cells) > 10 and r.cells[10]
               else "") + ")" for r in split.rows
            if isinstance(r.cells[8], float) and isinstance(r.cells[9], float) and "(main part)" not in r.cells[0]]
    return ("The timetable has date splits; see Mileage by Date Split" + (" against the main part: "
                                                                         + "; ".join(said) if said else "") + ".")


DATE_HEADERS = ["Date", "Day", "Diagrams", "STP / draft diagrams", "Empty (unit miles)", "In Service (unit miles)",
                "Total (unit miles)", "Total (vehicle miles)"]


def write(totals: Sequence[Table], by_date: Table, period: Period, fmt: str, path_for, stem: str,
          info: dict, splits: Sequence = (), names: Optional[Dict[str, str]] = None,
          causes: Optional[Dict[str, str]] = None, key: Optional[Callable] = None) -> str:
    """Save the period's tabs: Glossary, Mileage by Date, then each mileage tab added up over the period."""
    from .output import sink_for
    from .stats import glossary
    from .units import Report
    sink = sink_for(fmt)
    sink.table("Glossary", "Glossary", glossary(info))
    note = (f"{period.label}: {plural(period.days, 'day')}. Each date counts the diagrams that run on it, with STP "
            "and draft "
            "diagrams only on the dates they are valid for.")
    sink.report(Report("Mileage by Date", f"Mileage by Date{DASH}{period.label}", DATE_HEADERS,
                       [r.cells for r in by_date.rows], [r.kind for r in by_date.rows], note))
    split = by_date_split(by_date, splits or [], names, causes, key)
    if split is not None:
        sink.report(Report("Mileage by Date Split", f"Mileage by Date Split{DASH}{period.label}", SPLIT_HEADERS,
                           [r.cells for r in split.rows], [r.kind for r in split.rows],
                           "The timetable's LTP diagrams change part way through (date splits). Each part's miles "
                           "are added up from Mileage by Date, the main part first; parts whose diagrams run alike "
                           "(a return to the main part's, say) share a row. A week's miles compare parts of "
                           "different lengths, "
                           "and the next two columns show how each differs from the main part (the longest), as a "
                           "scheme such as a leaf-fall timetable would. The cause is given only for a summer "
                           "timetable or leaf fall."))
    if period.kind == "timetable":
        rail = by_rail_period(by_date)
        sink.report(Report("Mileage by Rail Period", f"Mileage by Rail Period{DASH}{period.label}", RAIL_HEADERS,
                           [r.cells for r in rail.rows], [r.kind for r in rail.rows],
                           "Mileage by Date added up for each rail period; the first and last periods are cut to "
                           "the timetable's dates."))
    for t in totals:
        title = {"Formation Mileage by Service Co": "Formation Mileage by Service Code"}.get(t.name, t.name)
        sink.table(t.name, f"{title}{DASH}total ({period.label})", t)
    path = path_for(stem, sink.ext)
    save_sink(sink, path, stem)
    return path
