"""Checking RSIDs (Retail Service IDs) against GTR's RSID rules (the owner, 18 Dec 2026: from the December 2027
timetable every GTR passenger train is to have one; the rules are the planning team's *Revised RSID Process from
December 2027 timetable*). `rsid-check` on the command line, Timing Tools > Check RSIDs, and the STP macro
workbook's Check RSIDs (rstools/stpmacro/vba/Rsids.bas, which takes RANGES from the data file the app writes:
data_lines).

An RSID is eight characters: the brand's code (SN, GX, TL, GN, from the train's service code), a four-digit number
and a portion code (00 for a train with no association, 01 the main portion, 02 the secondary one). Attune holds the
number in the train's RSID field and the portion in its business sector field, which the VPT export carries (the
Attune XML carries neither); an RSID list exported from the plan (CSV or Excel, with a Full RSID column) carries the
whole code. The checks:

* every passenger train has an RSID, of the right shape, starting with its own brand's code;
* the portion code matches the business sector, and a portion 01 runs each day with a 02 of the same number;
* no number is used by two trains of a brand on the same day, other than an association's two portions (a Q path
  sharing one is only listed to check: the Thameslink overnight paths share the base path's RSID);
* the number is odd for an odd headcode and even for an even one;
* the number is in its brand's ranges, a Sunday range on Sundays only, an every-weekday range not on Sundays and a
  Monday to Friday range on weekdays only; the STP, spare and reserve ranges are listed on LTP trains;
* comparable trains on other days (same headcode, origin and destination, leaving within five minutes) share the
  number, or a Sunday range's matching one (the same last three digits);
* with an earlier timetable given, a train whose RSID changed from it.

Which way a train runs and the time-band numbers of the document's appendix are for allocating new RSIDs and are
not checked: an RSID kept from before takes precedence over them."""
from __future__ import annotations

import datetime as _dt
import os
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from rstools.naming import plural

Log = Callable[[str], None]
Progress = Callable[[float, str], None]

BRANDS = {"SN": "Southern", "GX": "Gatwick Express", "TL": "Thameslink", "GN": "Great Northern"}
KNOWN = frozenset(BRANDS) | {""}        # a train's brand as checked ('' not known)
SNGX, TLGN = frozenset({"SN", "GX"}), frozenset({"TL", "GN"})
PORTION_CODE = {"": "00", "1": "01", "2": "02"}
SUNDAY = 6
NEAR = 5 * 60                       # comparable trains on other days leave within this of each other
EARLIER_NEAR = 10 * 60              # a train matched with the earlier timetable's leaves within this
LTP_PLANS = frozenset({"L", "D", ""})   # the VPT's plan types of the LTP (Attune's drafts of it included)
ERROR, CHECK = "Error", "Check"


class RsidError(Exception):
    """The files could not be read or checked, with the reason in plain words."""


@dataclass(frozen=True)
class Range:
    """A range of RSID numbers: its brands, the days its trains may run ('all', 'ewd' every weekday, Monday to
    Saturday, 'sun' Sundays only, 'monfri' Monday to Friday) and what it is for ('ltp', or 'stp', 'spare' and
    'reserve', which are listed on an LTP train)."""
    lo: int
    hi: int
    brands: frozenset
    days: str
    name: str
    kind: str = "ltp"


def _r(lo: int, hi: int, brands: frozenset, days: str, name: str, kind: str = "ltp") -> Range:
    return Range(lo, hi, brands, days, name, kind)


_GX = frozenset({"GX"})
_SN = frozenset({"SN"})
# the ranges of the Revised RSID Process (section 5), each service group's up and down halves together; a more
# particular range is listed before a wider one it lies in
RANGES: Tuple[Range, ...] = (
    _r(0, 199, _GX, "ewd", "Gatwick Express"),
    _r(6000, 6199, _GX, "sun", "Gatwick Express (Sunday)"),
    _r(200, 299, _SN, "all", "London to Brighton"),
    _r(300, 399, _SN, "ewd", "London to West Coastway via Horsham"),
    _r(6300, 6399, _SN, "sun", "London to West Coastway via Horsham (Sunday)"),
    _r(600, 699, _SN, "all", "London to West Coastway via Hove"),
    _r(700, 799, _SN, "all", "London to East Coastway"),
    _r(800, 899, _SN, "all", "London to Reigate or Gatwick via Redhill"),
    _r(900, 999, _SN, "all", "London Victoria to East Grinstead"),
    _r(1000, 1099, _SN, "all", "London Victoria to Dorking or Horsham"),
    _r(1100, 1299, _SN, "all", "London Victoria to Epsom Downs via Selhurst"),
    _r(1300, 1399, _SN, "all", "London Victoria to West Croydon via Crystal Palace"),
    _r(1400, 1499, _SN, "all", "London Victoria to London Bridge"),
    _r(1500, 1599, _SN, "all", "London to Uckfield"),
    _r(1600, 1699, _SN, "all", "London Bridge to Epsom"),
    _r(1700, 1799, _SN, "all", "London Bridge to Beckenham Junction"),
    _r(1800, 1899, _SN, "all", "London Bridge to East Croydon via Tulse Hill"),
    _r(1900, 1999, _SN, "all", "London Bridge to Caterham or Tattenham Corner"),
    _r(6900, 6999, _SN, "sun", "Purley to Tattenham Corner shuttle (Sunday)"),
    _r(2000, 2099, _SN, "all", "West London Line"),
    _r(2100, 2199, _SN, "all", "Eastbourne to Ashford"),
    _r(2200, 2299, _SN, "all", "Brighton to Eastbourne or Ore"),
    _r(2300, 2399, _SN, "all", "Brighton to Seaford"),
    _r(2400, 2499, _SN, "ewd", "Brighton to Southampton"),
    _r(6400, 6499, _SN, "sun", "Brighton to Southampton (Sunday)"),
    _r(2500, 2599, _SN, "ewd", "Brighton to Portsmouth"),
    _r(6500, 6599, _SN, "sun", "Brighton to Portsmouth (Sunday)"),
    _r(2600, 2699, _SN, "ewd", "Brighton to Chichester via Littlehampton"),
    _r(6600, 6699, _SN, "sun", "Brighton to Hove (Sunday)"),
    _r(2700, 2799, _SN, "ewd", "Bognor Regis to Barnham or Littlehampton"),
    _r(6700, 6799, _SN, "sun", "Bognor Regis to Barnham or Littlehampton (Sunday)"),
    _r(2800, 2899, _SN, "all", "Redhill to Tonbridge"),
    _r(3000, 3099, TLGN, "all", "9T Bedford to Brighton"),
    _r(3100, 3199, TLGN, "all", "9R Bedford to Three Bridges"),
    _r(7100, 7199, TLGN, "sun", "9R Bedford to Horsham (Sunday)"),
    _r(7000, 7099, TLGN, "sun", "Bedford to St Pancras, semi-fast (Sunday)"),
    _r(7200, 7299, TLGN, "sun", "Bedford to St Pancras, stopping (Sunday)"),
    _r(3200, 3299, TLGN, "all", "9V Luton or St Albans to Sutton"),
    _r(3300, 3399, TLGN, "all", "9O Luton or St Albans to Sutton"),
    _r(3400, 3499, TLGN, "all", "9Y Welwyn Garden City, Blackfriars or Victoria to Sevenoaks"),
    _r(3500, 3599, TLGN, "all", "9K Luton, Blackfriars or Victoria to Orpington"),
    _r(3600, 3699, TLGN, "all", "9P Kentish Town to Rainham"),
    _r(3700, 3799, TLGN, "monfri", "Midland Main Line peak extras, East Grinstead included"),
    _r(3800, 3899, TLGN, "all", "9S Cambridge to Brighton"),
    _r(3900, 3999, TLGN, "ewd", "9J Peterborough to Horsham"),
    _r(7900, 7999, TLGN, "sun", "1P Peterborough to King's Cross (Sunday)"),
    _r(4000, 4099, TLGN, "all", "King's Cross to Ely or King's Lynn"),
    _r(4100, 4199, TLGN, "all", "King's Cross to Letchworth or Cambridge"),
    _r(4200, 4249, TLGN, "all", "Peterborough peak extras"),
    _r(4250, 4299, TLGN, "monfri", "Cambridge peak extras"),
    _r(4400, 4599, TLGN, "all", "London to Hertford North or Stevenage"),
    _r(4600, 4799, TLGN, "all", "London to Welwyn Garden City (inner)"),
    _r(4800, 4899, TLGN, "monfri", "Inner peak additionals"),
    _r(5000, 5999, SNGX, "all", "Southern and Gatwick Express STP", "stp"),
    _r(8000, 8999, TLGN, "all", "Thameslink and Great Northern STP", "stp"),
    _r(400, 599, SNGX, "all", "Spare for future Southern and Gatwick Express services", "spare"),
    _r(2900, 2999, SNGX, "all", "Spare for future Southern and Gatwick Express services", "spare"),
    _r(4300, 4399, TLGN, "all", "Spare for future Thameslink and Great Northern services", "spare"),
    _r(4900, 4999, TLGN, "all", "Spare for future Thameslink and Great Northern services", "spare"),
    _r(6800, 6899, SNGX, "sun", "Spare for more Southern and Gatwick Express Sunday services", "spare"),
    _r(7300, 7899, TLGN, "sun", "Spare for more Thameslink and Great Northern Sunday services", "spare"),
    _r(9000, 9999, SNGX | TLGN, "all", "Long-term reserve or STP additionals", "reserve"),
)
DAYS_WORDS = {"all": "any day", "ewd": "Monday to Saturday", "sun": "Sundays only", "monfri": "Monday to Friday"}
KIND_WORDS = {"stp": "kept for STP", "spare": "kept spare for future LTP services",
              "reserve": "the long-term reserve"}


def range_of(number: int, brand: str) -> Optional[Range]:
    """The first range holding `number` for the brand (any brand's when the brand is not known)."""
    for r in RANGES:
        if r.lo <= number <= r.hi and (not brand or brand in r.brands):
            return r
    return None


def data_lines() -> List[str]:
    """What the STP macro workbook's Check RSIDs needs, as its data file gives it (rstools.stpmacro.data_lines,
    tab-separated): each range ('rsid_range', lo, hi, brands as 'SN/GX', days, kind, name), each service code's
    operator ('rsid_service', code, operator) and the operator of the codes sharing their first four digits where
    they agree ('rsid_four', digits, operator), so the macro gives each train the brand _brands gives it."""
    from rstools.livefeed import servicecodes
    out = ["\t".join(("rsid_range", str(r.lo), str(r.hi), "/".join(sorted(r.brands)), r.days, r.kind, r.name))
           for r in RANGES]
    codes = servicecodes.codes()
    by_four: Dict[str, Set[str]] = defaultdict(set)
    for code, svc in sorted(codes.items()):
        by_four[code[:4]].add(svc.operator)
        if svc.operator:
            out.append(f"rsid_service\t{code}\t{svc.operator}")
    out += [f"rsid_four\t{four}\t{next(iter(ops))}" for four, ops in sorted(by_four.items())
            if len(ops) == 1 and next(iter(ops))]
    return out


# --------------------------------------------------------------------------------------------------- the trains
@dataclass
class Train:
    """One train record (a VPT header or an RSID list row): `days` 0 = Monday; `dep` seconds after midnight;
    `number` the RSID's four digits ('' none), `portion` '', '1' or '2', `full` the eight characters when the file
    gives them; `plan` 'L' for the LTP, 'C' a cancellation, else an STP plan type."""
    train: str
    uid: str
    days: frozenset
    first: _dt.date
    last: _dt.date
    plan: str
    origin: str
    dest: str
    dep: Optional[int]
    service: str
    category: str
    q: bool
    number: str
    portion: str
    full: str = ""
    sector: Optional[str] = None        # the list's business sector column, to compare with the full RSID (None: none)
    brand: str = ""
    ref: str = ""                       # where it is in the file: 'row 12'

    @property
    def headcode(self) -> str:
        return self.train[:4]

    @property
    def ltp(self) -> bool:
        return self.plan in LTP_PLANS

    @property
    def passenger(self) -> bool:
        """A passenger train (needs an RSID): its category's first letter O or X, or with no category a headcode
        of class 1, 2 or 9. Empty stock, buses and freight need none."""
        if self.category:
            return self.category[:1] in ("O", "X")
        return self.train[:1] in ("1", "2", "9")

    def code(self) -> str:
        """The full RSID as written: the list's own, else the brand, number and portion code."""
        if self.full:
            return self.full
        if not self.number:
            return ""
        return f"{self.brand or '??'}{self.number}{PORTION_CODE.get(self.portion, '??')}"

    def runs_on(self, day: _dt.date) -> bool:
        return self.first <= day <= self.last and day.weekday() in self.days


def _date(text: str) -> Optional[_dt.date]:
    text = (text or "").strip()
    for fmt in ("%Y%m%d", "%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y"):
        try:
            return _dt.datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def _brands(found: Sequence[Train]) -> Tuple[int, int]:
    """Give each train its brand from its service code (Network Rail's CORPUS service codes: the app's built-in
    list, or the one chosen in Settings); a code not listed takes the brand of the listed codes sharing its first
    four digits when they agree. (not known, not GTR's)."""
    from rstools.livefeed import servicecodes
    codes = servicecodes.codes()
    by_four: Dict[str, Set[str]] = defaultdict(set)
    for code, svc in codes.items():
        by_four[code[:4]].add(svc.operator)
    unknown = other = 0
    for t in found:
        s = codes.get(t.service)
        op = s.operator if s is not None else ""
        if not op:
            near = by_four.get(t.service[:4], set())
            op = next(iter(near)) if len(near) == 1 else ""
        if not op and t.full[:2] in BRANDS:
            op = t.full[:2]                         # (the list's own code, when the service code says nothing)
        if op in BRANDS:
            t.brand = op
        elif op:
            t.brand = op
            other += 1
        else:
            unknown += 1
    return unknown, other


def read_vpt(path: str) -> List[Train]:
    """Every train header of an Attune VPT export."""
    from rstools.timetable import vpt
    try:
        _top, heads, _legs = vpt._records(path)
    except vpt.PrintError as exc:
        raise RsidError(str(exc))
    out: List[Train] = []
    for n, h in enumerate(heads, 1):
        first, last = _date(h[2]), _date(h[12])
        if first is None or last is None:
            continue
        try:
            dep: Optional[int] = vpt._num(h[20], "time")
            days = vpt.days_from_bits(vpt._num(h[13], "days field"))
        except vpt.PrintError as exc:
            raise RsidError(str(exc))
        out.append(Train(h[1].strip(), h[16].strip(), days, first, last, h[3].strip(),
                         h[19].strip() or h[8].strip(), h[21].strip() or h[9].strip(), dep, h[36].strip(),
                         h[34].strip(), "Q" in h[43].upper(), h[35].strip(), h[44].strip(), ref=f"train {n}"))
    return out


# an RSID list's columns: (role, headings it may have, lower case)
COLUMNS = (("full", ("full rsid", "rsid (full)", "retail service id")), ("number", ("rsid headcode", "rsid")),
           ("sector", ("business sector", "portion", "red star")), ("train", ("headcode", "train id", "train")),
           ("uid", ("tsdb uid", "uid", "train uid")), ("days", ("days", "days run")),
           ("first", ("from", "valid from", "start date")), ("last", ("to", "valid to", "end date")),
           ("origin", ("origin",)), ("dest", ("destination",)), ("dep", ("work dep", "dep", "departure")),
           ("service", ("service", "service code")), ("category", ("train category", "category")),
           ("chars", ("operating chars", "operating characteristics")), ("status", ("bid/offer status", "status")),
           ("stp", ("stp indicator", "stp", "plan type")))
WEEKDAY_COLUMNS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
NEEDED = ("train", "first", "last")


def _table(path: str) -> List[List[str]]:
    """The rows of a CSV or the first sheet of an Excel workbook with a Headcode heading, as text."""
    name = os.path.basename(path)
    if path.lower().endswith(".csv"):
        from rstools import csvfile
        try:
            heads, rows = csvfile.raw(path, "CSV_MAX_BYTES", "RSID list")
        except OSError as exc:
            raise RsidError(f"'{name}' could not be read ({exc}).")
        if not heads:
            raise RsidError(f"'{name}' could not be read as a CSV in any of the usual encodings.")
        table: List[List[str]] = [list(heads)]
        table += [[str(r.get(h) or "") for h in heads] for r in rows]
        return table
    try:
        import openpyxl

        from rstools.fsutil import check_office_file
        check_office_file(path)
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:
        from rstools.errorlog import workbook_problem
        raise RsidError(workbook_problem(path, exc))
    try:
        for ws in wb.worksheets:
            got = [["" if v is None else (v.strftime("%d/%m/%Y") if isinstance(v, (_dt.date, _dt.datetime))
                                           else v.strftime("%H:%M") if isinstance(v, _dt.time) else str(v))
                     for v in r] for r in ws.iter_rows(values_only=True)]
            for i, row in enumerate(got[:20]):
                if any(c.strip().lower() in ("headcode", "train id") for c in row):
                    return got[i:]
    finally:
        wb.close()
    return []


def _time(text: str) -> Optional[int]:
    m = re.fullmatch(r"(\d{1,2}):?(\d{2})(?::?(\d{2}))?([hH½])?", (text or "").strip())
    if not m:
        return None
    return int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3] or 0) + (30 if m[4] else 0)


def _days(text: str) -> frozenset:
    """A days-run code ('SX', 'SO', 'Su', 'FSX', 'MO', 'TWThO', 'MWFO'...) as weekdays (0 = Monday)."""
    from rstools.days import days_of_code
    return frozenset(days_of_code(text))


def read_list(path: str) -> List[Train]:
    """Every train row of an RSID list exported from the plan (CSV or Excel): Headcode, the days (a Days column, or
    Monday to Sunday ticked y), From and To dates, and a Full RSID column (or RSID Headcode with Business Sector)."""
    name = os.path.basename(path)
    rows = _table(path)
    if not rows:
        raise RsidError(f"No RSID list was found in '{name}'. Expected a heading row with Headcode, Days, From, "
                        "To and Full RSID columns.")
    heads = [" ".join(str(h).split()).lower() for h in rows[0]]
    col: Dict[str, int] = {}
    for role, names in COLUMNS:                 # (each name in its order: Bid/Offer Status before Status)
        for want in names:
            i = next((i for i, h in enumerate(heads) if h == want and i not in col.values()), -1)
            if i >= 0:
                col[role] = i
                break
    week = [heads.index(d) if d in heads else -1 for d in WEEKDAY_COLUMNS]
    missing = [r for r in NEEDED if r not in col]
    if "days" not in col and min(week) < 0:
        missing.append("days")
    if "full" not in col and "number" not in col:
        missing.append("full RSID")
    if missing:
        raise RsidError(f"'{name}' has no {', '.join(missing)} column, so its RSIDs could not be checked. Export the "
                        "RSID list with its Headcode, Days, From, To and Full RSID columns.")

    def cell(row: List[str], role: str) -> str:
        i = col.get(role, -1)
        return str(row[i]).strip() if 0 <= i < len(row) else ""
    out: List[Train] = []
    for n, row in enumerate(rows[1:], 2):
        train = cell(row, "train")
        first, last = _date(cell(row, "first")), _date(cell(row, "last"))
        if not train or first is None or last is None:
            continue
        if min(week) >= 0:
            days = frozenset(d for d, i in enumerate(week) if i < len(row) and str(row[i]).strip().lower()
                             in ("y", "yes", "1", "true"))
        else:
            days = _days(cell(row, "days"))
        full = cell(row, "full").upper().replace(" ", "")
        number = cell(row, "number")
        if re.fullmatch(r"[A-Z]{2}\d{6}", full):
            number = full[2:6]
        elif number.isdecimal() and len(number) <= 4:
            number = number.zfill(4)
        sector = cell(row, "sector") if "sector" in col else None
        status = cell(row, "status").upper()
        stp = cell(row, "stp").upper()[:1]
        plan = "C" if status.startswith("CA") or stp == "C" else (stp if stp and stp not in "LP" else "L")
        portion = full[6:8] if re.fullmatch(r"[A-Z]{2}\d{6}", full) else ""
        out.append(Train(train, cell(row, "uid"), days, first, last, plan, cell(row, "origin"), cell(row, "dest"),
                         _time(cell(row, "dep")), cell(row, "service"), cell(row, "category").upper(),
                         "Q" in cell(row, "chars").upper().split(), number,
                         {"01": "1", "02": "2"}.get(portion, (sector or "") if not full else ""), full, sector,
                         ref=f"row {n}"))
    return out


def read(path: str) -> List[Train]:
    """The trains of a VPT export or an RSID list, by the file's type."""
    if not os.path.isfile(path):
        raise RsidError(f"This file could not be found:\n{path}")
    if path.lower().endswith(".vpt"):
        return read_vpt(path)
    if path.lower().endswith((".csv", ".xlsx", ".xlsm")):
        return read_list(path)
    raise RsidError(f"'{os.path.basename(path)}' is not a VPT export or an RSID list (.vpt, .csv or .xlsx).")


# --------------------------------------------------------------------------------------------------- the checks
@dataclass
class Issue:
    level: str                          # ERROR or CHECK
    kind: str
    train: Train
    text: str


def days_words(days: Iterable[int]) -> str:
    """The days as planners write them: SX, SO, Su, FSX, MSX, MO, SuX (Monday to Saturday), Daily."""
    from rstools.days import code_within, only_code
    got = set(days)
    if not got:
        return "no days"
    if got == set(range(7)):
        return "Daily"
    if got == {SUNDAY}:
        return "Su"
    if got == set(range(6)):
        return "SuX"
    if SUNDAY in got:
        return only_code(got)
    return code_within(got, set(range(6)))


def _ordered(found: Sequence[Train]) -> List[Train]:
    return sorted(found, key=lambda t: (t.headcode, t.first, t.train, t.ref))


class _Running:
    """Which records run on a date: an STP record of a UID (a new train, an overlay or a cancellation) takes the
    place of the UID's LTP record on its dates."""

    def __init__(self, found: Sequence[Train]) -> None:
        self.by_uid: Dict[str, List[Train]] = defaultdict(list)
        for t in found:
            if t.uid:
                self.by_uid[t.uid].append(t)

    def on(self, t: Train, day: _dt.date) -> bool:
        if t.plan == "C" or not t.runs_on(day):
            return False
        if t.ltp:
            return not any(o is not t and not o.ltp and o.runs_on(day) for o in self.by_uid.get(t.uid, ()))
        return True

    def shared(self, a: Train, b: Train) -> List[_dt.date]:
        """The dates both run on."""
        start, end = max(a.first, b.first), min(a.last, b.last)
        if start > end or not (a.days & b.days):
            return []
        out = []
        day = start
        while day <= end:
            if day.weekday() in a.days and day.weekday() in b.days and self.on(a, day) and self.on(b, day):
                out.append(day)
            day += _dt.timedelta(days=1)
        return out


def _first_dates(dates: Sequence[_dt.date]) -> str:
    if not dates:
        return ""
    text = ", ".join(f"{d:%a %d/%m/%Y}" for d in dates[:2])
    return text + (f" and {plural(len(dates) - 2, 'more date')}" if len(dates) > 2 else "")


def check(found: Sequence[Train], earlier: Sequence[Train] = ()) -> List[Issue]:
    """Every issue with the trains' RSIDs (the module's docstring lists the checks), each train's in its order."""
    out: List[Issue] = []
    trains = [t for t in found if t.plan != "C" and t.passenger and t.brand in KNOWN]
    running = _Running(found)
    valid: List[Train] = []
    for t in trains:
        if not t.number and not t.full:
            was = _earlier_match(t, earlier)
            out.append(Issue(ERROR, "No RSID", t, "No RSID" + (f" (the earlier timetable has {was.code()})"
                                                                 if was is not None and was.number else "") + "."))
            continue
        if t.full and not re.fullmatch(r"[A-Z]{2}\d{4}0[0-2]", t.full):
            out.append(Issue(ERROR, "Not valid", t, f"{t.full} is not two letters, four digits and 00, 01 or 02."))
            continue
        if not re.fullmatch(r"\d{4}", t.number) or t.portion not in PORTION_CODE:
            out.append(Issue(ERROR, "Not valid", t, f"RSID {t.number or '-'} portion {t.portion or '-'}: the RSID "
                             "needs four digits and the portion 1, 2 or none."))
            continue
        if t.full and t.brand in BRANDS and t.full[:2] != t.brand:
            out.append(Issue(ERROR, "Wrong brand", t, f"{t.full} starts {t.full[:2]}, but service code {t.service} is "
                             f"{BRANDS[t.brand]} ({t.brand})."))
        if t.full and t.sector is not None and PORTION_CODE.get(t.sector, "") != t.full[6:]:
            out.append(Issue(ERROR, "Portion", t, f"{t.full} ends {t.full[6:]}, but its business sector is "
                             f"{t.sector or 'blank'} (blank 00, 1 01, 2 02)."))
        valid.append(t)
    out += _numbers(valid, running)
    for t in valid:
        out += _shape(t)
    out += _other_days(valid)
    if earlier:
        for t in valid:
            was = _earlier_match(t, earlier)
            if was is not None and was.number and was.number != t.number:
                out.append(Issue(CHECK, "Changed", t, f"Was {was.code()} in the earlier timetable ({was.train} "
                                 f"{days_words(was.days)}); an RSID is kept from one timetable to the next wherever "
                                 "possible."))
    order = {id(t): n for n, t in enumerate(_ordered(found))}
    return sorted(out, key=lambda i: (order.get(id(i.train), 0), i.level != ERROR, i.kind))


def _shape(t: Train) -> List[Issue]:
    """The number against the headcode's odd or even and against its brand's ranges."""
    out: List[Issue] = []
    n = int(t.number)
    last = t.headcode[-1:]
    if last.isdigit() and n % 2 != int(last) % 2:
        out.append(Issue(CHECK, "Odd or even", t, f"RSID {t.number} is {'odd' if n % 2 else 'even'}, but headcode "
                         f"{t.headcode} is {'odd' if int(last) % 2 else 'even'}."))
    r = range_of(n, t.brand)
    if r is None:
        whose = BRANDS.get(t.brand, "")
        out.append(Issue(CHECK, "Range", t, f"{t.number} is in no range for {whose or 'any GTR brand'}."))
        return out
    days = set(t.days)
    if r.days == "sun" and days - {SUNDAY}:
        out.append(Issue(CHECK, "Range", t, f"{t.number} is in a Sunday range ({r.name}), but the train runs "
                         f"{days_words(t.days)}."))
    elif r.days == "ewd" and SUNDAY in days:
        out.append(Issue(CHECK, "Range", t, f"{t.number} is in a Monday to Saturday range ({r.name}), but the train "
                         "runs on Sunday."))
    elif r.days == "monfri" and days & {5, SUNDAY}:
        out.append(Issue(CHECK, "Range", t, f"{t.number} is in a Monday to Friday range ({r.name}), but the train "
                         f"runs {days_words(t.days)}."))
    if r.kind != "ltp" and t.ltp:
        out.append(Issue(CHECK, "Range", t, f"{t.number} is in the range {KIND_WORDS[r.kind]} ({r.lo:04d} to "
                         f"{r.hi:04d}), but this is an LTP train."))
    return out


def _numbers(valid: Sequence[Train], running: _Running) -> List[Issue]:
    """Each number used once a day by a brand, or by an association's portions 1 and 2, each portion with its
    partner on every day it runs."""
    out: List[Issue] = []
    by: Dict[Tuple[str, str], List[Train]] = defaultdict(list)
    for t in valid:
        by[(t.brand, t.number)].append(t)
    for (_brand, _number), ts in sorted(by.items()):
        ts = _ordered(ts)
        for i, a in enumerate(ts):
            for b in ts[i + 1:]:
                if a.uid and a.uid == b.uid:
                    continue
                if {a.portion, b.portion} == {"1", "2"}:
                    continue
                dates = running.shared(a, b)
                if not dates:
                    continue
                q = a.q or b.q
                if a.q and not b.q:                   # (listed on the Q path, the one that may share)
                    a, b = b, a
                out.append(Issue(CHECK if q else ERROR, "Used twice", b,
                                 f"{b.code()} is also on {a.train} ({days_words(a.days)}, {a.ref}) on "
                                 f"{_first_dates(dates)}" + ("; one is a Q path, which may share its base path's "
                                                             "RSID." if q else ".")))
                a = ts[i]
        for t in ts:
            if t.portion not in ("1", "2"):
                continue
            other = "2" if t.portion == "1" else "1"
            partners = [o for o in ts if o is not t and o.portion == other]
            alone = [d for d in _dates_of(t, running) if not any(running.on(o, d) for o in partners)]
            if alone:
                out.append(Issue(ERROR, "Portion", t, f"{t.code()} is portion {t.portion}, but no train has portion "
                                 f"{other} of {t.number} on {_first_dates(alone)}."))
    return out


def _dates_of(t: Train, running: _Running) -> List[_dt.date]:
    out = []
    day = t.first
    while day <= t.last:
        if running.on(t, day):
            out.append(day)
        day += _dt.timedelta(days=1)
    return out


def _same_number(a: Train, b: Train) -> bool:
    """The two numbers match, a Sunday range's number matching another's when its last three digits do."""
    if a.number == b.number:
        return True
    ra, rb = range_of(int(a.number), a.brand), range_of(int(b.number), b.brand)
    sunday = (ra is not None and ra.days == "sun") != (rb is not None and rb.days == "sun")
    return sunday and a.number[1:] == b.number[1:]


def _other_days(valid: Sequence[Train]) -> List[Issue]:
    """Comparable trains on other days (same headcode, origin and destination, leaving within NEAR) share their
    RSID number."""
    out: List[Issue] = []
    by: Dict[Tuple[str, str, str, str], List[Train]] = defaultdict(list)
    for t in valid:
        by[(t.brand, t.headcode, t.origin, t.dest)].append(t)
    for ts in by.values():
        ts = _ordered(ts)
        for i, b in enumerate(ts):
            for a in ts[:i]:
                if a.days & b.days or a.dep is None or b.dep is None or abs(a.dep - b.dep) > NEAR:
                    continue
                if _same_number(a, b):
                    break
                out.append(Issue(CHECK, "Other days", b, f"{b.train} {days_words(b.days)} has {b.code()}, but "
                                 f"{a.train} {days_words(a.days)} (the same journey) has {a.code()}: comparable "
                                 "trains keep the same RSID on every day they run."))
                break
    return out


def _earlier_match(t: Train, earlier: Sequence[Train]) -> Optional[Train]:
    best = None
    for e in earlier:
        if (e.plan == "C" or e.headcode != t.headcode or e.origin != t.origin or e.dest != t.dest
                or not (e.days & t.days) or (e.brand and t.brand and e.brand != t.brand)):
            continue
        if t.dep is not None and e.dep is not None and abs(t.dep - e.dep) > EARLIER_NEAR:
            continue
        if best is None or (e.number and not best.number):
            best = e
    return best


# ------------------------------------------------------------------------------------------------------ the run
@dataclass
class Done:
    path: str
    summary: str
    warnings: List[str] = field(default_factory=list)
    issues: List[Issue] = field(default_factory=list)


def default_name(path: str) -> str:
    stem = os.path.splitext(os.path.basename(path))[0] if path else "[timetable]"
    return f"RSID check – {stem}"


def summary(trains: Sequence[Train], issues: Sequence[Issue]) -> str:
    need = sum(1 for t in trains if t.plan != "C" and t.passenger and t.brand in KNOWN)
    have = need - sum(1 for i in issues if i.kind == "No RSID")
    errors = sum(1 for i in issues if i.level == ERROR)
    checks = len(issues) - errors
    text = f"{have:,} of {plural(need, 'passenger train')} have an RSID"
    if errors or checks:
        from rstools.naming import nonzero
        text += "; " + nonzero([(errors, lambda n: "error" + "s" * (n != 1)), (checks, "to check")])
    else:
        text += "; no errors found"
    return text + "."


def write(path: str, src: str, trains: Sequence[Train], issues: Sequence[Issue], text: str,
          earlier: str = "", warnings: Sequence[str] = ()) -> None:
    from rstools import summarysheet
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    wb = new_workbook()

    def where(t: Train) -> List:
        return [t.train, days_words(t.days), t.first, t.last, t.origin,
                f"{t.dep // 3600:02d}:{t.dep % 3600 // 60:02d}" if t.dep is not None else "", t.dest]
    dated = {3: "dd/mm/yyyy", 4: "dd/mm/yyyy"}
    rows = [[i.level, i.kind, *where(i.train), i.train.code(), i.text] for i in issues]
    fills = {n: ("FFC7CE" if i.level == ERROR else "FFEB9C") for n, i in enumerate(issues)}
    add_sheet(wb, "RSID Issues", ["Level", "Issue", "Train", "Days", "From", "To", "Origin", "Departs",
                                  "Destination", "RSID", "What"], rows,
              [8, 12, 10, 8, 11, 11, 22, 8, 22, 12, 90], formats=dated, fills=fills,
              heading="RSID issues",
              note="Error: breaks the RSID rules (a passenger train with no RSID, one used twice on a day, a "
                   "portion with no partner, the wrong brand). Check: against the allocation rules, which an RSID "
                   "kept from before may outweigh.")
    count: Dict[int, int] = defaultdict(int)
    for i in issues:
        count[id(i.train)] += 1
    listed = [t for t in _ordered(trains) if t.plan != "C" and t.passenger]
    add_sheet(wb, "Trains", ["Train", "Days", "From", "To", "Origin", "Departs", "Destination", "Service code",
                             "Brand", "RSID", "Range", "Issues"],
              [[*where(t), t.service, t.brand, t.code(),
                (lambda r: r.name if r else "")(range_of(int(t.number), t.brand) if t.number.isdecimal() else None),
                count.get(id(t)) or None] for t in listed],
              [10, 8, 11, 11, 22, 8, 22, 11, 7, 12, 44, 8], formats=dated, heading="Every passenger train",
              note="Range: the service group the RSID number's range is for.")
    lines = [f"Checked: {os.path.basename(src)}", *([f"Earlier timetable: {os.path.basename(earlier)}"] if earlier
                                                     else []), "Found: " + text,
             "The rules are those of the Revised RSID Process from the December 2027 timetable. Until then only "
             "trains in an attach or divide need an RSID, so trains with none are expected in earlier timetables."]
    summarysheet.add(wb, "What was checked", lines + [w.removeprefix("Warning: ") for w in warnings])
    save(wb, path, "RSID Issues")


def run(path: str, earlier: str = "", out_dir: str = "", name: str = "", log: Log = lambda m: None,
        progress: Progress = lambda f, m: None) -> Done:
    """Check the RSIDs of a VPT export or RSID list (with an earlier timetable's, if given) and save the workbook
    in `out_dir` (a new file, never over another)."""
    from rstools.fsutil import output_folder, unique_stem
    progress(0.05, "Reading the trains...")
    trains = read(path)
    if not trains:
        raise RsidError(f"No trains were found in '{os.path.basename(path)}'.")
    before = read(earlier) if earlier else []
    warnings: List[str] = []
    unknown, other = _brands(trains)
    _brands(before)
    if unknown:
        warnings.append(f"Warning: {plural(unknown, 'train')} had a service code the app does not know, so "
                        "their brand was not known: their RSIDs are checked against every GTR range.")
    if other:
        log(f"Note: {plural(other, 'train')} of other operators left out.")
    progress(0.4, "Checking the RSIDs...")
    issues = check(trains, before)
    text = summary(trains, issues)
    progress(0.9, "Writing the workbook...")
    folder = output_folder(out_dir)
    stem = unique_stem(folder, name or default_name(path), (".xlsx",))
    out = os.path.join(folder, stem + ".xlsx")
    write(out, path, trains, issues, text, earlier, warnings)
    for w in warnings:
        log(w)
    progress(1.0, "Done")
    return Done(out, text, warnings, issues)
