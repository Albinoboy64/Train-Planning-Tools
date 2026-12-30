"""Checking RSIDs (Retail Service IDs) against GTR's RSID rules (the owner, 18 Dec 2026: from the December 2027
timetable every GTR passenger train is to have one; the rules are the planning team's *Revised RSID Process from
December 2027 timetable*). `rsid-check` on the command line, Timing Tools > Check RSIDs, and the STP macro
workbook's Check RSIDs (rstools/stpmacro/vba/RsidRules.bas, which takes RANGES from the data file the app writes:
data_lines).

An RSID is eight characters: the brand's code (SN, GX, TL, GN, from the train's service code), a four-digit number
and a portion code (00 for a train with no association, 01 the main portion, 02 the secondary one). Attune holds the
number in the train's RSID field and the portion in its business sector field, which the VPT export carries (the
Attune XML carries neither); an RSID list exported from the plan (CSV or Excel, with a Full RSID column) carries the
whole code. The checks:

* every passenger train has an RSID, of the right shape, starting with its own brand's code;
* the portion code matches the business sector, and a portion 01 runs each day with a 02 of the same number; with a
  VPT (which has the calls), an association's trains attach or detach somewhere, and a train that does has a
  portion;
* no number is used by two trains of a brand on the same day, other than an association's two portions and a Q path
  and its base path (the Thameslink overnight 9N01 carries 9W01's RSID; a Q path with another RSID is listed);
* the number is odd for an odd headcode and even for an even one (the process document's odd and even by direction
  follows the headcode);
* the number is in its brand's ranges, a Sunday range on Sundays only, an every-weekday range not on Sundays and a
  Monday to Friday range on weekdays only; the STP, spare and reserve ranges are listed on LTP trains;
* the train starts and ends at stations of its range's service group (the service group list, drafted by the app
  in the data folder for the planners to confirm);
* comparable trains on other days or in other date ranges (same headcode, origin and destination, leaving within
  five minutes) share the number, or a Sunday range's matching one (the same last three digits);
* STP: a change to an LTP train keeps its RSID; a train added in place of a cancelled one takes the cancelled
  train's; another new train takes the RSID of the LTP train making the same journey, or a number from the STP or
  spare ranges when there is none; a cancelled train's RSID is not used by another train on its cancelled dates;
* with an earlier timetable given, a train whose RSID changed from it (matched by headcode and ends, retimed by up to
  ten minutes, or by another headcode on the same path), and a new RSID's number against the time band of its
  departure or arrival (the appendix's tables, one band either way).

The workbook also lists every train with a suggested RSID for those with none, one row per RSID (the register) and,
with an earlier timetable, the changes since it (new, withdrawn, retimed, new headcodes, RSIDs changed): the list of
services and RSIDs, with the significant changes, that goes to Revenue Management before each LTP timetable."""
from __future__ import annotations

import datetime as _dt
import functools
import os
import re
from collections import defaultdict
from dataclasses import dataclass, field, replace
from typing import Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Set, Tuple

from rstools.plainerror import because
from rstools.naming import agree, plural

Log = Callable[[str], None]
Progress = Callable[[float, str], None]

BRANDS = {"SN": "Southern", "GX": "Gatwick Express", "TL": "Thameslink", "GN": "Great Northern"}
KNOWN = frozenset(BRANDS) | {""}        # a train's brand as checked ('' not known)
SNGX, TLGN = frozenset({"SN", "GX"}), frozenset({"TL", "GN"})
PORTION_CODE = {"": "00", "1": "01", "2": "02"}
NUMBER_FIELD, PORTION_FIELD = 35, 44    # a VPT train's RSID number and business sector (its portion)
SUNDAY = 6
DAY = 24 * 60 * 60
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
    freq: int = 30                      # the time-band table its numbers follow (15 or 30 minutes; 0 none)


def _r(lo: int, hi: int, brands: frozenset, days: str, name: str, kind: str = "ltp", freq: int = 30) -> Range:
    return Range(lo, hi, brands, days, name, kind, freq if kind == "ltp" else 0)


_GX = frozenset({"GX"})
_SN = frozenset({"SN"})
# the ranges of the Revised RSID Process (section 5), each service group's up and down halves together; a more
# particular range is listed before a wider one it lies in
RANGES: Tuple[Range, ...] = (
    _r(0, 199, _GX, "ewd", "Gatwick Express", freq=15),
    _r(6000, 6199, _GX, "sun", "Gatwick Express (Sunday)", freq=15),
    _r(200, 299, _SN, "all", "London to Brighton"),
    _r(300, 399, _SN, "ewd", "London to West Coastway via Horsham"),
    _r(6300, 6399, _SN, "sun", "London to West Coastway via Horsham (Sunday)"),
    _r(600, 699, _SN, "all", "London to West Coastway via Hove"),
    _r(700, 799, _SN, "all", "London to East Coastway"),
    _r(800, 899, _SN, "all", "London to Reigate or Gatwick via Redhill"),
    _r(900, 999, _SN, "all", "London Victoria to East Grinstead"),
    _r(1000, 1099, _SN, "all", "London Victoria to Dorking or Horsham"),
    _r(1100, 1299, _SN, "all", "London Victoria to Epsom Downs via Selhurst", freq=15),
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
    _r(4200, 4249, TLGN, "all", "Peterborough peak extras", freq=0),
    _r(4250, 4299, TLGN, "monfri", "Cambridge peak extras", freq=0),
    _r(4400, 4599, TLGN, "all", "London to Hertford North or Stevenage", freq=15),
    _r(4600, 4799, TLGN, "all", "London to Welwyn Garden City (inner)", freq=15),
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
KIND_WORDS = {"stp": "kept for STP", "spare": "kept spare for future LTP services",
              "reserve": "the long-term reserve"}


def range_of(number: int, brand: str) -> Optional[Range]:
    """The first range holding `number` for the brand (any brand's when the brand is not known)."""
    for r in RANGES:
        if r.lo <= number <= r.hi and (not brand or brand in r.brands):
            return r
    return None


# ------------------------------------------------------------------------------------------- the service groups
# Where each service group's trains start and end (the stations of the process document's service names, with
# their usual short workings), drafted for the planners to confirm: the data folder's rsid_rules\service_groups.csv
# (a range's row taken out, or with no stations, is not checked). A Sunday range takes the stations of its group.
GROUPS_FOLDER, GROUPS_FILE = "rsid_rules", "service_groups.csv"
GROUP_COLUMNS = ("Numbers", "Service group", "Stations", "Source", "Confirmed")
GROUP_SOURCE = "Drafted by the app from the RSID process document: check the stations"
_LON_S = "VIC LBG CLJ ECR"
_COAST_W = "BTN HOV WWO WRH LIT BAA BOG CCH HAV PMS PMH SOU FRM"
_TL_N = "BDM LUT LTN HPD SAC RDT KTN WHP STP BFR CRI MIL"
_GN = "KGX FPK"
GROUP_DRAFT: Tuple[Tuple[int, str], ...] = (
    (0, "VIC GTW BTN CLJ ECR TBD"),
    (200, f"{_LON_S} BTN GTW TBD HHE HRH EBN LIT"),
    (300, f"{_LON_S} HRH TBD GTW {_COAST_W}"),
    (600, f"{_LON_S} HHE EBN HGS {_COAST_W}"),
    (700, f"{_LON_S} HHE LWS EBN HGS ORE BTN WRH LIT PMS"),
    (800, f"{_LON_S} RDH REI GTW TBD"),
    (900, "VIC CLJ ECR OXT EGR"),
    (1000, "VIC CLJ SUO EPS DKG HRH"),
    (1100, "VIC CLJ BAL SRS WCY ECR SUO EPS EPD"),
    (1300, "VIC CYP NWD WCY ECR"),
    (1400, "VIC LBG SRH ECR WCY"),
    (1500, "LBG ECR OXT UCK"),
    (1600, "LBG ECR WCY SRH SUO EPS DKG"),
    (1700, "LBG CYP BKJ NWD SRS SUO"),
    (1800, "LBG TUH NWD SRS ECR SUO"),
    (1900, "LBG ECR PUR CAT TAT"),
    (6900, "PUR TAT"),
    (2000, "WFJ SPB CLJ BAL SRS ECR"),
    (2100, "EBN HGS ORE RYE AFK"),
    (2200, "BTN LWS EBN HGS ORE"),
    (2300, "BTN LWS NVH SEF"),
    (2400, f"BTN {_COAST_W}"),
    (2500, f"BTN {_COAST_W}"),
    (2600, "BTN HOV SSE WWO WRH LIT FOD BAA BOG CCH"),
    (6600, "BTN HOV"),
    (2700, "BOG BAA LIT FOD PMH"),
    (2800, "RDH TON"),
    (3000, f"{_TL_N} BTN TBD GTW HHE LBG"),
    (3100, f"{_TL_N} TBD HRH GTW LBG"),
    (7000, _TL_N),
    (7200, _TL_N),
    (3200, f"{_TL_N} SUO WIM"),
    (3300, f"{_TL_N} SUO WIM"),
    (3400, f"WGC HAT {_GN} BFR VIC SEV BMS ORP CTF"),
    (3500, f"{_TL_N} VIC ORP BMS CTF"),
    (3600, f"{_TL_N} DFD GRV RTR GLM RAI"),
    (3700, f"{_TL_N} TBD GTW BTN EGR OXT ECR SEV ORP SUO"),
    (3800, f"CBG CMB RYS LET HIT SVG {_GN} LBG TBD GTW HHE BTN HRH"),
    (3900, f"PBO HUN SNO BIW HIT SVG {_GN} LBG TBD GTW HRH"),
    (7900, f"PBO HUN SNO BIW HIT SVG {_GN}"),
    (4000, f"{_GN} CBG CMB ELY KLN"),
    (4100, f"{_GN} WGC HIT LET RYS CBG CMB"),
    (4200, f"{_GN} SVG HIT BIW SNO HUN PBO"),
    (4250, f"{_GN} HIT LET RYS CBG CMB ELY"),
    (4400, f"MOG {_GN} AAP GDH HFN WAS SVG WGC"),
    (4600, f"MOG {_GN} AAP NBA PBR HAT WGC GDH HFN"),
    (4800, f"MOG {_GN} AAP NBA PBR HAT WGC GDH HFN SVG HIT LET"),
)
_SUNDAY_OF = {6000: 0, 6300: 300, 6400: 2400, 6500: 2500, 6700: 2700, 7100: 3100}


@dataclass(frozen=True)
class Group:
    lo: int
    hi: int
    name: str
    stations: frozenset                 # CRS codes
    confirmed: bool = False


def _drafted_groups() -> List[Dict[str, str]]:
    from rstools.livefeed.stations import station_names
    name = station_names()
    by_lo = dict(GROUP_DRAFT)
    rows = []
    for r in RANGES:
        codes = by_lo.get(r.lo, by_lo.get(_SUNDAY_OF.get(r.lo, -1), ""))
        if r.kind != "ltp" or not codes:
            continue
        rows.append({"Numbers": f"{r.lo:04d}-{r.hi:04d}", "Service group": r.name,
                     "Stations": "; ".join(f"{c} {name(c).replace(' (C)', '')}".strip() for c in codes.split()),
                     "Source": GROUP_SOURCE, "Confirmed": ""})
    return rows


def groups(where: Optional[str] = None, warn: Log = lambda m: None) -> List[Group]:
    """The service groups' stations (drafted on the first run into the data folder, the planners' to change)."""
    from rstools import csvfile
    from rstools.branding import settings_dir
    path = os.path.join(where or settings_dir(), GROUPS_FOLDER, GROUPS_FILE)
    if not os.path.exists(path):
        rows = _drafted_groups()
        try:
            csvfile.write(path, GROUP_COLUMNS, rows)
        except OSError as exc:
            warn(f"Warning: the service group list could not be saved ({because(exc)}); the drafted list was used.")
    else:
        try:
            rows = csvfile.read(path, what="service group list")[1]
        except OSError as exc:
            warn(f"Warning: {exc}, so the drafted service group list was used.")
            rows = _drafted_groups()
    out = []
    for r in rows:
        m = re.fullmatch(r"\s*(\d{1,4})\s*-\s*(\d{1,4})\s*", r.get("Numbers") or "")
        codes = frozenset(c[:3].upper() for c in re.split(r"[;,]", r.get("Stations") or "")
                          if re.match(r"\s*[A-Za-z]{3}\b", c) for c in [c.strip()])
        if m and codes:
            out.append(Group(int(m[1]), int(m[2]), (r.get("Service group") or "").strip(), codes,
                             (r.get("Confirmed") or "").strip().casefold() in csvfile.YES))
    return out


def group_of(number: int, found: Sequence[Group]) -> Optional[Group]:
    return next((g for g in found if g.lo <= number <= g.hi), None)


class Places:
    """A train's origin or destination as a CRS code: a VPT's own code, a TIPLOC's station, or an RSID list's
    station name ('London Victoria (C)', 'Ashford International ASHFKY')."""

    def __init__(self) -> None:
        from rstools.statspack.loadings import crs_table
        from rstools.timetable.base import load_tiplocs
        tips, names = crs_table(), load_tiplocs()
        self.crs = set(tips)
        self.by_tiploc: Dict[str, str] = {}
        self.by_name: Dict[str, str] = {}
        for crs, ts in sorted(tips.items()):
            for t in ts:
                self.by_tiploc.setdefault(t, crs)
                if names.get(t):
                    self.by_name.setdefault(self.key(names[t]), crs)

    @staticmethod
    def key(text: str) -> str:
        words = re.sub(r"\((?:c|C)\)", " ", text).split()
        if len(words) > 1 and words[-1].isupper() and len(words[-1]) >= 4:
            words = words[:-1]                  # ('Ashford International ASHFKY': its TIPLOC)
        return re.sub(r"[^a-z0-9]", "", " ".join(words).casefold().replace("&", "and").replace("st.", "st"))

    def of(self, text: str) -> str:
        text = (text or "").strip()
        if text in self.crs:
            return text
        if text in self.by_tiploc:
            return self.by_tiploc[text]
        k = self.key(text)
        if k in self.by_name:
            return self.by_name[k]
        shorter = self.key(" ".join(text.split()[:-1])) if len(text.split()) > 1 else ""
        return self.by_name.get(shorter, "") if shorter else ""     # ('St Albans City': 'St. Albans')


def data_lines(where: Optional[str] = None) -> List[str]:
    """What the STP macro workbook's Check RSIDs needs, as its data file gives it (rstools.stpmacro.data_lines,
    tab-separated): each range ('rsid_range', lo, hi, brands as 'SN/GX', days, kind, name; 'rsid_freq', lo, its
    time-band table), each service code's operator ('rsid_service', code, operator) and the operator of the codes
    sharing their first four digits where they agree ('rsid_four', digits, operator), so the macro gives each train
    the brand _brands gives it; the service group list ('rsid_group', lo, hi, name, CRS codes); and the places as
    Places finds them ('rsid_place', 'c:' a CRS code, 't:' a TIPLOC or 'n:' a name's key, its CRS code)."""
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
    out += [f"rsid_freq\t{r.lo}\t{r.freq}" for r in RANGES]
    out += ["\t".join(("rsid_group", str(g.lo), str(g.hi), _ascii(g.name), " ".join(sorted(g.stations))))
            for g in groups(where)]
    places = Places()
    out += [f"rsid_place\tc:{c}\t{c}" for c in sorted(places.crs)]
    out += [f"rsid_place\tt:{t}\t{c}" for t, c in sorted(places.by_tiploc.items()) if _ascii(t) == t]
    out += [f"rsid_place\tn:{k}\t{c}" for k, c in sorted(places.by_name.items())]
    return out


def _ascii(text: str) -> str:
    """Text as plain ASCII for the macro's data file (accents dropped, curly quotes straightened)."""
    import unicodedata
    text = text.replace("\u2019", "'").replace("\u2018", "'").replace("\u2013", "-").replace("\t", " ")
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode("ascii")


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
    arr: Optional[int] = None           # at the destination
    joins: Optional[bool] = None        # attaches or detaches somewhere (a VPT's -U / -D; None: not known)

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


class Trains(List[Train]):
    """The trains of a file, and the rows left out or not placed on a day as a date or day code could not be read."""
    def __init__(self) -> None:
        super().__init__()
        self.no_dates: List[str] = []           # (their refs: 'row 7')
        self.no_days: List[str] = []


def unread_words(found: Sequence[Train], where: str = "") -> List[str]:
    """A warning for the rows of a file whose dates or day codes could not be read."""
    out = []
    for refs, what, then in ((getattr(found, "no_dates", []), "dates", "not checked"),
                             (getattr(found, "no_days", []), "a day code", "not checked against other trains")):
        if refs:
            more = f" and {len(refs) - 5} more" if len(refs) > 5 else ""
            out.append(f"Warning: {plural(len(refs), 'train')}{where} {agree(len(refs), 'has', 'have')} {what} the app "
                       f"cannot read ({', '.join(refs[:5])}{more}), so {agree(len(refs), 'it is', 'they are')} {then}.")
    return out


@functools.lru_cache(maxsize=4096)
def _date(text: str) -> Optional[_dt.date]:
    text = re.sub(r"[ T]00:00(:00(\.0+)?)?$", "", (text or "").strip())
    for fmt in ("%Y%m%d", "%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%b-%Y", "%d %b %Y", "%d-%b-%y"):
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
        _top, heads, legs = vpt._records(path)
    except vpt.PrintError as exc:
        raise RsidError(str(exc))
    return from_records(heads, legs)


def from_records(heads: Sequence[Sequence[str]], legs: Mapping[str, Sequence[Sequence[str]]]) -> List[Train]:
    """The trains of a VPT's records, as vpt._records gives them or as edited since (rstools.vptedit)."""
    from rstools.timetable import vpt
    out = Trains()
    for n, h in enumerate(heads, 1):
        first, last = _date(h[2]), _date(h[12])
        if first is None or last is None:
            out.no_dates.append(f"train {n}")
            continue
        try:
            dep: Optional[int] = vpt._num(h[20], "time")
            arr: Optional[int] = vpt._num(h[22], "time")
            days = vpt.days_from_bits(vpt._num(h[13], "days field"))
        except vpt.PrintError as exc:
            raise RsidError(str(exc))
        joins = any(re.search(r"-[UD]\b", r[20]) for r in legs.get(h[6], ()))
        plan = "C" if len(h) > 48 and h[48].strip().upper().startswith("CA") else h[3].strip()     # (cancelled)
        out.append(Train(h[1].strip(), h[16].strip(), days, first, last, plan,
                         h[19].strip() or h[8].strip(), h[21].strip() or h[9].strip(), dep, h[36].strip(),
                         h[34].strip(), "Q" in h[43].upper(), h[NUMBER_FIELD].strip(), h[PORTION_FIELD].strip(),
                         ref=f"train {n}",
                         arr=arr, joins=joins))
    return out


# an RSID list's columns: (role, headings it may have, lower case)
COLUMNS = (("full", ("full rsid", "rsid (full)", "retail service id")), ("number", ("rsid headcode", "rsid")),
           ("sector", ("business sector", "portion", "red star")), ("train", ("headcode", "train id", "train")),
           ("uid", ("tsdb uid", "uid", "train uid")), ("days", ("days", "days run")),
           ("first", ("from", "valid from", "start date")), ("last", ("to", "valid to", "end date")),
           ("origin", ("origin",)), ("dest", ("destination",)), ("dep", ("work dep", "dep", "departure")),
           ("arr", ("work arr", "arr", "arrival")),
           ("service", ("service", "service code")), ("category", ("train category", "category")),
           ("chars", ("operating chars", "operating characteristics")), ("status", ("bid/offer status", "status")),
           ("stp", ("stp indicator", "stp", "plan type")))
WEEKDAY_COLUMNS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
NEEDED = ("train", "first", "last")
HEADINGS = {"train": "Headcode", "first": "From", "last": "To", "days": "Days", "full": "Full RSID"}


def _table(path: str) -> List[List[str]]:
    """The rows of a CSV or the first sheet of an Excel workbook with a Headcode heading, as text."""
    name = os.path.basename(path)
    if path.lower().endswith(".csv"):
        from rstools import csvfile
        try:
            heads, rows = csvfile.raw(path, "CSV_MAX_BYTES", "RSID list")
        except OSError as exc:
            raise RsidError(f"'{name}' could not be read ({because(exc)}).")
        if not heads:
            raise RsidError(f"'{name}' is empty, or its text could not be read. Open it in Excel, save it as a CSV "
                            "and try again.")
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
        missing.append("full")
    if missing:
        lacks = " or ".join(HEADINGS[r] for r in missing)              # (as the heading row names them)
        raise RsidError(f"'{name}' has no {lacks} column, so its RSIDs could not be checked. Export the "
                        "RSID list with its Headcode, Days, From, To and Full RSID columns.")

    def cell(row: List[str], role: str) -> str:
        i = col.get(role, -1)
        return str(row[i]).strip() if 0 <= i < len(row) else ""
    out = Trains()
    for n, row in enumerate(rows[1:], 2):
        train = cell(row, "train")
        if not train:
            continue
        first, last = _date(cell(row, "first")), _date(cell(row, "last"))
        if first is None or last is None:
            out.no_dates.append(f"row {n}")
            continue
        days: frozenset = frozenset()
        if min(week) >= 0:
            days = frozenset(d for d, i in enumerate(week) if i < len(row) and str(row[i]).strip().lower()
                             in ("y", "yes", "1", "true"))
        if not days:            # (an export can leave every day column 'n' on a train run on some weekdays: MTWO)
            days = _days(cell(row, "days"))
        if not days:
            out.no_days.append(f"row {n}")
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
                         ref=f"row {n}", arr=_time(cell(row, "arr"))))
    return out


def read(path: str) -> List[Train]:
    """The trains of a VPT export or an RSID list, by the file's type."""
    if not os.path.isfile(path):
        from rstools.fsutil import no_file
        raise RsidError(no_file(path))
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


@dataclass
class Context:
    """What the checks use beside the trains: the service groups' stations and each train's ends as CRS codes."""
    groups: Sequence[Group] = ()
    places: Optional[Places] = None
    codes: Dict[str, str] = field(default_factory=dict)

    def code(self, place: str) -> str:
        """A place as a CRS code where it is a station, else as written (upper case)."""
        got = self.codes.get(place)
        if got is None:
            got = (self.places.of(place) if self.places is not None else "") or place.strip().upper()
            self.codes[place] = got
        return got

    def at(self, t: Train) -> Tuple[str, str]:
        return self.code(t.origin), self.code(t.dest)


@dataclass
class Before:
    """A train's match in the earlier timetable: `how` 'same', 'retimed' (the same headcode, leaving at another
    time) or 'headcode' (another headcode on the same path)."""
    train: Train
    how: str


def check(found: Sequence[Train], earlier: Sequence[Train] = (), ctx: Optional[Context] = None) -> List[Issue]:
    """Every issue with the trains' RSIDs (the module's docstring lists the checks), each train's in its order."""
    ctx = ctx or Context()
    found = _ordered(found)                     # (one order for every rule, as the macro walks them)
    out: List[Issue] = []
    trains = [t for t in found if t.plan != "C" and t.passenger and t.brand in KNOWN]
    running = _Running(found)
    matched = match_earlier(found, earlier, ctx) if earlier else {}
    valid: List[Train] = []
    for t in trains:
        if not t.number and not t.full:
            was = matched.get(id(t))
            out.append(Issue(ERROR, "No RSID", t, "No RSID" + (f" (the earlier timetable has {was.train.code()})"
                                                                 if was is not None and was.train.number else "")
                             + "."))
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
        out += _group(t, ctx)
    out += _other_days(valid)
    out += _associations(valid, running)
    out += _q_paths(valid)
    out += _stp(found, valid, running, ctx)
    out += _reused(found, valid, running, ctx)
    for t in valid:
        was = matched.get(id(t))
        if was is not None and was.train.number and not _same_number(was.train, t):
            out.append(Issue(CHECK, "Changed", t, f"Was {was.train.code()} in the earlier timetable "
                             f"({was.train.train} {days_words(was.train.days)}); an RSID is kept from one timetable "
                             "to the next wherever possible, even when the train is retimed or its headcode "
                             "changes."))
        elif earlier and (was is None or not was.train.number):
            out += _band(t)
    order = {id(t): n for n, t in enumerate(_ordered(found))}
    return sorted(out, key=lambda i: (order.get(id(i.train), 0), i.level != ERROR, i.kind))


def _shape(t: Train) -> List[Issue]:
    """The number against the headcode's odd or even and against its brand's ranges."""
    out: List[Issue] = []
    n = int(t.number)
    last = t.headcode[-1:]
    if last.isdecimal() and n % 2 != int(last) % 2:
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


def _group(t: Train, ctx: Context) -> List[Issue]:
    """The train starts and ends at stations of the service group its number's range is for."""
    r = range_of(int(t.number), t.brand)
    g = group_of(int(t.number), ctx.groups) if r is not None and r.kind == "ltp" else None
    if g is None:
        return []
    ends = ctx.at(t)
    off = [(name, crs) for name, crs in zip((t.origin, t.dest), ends) if crs not in g.stations]
    if not off or any(len(crs) != 3 for _n, crs in off):        # (a place with no station code: not known)
        return []
    names = " and ".join(dict.fromkeys(n for n, _c in off))
    return [Issue(CHECK, "Service group", t, f"{t.number} is in the range for {g.name} ({g.lo:04d} to {g.hi:04d}), "
                  f"but {names} {'is' if len(set(off)) == 1 else 'are'} not among that service group's stations in "
                  "the service group list.")]


def _is_base(q: Train, o: Train) -> bool:
    """`o` is the base path a Q path `q` stands in for: not a Q path itself, of the same brand, its headcode ending
    in the same two characters (9W01 for 9N01), on some of the same days, leaving within an hour and a half."""
    return (not o.q and o.brand == q.brand and o.headcode[2:] == q.headcode[2:] and bool(o.days & q.days)
            and (o.dep is None or q.dep is None or abs(o.dep - q.dep) <= 90 * 60))


def _after_midnight(a: Train, b: Train) -> bool:
    """`b` leaves after midnight in the night `a`, which left before it, is still running: an association's other
    portion on the next date."""
    if a.dep is None or a.arr is None or b.dep is None:
        return False
    return b.dep % DAY <= a.arr % DAY < a.dep % DAY


def _alone(t: Train, partners: Sequence[Train], running: _Running, first: _dt.date, last: _dt.date) -> List[_dt.date]:
    """The dates portion `t` runs with none of `partners` (the number's other portion), on that date or across
    midnight. A partner that would run the night before the file's first date or after its last is not missed."""
    night = [(o, _dt.timedelta(days=1)) for o in partners if _after_midnight(t, o)]
    night += [(o, _dt.timedelta(days=-1)) for o in partners if _after_midnight(o, t)]
    return [d for d in _dates_of(t, running) if not any(running.on(o, d) for o in partners)
            and not any(not first <= d + step <= last or running.on(o, d + step) for o, step in night)]


def _numbers(valid: Sequence[Train], running: _Running) -> List[Issue]:
    """Each number used once a day by a brand, or by an association's portions 1 and 2, each portion with its
    partner on every day it runs. A Q path shares its base path's number."""
    out: List[Issue] = []
    first = min((t.first for t in valid), default=_dt.date.min)
    last = max((t.last for t in valid), default=_dt.date.max)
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
                if (a.q and _is_base(a, b)) or (b.q and _is_base(b, a)):
                    continue
                dates = running.shared(a, b)
                if not dates:
                    continue
                q = a.q or b.q
                if a.q and not b.q:                   # (listed on the Q path, the one that may share)
                    a, b = b, a
                out.append(Issue(CHECK if q else ERROR, "Used twice", b,
                                 f"{b.code()} is also on {a.train} ({days_words(a.days)}, {a.ref}) on "
                                 f"{_first_dates(dates)}" + ("; a Q path shares only its base path's RSID." if q
                                                             else ".")))
                a = ts[i]
        for t in ts:
            if t.portion not in ("1", "2"):
                continue
            other = "2" if t.portion == "1" else "1"
            partners = [o for o in ts if o is not t and o.portion == other]
            alone = _alone(t, partners, running, first, last)
            if alone:
                out.append(Issue(ERROR, "Portion", t, f"{t.code()} is portion {t.portion}, but no train has portion "
                                 f"{other} of {t.number} on {_first_dates(alone)}."))
    return out


def _associations(valid: Sequence[Train], running: _Running) -> List[Issue]:
    """With the plan's calls known (a VPT), an association's portions 01 and 02 attach or detach somewhere, and a
    train that attaches or detaches has a portion."""
    out: List[Issue] = []
    by: Dict[Tuple[str, str], List[Train]] = defaultdict(list)
    for t in valid:
        if t.portion in ("1", "2"):
            by[(t.brand, t.number)].append(t)
    for ts in by.values():
        if all(t.joins is False for t in ts):
            t = _ordered(ts)[0]
            out.append(Issue(CHECK, "Association", t, f"{t.code()} is portion {t.portion} of an association, but "
                             f"no train with RSID {t.number} attaches or detaches in the plan (no -U or -D)."))
    for t in valid:
        if t.joins and not t.portion:
            out.append(Issue(CHECK, "Association", t, f"{t.train} attaches or detaches in the plan (-U or -D), but "
                             f"{t.code()} has no portion: the trains of an attach or divide share a number, with "
                             "portions 01 and 02 (business sector 1 and 2)."))
    return out


def _q_paths(valid: Sequence[Train]) -> List[Issue]:
    """A Q path carries the RSID of its base path (the Thameslink overnight 9N01 that of 9W01)."""
    out: List[Issue] = []
    by_end: Dict[Tuple[str, str], List[Train]] = defaultdict(list)
    for t in valid:
        if not t.q:
            by_end[(t.brand, t.headcode[2:])].append(t)
    for q in valid:
        if not q.q:
            continue
        bases = [o for o in by_end.get((q.brand, q.headcode[2:]), ()) if _is_base(q, o)]
        if bases and not any(o.number == q.number for o in bases):
            o = min(bases, key=lambda o: abs((o.dep or 0) - (q.dep or 0)))
            out.append(Issue(CHECK, "Q path", q, f"{q.train} is a Q path of {o.train} ({days_words(o.days)}), which "
                             f"has {o.code()}: a Q path carries its base path's RSID."))
    return out


def _like(a: Train, b: Train, ctx: Context, within: int) -> bool:
    """`b` makes the same journey as `a`: the same ends, or one of them with the same headcode, leaving within
    `within` seconds (any time when either time is not known)."""
    ea, eb = ctx.at(a), ctx.at(b)
    near = a.dep is None or b.dep is None or abs(a.dep - b.dep) <= within
    return near and (ea == eb or (a.headcode == b.headcode and (ea[0] == eb[0] or ea[1] == eb[1])))


def _in_place_of(o: Train, t: Train, ctx: Context) -> bool:
    """`t` could run in place of `o`: one of its ends the same, leaving within an hour (a similar path and
    origin or destination, as the process document has it)."""
    eo, et = ctx.at(o), ctx.at(t)
    near = o.dep is None or t.dep is None or abs(o.dep - t.dep) <= 60 * 60
    return near and (eo[0] == et[0] or eo[1] == et[1])


def _cancelled(found: Sequence[Train]) -> List[Tuple[Train, Train]]:
    """Each cancellation with the LTP train it cancels (of the same UID, on some of the same days)."""
    ltp: Dict[str, List[Train]] = defaultdict(list)
    for t in found:
        if t.ltp and t.uid:
            ltp[t.uid].append(t)
    out = []
    for c in found:
        if c.plan == "C":
            o = next((o for o in ltp.get(c.uid, ()) if o.days & c.days and o.first <= c.last and c.first <= o.last),
                     None)
            if o is not None:
                out.append((c, o))
    return out


def _cancelled_dates(c: Train, o: Train) -> List[_dt.date]:
    out = []
    day = max(c.first, o.first)
    while day <= min(c.last, o.last):
        if c.runs_on(day) and o.runs_on(day):
            out.append(day)
        day += _dt.timedelta(days=1)
    return out


def _stp(found: Sequence[Train], valid: Sequence[Train], running: _Running, ctx: Context) -> List[Issue]:
    """An STP change keeps its LTP train's RSID; a train added in place of a cancelled one takes the cancelled
    train's; another new train takes the RSID of the LTP train it is like, or a number from the STP or spare
    ranges when it is genuinely new."""
    out: List[Issue] = []
    ltp: Dict[str, List[Train]] = defaultdict(list)
    for t in found:
        if t.ltp and t.uid and t.passenger:
            ltp[t.uid].append(t)
    gone = [(c, o, _cancelled_dates(c, o)) for c, o in _cancelled(found)]
    ltp_trains = [t for t in valid if t.ltp]
    for t in valid:
        if t.ltp:
            continue
        own = [o for o in ltp.get(t.uid, ()) if o.days & t.days and o.first <= t.last and t.first <= o.last]
        if own:
            o = own[0]
            if o.number and not _same_number(o, t):
                out.append(Issue(CHECK, "STP", t, f"{t.code()}, but the LTP train it changes ({o.train} "
                                 f"{days_words(o.days)}, {o.ref}) has {o.code()}: an STP change keeps the LTP "
                                 "train's RSID."))
            continue
        dates = set(_dates_of(t, running))
        replaces = [(o, sorted(dates.intersection(d))) for c, o, d in gone
                    if o.number and dates.intersection(d) and _in_place_of(o, t, ctx)]
        if replaces:
            if not any(o.number == t.number for o, _d in replaces):
                o, d = replaces[0]
                out.append(Issue(CHECK, "STP", t, f"{t.code()}, but it runs in place of {o.train} ({o.code()}), "
                                 f"cancelled on {_first_dates(d)}: a train added in place of a cancelled one takes "
                                 "its RSID."))
            continue
        like = [o for o in ltp_trains if o.brand == t.brand and _like(o, t, ctx, EARLIER_NEAR)]
        if like:
            if not any(_same_number(o, t) for o in like):
                o = like[0]
                out.append(Issue(CHECK, "STP", t, f"{t.code()}, but it makes the same journey as LTP train {o.train} "
                                 f"({days_words(o.days)}), which has {o.code()}: an STP train takes the RSID of the "
                                 "LTP train it matches."))
            continue
        r = range_of(int(t.number), t.brand)
        if r is not None and r.kind == "ltp":
            stp = next((s for s in RANGES if s.kind == "stp" and t.brand in s.brands), None)
            where = f"the STP range ({stp.lo:04d} to {stp.hi:04d}) or a spare range" if stp else "an STP range"
            out.append(Issue(CHECK, "STP", t, f"{t.number} is in the LTP range for {r.name}, but no LTP train makes "
                             f"this journey: a genuinely new STP train takes a number from {where}."))
    return out


def _reused(found: Sequence[Train], valid: Sequence[Train], running: _Running, ctx: Context) -> List[Issue]:
    """A cancelled train's RSID is not used by another train on its cancelled dates, other than by a train running
    in its place (one of its ends the same, leaving within an hour)."""
    out: List[Issue] = []
    by: Dict[Tuple[str, str], List[Train]] = defaultdict(list)
    for t in valid:
        by[(t.brand, t.number)].append(t)
    for c, o, dates in ((c, o, _cancelled_dates(c, o)) for c, o in _cancelled(found)):
        number = c.number or o.number
        for t in by.get((o.brand, number), ()):
            if t is o or (t.uid and t.uid == o.uid):
                continue
            if _in_place_of(o, t, ctx):
                continue
            on = [d for d in dates if running.on(t, d)]
            if on:
                out.append(Issue(CHECK, "Reused", t, f"{t.code()} is {o.train}'s RSID, and {o.train} is cancelled on "
                                 f"{_first_dates(on)}: a cancelled train's RSID is not used again on its day other "
                                 "than by the train running in its place."))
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
    if not (a.number.isdecimal() and b.number.isdecimal()):
        return False
    ra, rb = range_of(int(a.number), a.brand), range_of(int(b.number), b.brand)
    sunday = (ra is not None and ra.days == "sun") != (rb is not None and rb.days == "sun")
    return sunday and a.number[1:] == b.number[1:]


def _overlap(a: Train, b: Train) -> bool:
    """The two run on some of the same dates (some of the same days, in date ranges that overlap)."""
    return bool(a.days & b.days) and a.first <= b.last and b.first <= a.last


def _kin(trains: Sequence[Train], ctx: Context) -> Dict[int, List[Tuple[Train, str]]]:
    """The trains whose number each should have, by id, the first the surest, and why: an STP change its LTP train's, a
    Q path its base path's, and a new train that of the cancelled one it runs in place of (the STP and Q path checks'
    rules)."""
    ltp: Dict[str, List[Train]] = defaultdict(list)
    ends: Dict[Tuple[str, str], List[Train]] = defaultdict(list)
    runs = [t for t in trains if t.plan != "C" and t.passenger]
    for t in runs:
        if t.ltp and t.uid:
            ltp[t.uid].append(t)
        if not t.q:
            ends[(t.brand, t.headcode[2:])].append(t)
    gone = [(o, set(_cancelled_dates(c, o))) for c, o in _cancelled(trains) if o.passenger]
    out: Dict[int, List[Tuple[Train, str]]] = {}
    for t in runs:
        own = [(o, "Its LTP train") for o in ltp.get(t.uid, ()) if not t.ltp and _overlap(o, t)]
        if not own and t.q:
            bases = [o for o in ends[(t.brand, t.headcode[2:])] if _is_base(t, o) and not (o.uid and o.uid == t.uid)]
            bases.sort(key=lambda o: (not _overlap(o, t), abs((o.dep or 0) - (t.dep or 0))))
            own = [(o, "Its base path") for o in bases]
        if not own and not t.ltp:
            own = [(o, "The cancelled train it runs in place of") for o, dates in gone
                   if o.brand == t.brand and any(t.runs_on(d) for d in dates) and _in_place_of(o, t, ctx)]
        if own:
            out[id(t)] = own
    return out


def _clash(a: Train, b: Train, kin: Mapping[int, Sequence[Tuple[Train, str]]]) -> bool:
    """The two run on some of the same dates and neither stands for the other (an STP change and its LTP train, a Q
    path and its base), so only as an association's two portions can they have one number."""
    return (_overlap(a, b) and not (a.uid and a.uid == b.uid)
            and not any(o is b for o, _why in kin.get(id(a), ())) and not any(o is a for o, _why in kin.get(id(b), ())))


def _other_days(valid: Sequence[Train]) -> List[Issue]:
    """Comparable trains on other days or in other date ranges (same headcode, origin and destination, leaving
    within NEAR) share their RSID number."""
    out: List[Issue] = []
    by: Dict[Tuple[str, str, str, str], List[Train]] = defaultdict(list)
    for t in valid:
        by[(t.brand, t.headcode, t.origin, t.dest)].append(t)
    for ts in by.values():
        ts = _ordered(ts)
        for i, b in enumerate(ts):
            for a in ts[:i]:
                if _overlap(a, b) or a.dep is None or b.dep is None or abs(a.dep - b.dep) > NEAR:
                    continue
                if a.ltp != b.ltp:
                    continue                            # (an STP train: the STP check's)
                if _same_number(a, b):
                    break
                when = (days_words(a.days) if not a.days & b.days
                        else f"{a.first:%d/%m/%Y} to {a.last:%d/%m/%Y}")
                out.append(Issue(CHECK, "Other days", b, f"{b.train} {days_words(b.days)} has {b.code()}, but "
                                 f"{a.train} {when} (the same journey) has {a.code()}: comparable trains keep the "
                                 "same RSID on every day and in every date range they run."))
                break
    return out


def match_earlier(found: Sequence[Train], earlier: Sequence[Train], ctx: Context) -> Dict[int, Before]:
    """Each passenger train's match in the earlier timetable (by id): the same headcode between the same ends,
    leaving within EARLIER_NEAR (retimed when it leaves at another time); else another headcode on the same path
    (the same ends, leaving within two minutes). Of records as near (a train in two date ranges leaving at the same
    time, each with its own RSID), the one of the same dates is its own, else the one with its RSID."""
    by_ends: Dict[Tuple[str, str], List[Train]] = defaultdict(list)
    for e in earlier:
        if e.plan != "C" and e.passenger:
            by_ends[ctx.at(e)].append(e)
    out: Dict[int, Before] = {}
    for t in found:
        if t.plan == "C" or not t.passenger:
            continue
        cands = [e for e in by_ends.get(ctx.at(t), ()) if e.days & t.days
                 and not (e.brand and t.brand and e.brand != t.brand)]

        def gap(e: Train, t: Train = t) -> int:
            return 0 if t.dep is None or e.dep is None else abs(t.dep - e.dep)

        def order(e: Train, t: Train = t) -> Tuple:
            return (gap(e, t), not e.number, (e.first, e.last) != (t.first, t.last),
                    not (e.number and t.number and _same_number(e, t)))
        same = sorted((e for e in cands if e.headcode == t.headcode and gap(e) <= EARLIER_NEAR), key=order)
        if same:
            out[id(t)] = Before(same[0], "same" if gap(same[0]) < 60 else "retimed")
            continue
        path = sorted((e for e in cands if gap(e) <= 120), key=order)
        if path:
            out[id(t)] = Before(path[0], "headcode")
    return out


def band_number(secs: int, freq: int, odd: bool) -> int:
    """The time-band number of the process document's appendix for a time (seconds after midnight): the
    30-minute table 02:00 2 (odd 1) up to 01:30 96 (95); the 15-minute table 02:00 0 (odd 1), half-hourly to
    05:00 12 (13), then every quarter-hour to 01:45 178 (179)."""
    m = (secs // 60 - 120) % 1440
    if freq == 30:
        even = 2 + 2 * (m // 30)
        return even - 1 if odd else even
    even = 2 * (m // 30) if m < 180 else 12 + 2 * ((m - 180) // 15)
    return even + 1 if odd else even


def _band(t: Train) -> List[Issue]:
    """A new RSID's number against the time band of its departure or arrival (one band either way)."""
    n = int(t.number)
    r = range_of(n, t.brand)
    if r is None or r.kind != "ltp" or not r.freq:
        return []
    times = [s for s in (t.dep, t.arr) if s is not None]
    if not times:
        return []
    fits = [band_number(s, r.freq, bool(n % 2)) for s in times]
    if any(abs((n - r.lo) - f) <= 2 for f in fits):
        return []
    want = " or ".join(dict.fromkeys(f"{r.lo + f:04d}" for f in fits))
    return [Issue(CHECK, "Time band", t, f"{t.number} is new since the earlier timetable, and the time bands for "
                  f"{r.name} give {want} for its departure or arrival time. A new RSID follows the time band where "
                  "practical.")]


# ------------------------------------------------------------------------------------------------------ the run
@dataclass
class Done:
    path: str
    summary: str
    warnings: List[str] = field(default_factory=list)
    issues: List[Issue] = field(default_factory=list)
    vpt: str = ""                       # the copy of the VPT with the RSIDs filled in, when asked for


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


def _fits_days(r: Range, days: frozenset) -> bool:
    if r.days == "sun":
        return days == {SUNDAY}
    if r.days == "ewd":
        return SUNDAY not in days
    if r.days == "monfri":
        return not days & {5, SUNDAY}
    return True


LONDON = frozenset({"VIC", "LBG", "CHX", "BFR", "CTK", "CST", "KGX", "STP", "MOG"})     # a band's London ends
SHARED = 5 * 60                     # trains between the same ends on other days within this share a new number
CHANGED_END = 30 * 60               # a train with one end changed leaves within this of its earlier timetable's
SAME_TRAIN = 15 * 60                # a headcode leaving within this on other days is one train, whatever runs nearer


def _band_time(t: Train, ctx: Context) -> Optional[int]:
    """The time a new number's band goes by: its arrival for a train towards London, else its departure."""
    start, end = ctx.at(t)
    return t.arr if end in LONDON and start not in LONDON and t.arr is not None else t.dep


def suggest(trains: Sequence[Train], issues: Sequence[Issue], matched: Dict[int, Before], ctx: Context,
            earlier: Sequence[Train] = (), why: Optional[Dict[int, str]] = None,
            kin: Optional[Mapping[int, Sequence[Tuple[Train, str]]]] = None) -> Dict[int, str]:
    """An RSID for each passenger train with none (or one not valid), by id: the earlier timetable's when the train
    matches one there and no other train uses it on those days; else the one the same journey has on other days (or
    its other portion has); an STP change, a Q path or a train in place of a cancelled one takes that train's (`kin`,
    worked out when not given); else the one its headcode has in the `earlier` timetable, one end changed; for a new STP
    train the next free number of its brand's STP range; else a service group whose stations hold both its ends and
    whose days fit (the one most trains of its class and letter are in), at its time band, odd or even as its
    headcode, or the nearest number to it its brand does not use. A train's versions for other days and dates
    (_versions) take one number, a Sunday range's number the same last three digits (_for_days); a range with none
    left gives one used on other days only, as a number need only be a train's own on the day. `why`, when given, is
    filled with where each came from, by id."""
    why = {} if why is None else why
    kin = _kin(trains, ctx) if kin is None else kin
    need = {id(i.train) for i in issues if i.kind in ("No RSID", "Not valid")}
    used: Dict[str, Set[int]] = defaultdict(set)
    for t in trains:
        if t.number.isdecimal() and id(t) not in need:
            used[t.brand].add(int(t.number))
    out: Dict[int, str] = {}
    holders: Dict[Tuple[str, int], List[Train]] = defaultdict(list)
    journeys: Dict[Tuple[str, str, str], List[Tuple[Train, int]]] = defaultdict(list)
    letters: Dict[Tuple[str, str, str], int] = defaultdict(int)     # (brand, '1H', range) -> its trains
    heads: Dict[Tuple[str, str], List[Train]] = defaultdict(list)
    for e in earlier:
        if e.plan != "C" and e.passenger and e.number.isdecimal():
            heads[(e.brand, e.headcode)].append(e)
            used[e.brand].add(int(e.number))        # (a number just given up is not another train's new one)

    def take(t: Train, n: int) -> None:
        used[t.brand].add(n)
        holders[(t.brand, n)].append(t)
        journeys[(t.brand, t.origin, t.dest)].append((t, n))
        r = range_of(n, t.brand)
        if r is not None:
            letters[(t.brand, t.headcode[:2], r.name)] += 1

    def clear(t: Train, n: int) -> bool:
        return not any(_clash(x, t, kin) and not pair(x, t) for x in holders[(t.brand, n)])

    def free(t: Train, n: int) -> bool:
        r = range_of(n, t.brand)
        return (r is None or _fits_days(r, t.days)) and clear(t, n)

    def pair(a: Train, b: Train) -> bool:
        return {a.portion, b.portion} == {"1", "2"}

    def new(t: Train, start: int, lo: int, hi: int) -> Optional[int]:
        """The number for `t` nearest `start`: one its brand uses for nothing, for `t` or its versions still to be
        given one; else one it uses only on days none of them run; else on days `t` does not."""
        others = [o for o in close[id(t)] if id(o) not in out]
        theirs = {n: [(o, m) for o in others for m in [_for_days(n, o)] if m is not None] for n in range(lo, hi + 1)}
        gone = used[t.brand]
        for fits in (lambda n: n not in gone and not any(m in gone for _o, m in theirs[n]),
                     lambda n: n not in gone,
                     lambda n: clear(t, n) and all(clear(o, m) for o, m in theirs[n]),
                     lambda n: clear(t, n)):
            n = _nearest(start, lo, hi, fits)
            if n is not None:
                return n
        return None
    for t in trains:
        if id(t) not in need and t.number.isdecimal() and t.plan != "C":
            take(t, int(t.number))
    left = []
    for t in _ordered(trains):                          # (the earlier timetable's numbers first: they are kept)
        if id(t) not in need or t.brand not in BRANDS:
            continue
        was = matched.get(id(t))
        n = int(was.train.number) if was is not None and was.train.number.isdecimal() else None
        if n is None or not clear(t, n):
            left.append(t)
            continue
        take(t, n)
        out[id(t)] = f"{t.brand}{n:04d}{PORTION_CODE.get(t.portion, '00')}"
        why[id(t)] = "Earlier timetable"
    close, far = _versions([t for t in trains if t.brand in BRANDS and t.plan != "C" and t.passenger], ctx)
    waiting = {id(t): i for i, t in enumerate(left)}

    def turn(t: Train) -> Tuple[int, int, int]:
        """In the order of the time bands, from 02:00, so each new number is as near its own band as it can be, a
        train's versions one after another at the time of the one run on most days."""
        lead = min((o for o in [t, *close[id(t)]] if id(o) in waiting), key=lambda o: (-len(o.days), waiting[id(o)]))
        return ((_band_time(lead, ctx) or 0) - 2 * 60 * 60) % DAY, waiting[id(lead)], -len(t.days)

    def last(t: Train, least: int = 0) -> int:
        """How many trains its number hangs on: those with one of their own first."""
        return least if least > 2 else max((last(o, least + 1) for o, _why in kin.get(id(t), ())), default=least)
    left.sort(key=lambda t: (last(t), turn(t)))

    def number(o: Train, t: Train) -> Optional[int]:
        """The number `o` has or has been given, as `t` could have it."""
        has = out[id(o)][2:6] if id(o) in out else "" if id(o) in need else o.number
        m = _for_days(int(has), t) if has.isdecimal() else None
        return m if m is not None and free(t, m) else None

    def version(t: Train, among: Sequence[Train]) -> Optional[int]:
        return next((m for o in among if o.ltp == t.ltp and (m := number(o, t)) is not None), None)

    def twin(t: Train) -> Optional[int]:
        """The number of the LTP train a new STP train makes the journey of, on other days."""
        return None if t.ltp else next((m for o in plans[t.brand] if _like(o, t, ctx, EARLIER_NEAR)
                                        and (m := number(o, t)) is not None), None)
    plans: Dict[str, List[Train]] = defaultdict(list)
    for t in trains:
        if t.ltp and t.passenger:
            plans[t.brand].append(t)

    def journey(t: Train) -> Optional[int]:
        """Another train's between the same ends at about the same time (its own headcode's first)."""
        for o, m in sorted(journeys[(t.brand, t.origin, t.dest)], key=lambda j: j[0].headcode != t.headcode):
            if o.ltp == t.ltp and (pair(o, t) or not _overlap(o, t)) and free(t, m) \
                    and o.dep is not None and t.dep is not None and abs(o.dep - t.dep) <= SHARED \
                    and (o.headcode == t.headcode or o.headcode[-1:].isdecimal() and t.headcode[-1:].isdecimal()
                         and int(o.headcode[-1]) % 2 == int(t.headcode[-1]) % 2):
                return m
        return None
    for t in left:
        portion = PORTION_CODE.get(t.portion, "00")
        same = next((m for m in (version(t, close[id(t)]), journey(t), version(t, far[id(t)]), twin(t))
                     if m is not None), None)
        source = "The same journey on other days"
        theirs = [(m, says) for o, says in kin.get(id(t), ()) if (m := number(o, t)) is not None]
        if theirs and same not in [m for m, _says in theirs]:
            same, source = theirs[0]
        if same is not None:
            take(t, same)
            out[id(t)] = f"{t.brand}{same:04d}{portion}"
            why[id(t)] = source
            continue
        near = [e for e in heads[(t.brand, t.headcode)] if t.dep is not None and e.dep is not None
                and abs(e.dep - t.dep) <= CHANGED_END and free(t, int(e.number))
                and (ctx.at(e)[0] == ctx.at(t)[0] or ctx.at(e)[1] == ctx.at(t)[1])]
        if near and t.ltp:
            e = min(near, key=lambda e: (ctx.at(e) != ctx.at(t), not e.days & t.days, abs((e.dep or 0) - (t.dep or 0))))
            take(t, int(e.number))
            out[id(t)] = f"{t.brand}{int(e.number):04d}{portion}"
            why[id(t)] = "Earlier timetable, start, end or days changed"
            continue
        odd = t.headcode[-1:].isdecimal() and int(t.headcode[-1]) % 2 == 1
        if t.ltp:
            ends = ctx.at(t)
            fit = [g for g in ctx.groups if ends[0] in g.stations and ends[1] in g.stations
                   for r in [range_of(g.lo, t.brand)] if r is not None and r.kind == "ltp" and _fits_days(r, t.days)]
            # (a Sunday range first for a Sunday train, then the group most trains of its class and letter are in)
            fit.sort(key=lambda g: (t.days == {SUNDAY} and g.lo < 6000,
                                    -letters[(t.brand, t.headcode[:2], _name(g, t))]))
            when, n = _band_time(t, ctx), None
            for r in [r for g in fit for r in [range_of(g.lo, t.brand)] if r is not None]:
                n = new(t, r.lo + (band_number(when, r.freq, odd) if r.freq and when is not None else int(odd)),
                        r.lo, r.hi)
                if n is not None:
                    break
        else:
            stp = next((s for s in RANGES if s.kind == "stp" and t.brand in s.brands), None)
            n = new(t, stp.lo + int(odd), stp.lo, stp.hi) if stp is not None else None
        if n is not None:
            take(t, n)
            out[id(t)] = f"{t.brand}{n:04d}{portion}"
            why[id(t)] = "New, by its time band" if t.ltp else "New, from the STP range"
    return out


def _name(g: Group, t: Train) -> str:
    r = range_of(g.lo, t.brand)
    return r.name if r is not None else ""


def _nearest(start: int, lo: int, hi: int, fits: Callable[[int], bool]) -> Optional[int]:
    """The number nearest `start` in the range, of its odd or even, that `fits` (the later of two as near)."""
    return next((n for n in sorted(range(lo + (start - lo) % 2, hi + 1, 2), key=lambda n: (abs(n - start), -n))
                 if fits(n)), None)


def _for_days(n: int, t: Train) -> Optional[int]:
    """Number `n` as train `t` has it on its days: itself, or a Sunday range's number for its group's (6035 for 0035)
    and the other way about. None when neither range runs on them."""
    r = range_of(n, t.brand)
    if r is None or _fits_days(r, t.days):
        return n
    for sunday, base in _SUNDAY_OF.items():
        for a, b in ((base, sunday), (sunday, base)):
            to = range_of(b, t.brand)
            if r.lo == a and to is not None and _fits_days(to, t.days) and b + n - a <= to.hi:
                return b + n - a
    return None


def _versions(trains: Sequence[Train], ctx: Context) -> Tuple[Dict[int, List[Train]], Dict[int, List[Train]]]:
    """Each train's versions for other days and dates, by id: its headcode, one of its ends the same, never running
    on a day it does, leaving within CHANGED_END; those with both ends the same first, then the nearest in time.
    First those that are surely the same train (on other dates of the same days, or within SAME_TRAIN), then the
    rest: a Saturday train half an hour from its weekday headcode often runs in another weekday train's path."""
    by: Dict[Tuple[str, str], List[Train]] = defaultdict(list)
    for t in trains:
        by[(t.brand, t.headcode)].append(t)
    close: Dict[int, List[Train]] = {}
    far: Dict[int, List[Train]] = {}
    for ts in by.values():
        for t in ts:
            ends = ctx.at(t)
            near = [(ctx.at(o) != ends, abs(o.dep - t.dep), i) for i, o in enumerate(ts)
                    if o is not t and o.dep is not None and t.dep is not None and abs(o.dep - t.dep) <= CHANGED_END
                    and (ctx.at(o)[0] == ends[0] or ctx.at(o)[1] == ends[1]) and not _overlap(o, t)]
            found = [(gap <= SAME_TRAIN or bool(ts[i].days & t.days), ts[i]) for _ends, gap, i in sorted(near)]
            close[id(t)] = [o for sure, o in found if sure]
            far[id(t)] = [o for sure, o in found if not sure]
    return close, far


# ------------------------------------------------------------------------------------------------- filling them in
@dataclass
class Filled:
    """A train's RSID as filled in: `was` the train as the file has it, `now` with its number, and where from."""
    was: Train
    now: Train
    source: str


def fill(trains: Sequence[Train], earlier: Sequence[Train], ctx: Context) -> List[Filled]:
    """Every GTR passenger train that runs, with the RSID it should carry: the earlier timetable's number and portion
    for a train found there (an RSID is kept, so it takes the place of one the file has); else the number of its version
    on other days or dates found there; else that of the train it stands for (_kin) found there; else the file's own,
    when no train with an earlier number has it on those days; else the one `suggest` gives. A train none fits has
    none."""
    matched = match_earlier(trains, earlier, ctx) if earlier else {}
    kin = _kin(trains, ctx)
    want = [t for t in _ordered(trains) if t.plan != "C" and t.passenger and t.brand in BRANDS]
    done: Dict[int, Filled] = {}
    held: Dict[Tuple[str, str], List[Tuple[Train, Train]]] = defaultdict(list)      # number -> (train, its match)
    words = {"same": "Earlier timetable", "retimed": "Earlier timetable, retimed",
             "headcode": "Earlier timetable, another headcode"}

    def holds(t: Train, number: str, portion: str) -> bool:
        """Another train found in the earlier timetable has the number on a day `t` runs."""
        return any(_clash(o, t, kin) and {done[id(o)].now.portion, portion} != {"1", "2"}
                   for o, _e in held[(t.brand, number)])

    def found(how: str) -> None:
        for t in want:
            m = matched.get(id(t))
            if id(t) in done or m is None or m.how != how or not re.fullmatch(r"\d{4}", m.train.number):
                continue
            key = (t.brand, m.train.number)
            if any(e is m.train and _clash(o, t, kin) for o, e in held[key]) or holds(t, *key[1:], m.train.portion):
                continue                 # (one earlier train is not two on one day, nor its number another's as well)
            held[key].append((t, m.train))
            done[id(t)] = Filled(t, replace(t, number=m.train.number, portion=m.train.portion, full=""), words[how])
    found("same")
    found("retimed")
    close, far = _versions(want, ctx) if done else ({}, {})

    def follow(versions: Dict[int, List[Train]]) -> None:
        """The number of a version of it found there, for a train retimed too far to be found itself."""
        for t in want:
            for o in versions.get(id(t), ()) if id(t) not in done and t.portion in PORTION_CODE else ():
                f = done.get(id(o))
                n = _for_days(int(f.now.number), t) if f is not None and o.ltp == t.ltp else None
                if f is not None and n is not None and not holds(t, f"{n:04d}", t.portion):
                    held[(t.brand, f"{n:04d}")].append((t, f.was))
                    done[id(t)] = Filled(t, replace(t, number=f"{n:04d}", full=""), "The same journey on other days")
                    break
    follow(close)
    found("headcode")                   # (its own headcode's train before one on the same path)
    follow(far)
    for t in want if done else ():       # (an STP change or addition; `suggest` sees to a Q path with no number)
        for o, says in kin.get(id(t), ()) if id(t) not in done and not t.ltp and t.portion in PORTION_CODE else ():
            n = _for_days(int(done[id(o)].now.number), t) if id(o) in done else None
            if n is not None and not holds(t, f"{n:04d}", t.portion):
                held[(t.brand, f"{n:04d}")].append((t, done[id(o)].was))
                done[id(t)] = Filled(t, replace(t, number=f"{n:04d}", full=""), says)
                break
    for t in want:
        if id(t) in done or not re.fullmatch(r"\d{4}", t.number) or t.portion not in PORTION_CODE:
            continue
        if not holds(t, t.number, t.portion):
            done[id(t)] = Filled(t, replace(t, full=""), "Already in the file")
    out = [done.get(id(t)) or Filled(t, replace(t, number="", full=""), "") for t in want]
    blank = [f for f in out if not f.now.number]
    why: Dict[int, str] = {}
    now = {id(f.was): f.now for f in out}
    kept = {id(now[id(t)]): [(now[id(o)], says) for o, says in kin.get(id(t), ()) if id(o) in now] for t in want}
    got = suggest([f.now for f in out], [Issue(ERROR, "No RSID", f.now, "") for f in blank], {}, ctx, earlier, why,
                  kept)
    for f in blank:
        code = got.get(id(f.now), "")
        f.source = why.get(id(f.now), "")
        if code:
            f.now.number = code[2:6]
    return out


def unpaired(trains: Sequence[Train]) -> List[Train]:
    """The association portions whose number no other portion has on some day they run. Which two trains attach or
    divide is not worked out here, so the planner gives the pair one number."""
    valid = [t for t in trains if t.plan != "C" and t.passenger and re.fullmatch(r"\d{4}", t.number)]
    return [i.train for i in _numbers(valid, _Running(trains)) if i.kind == "Portion"]


def save_vpt(path: str, filled: Sequence[Filled], folder: str) -> str:
    """A copy of the VPT at `path` in `folder` with the RSIDs filled in: each train's number and portion (its business
    sector) and nothing else. Returns the new file."""
    from rstools.fsutil import unique_stem
    from rstools.timetable.vptwrite import VptWriteError, save_trains
    edits = {int(f.was.ref.split()[1]): {NUMBER_FIELD: f.now.number, PORTION_FIELD: f.now.portion}
             for f in filled if f.now.number and (f.now.number, f.now.portion) != (f.was.number, f.was.portion)}
    stem = unique_stem(folder, f"{os.path.splitext(os.path.basename(path))[0]} – RSIDs filled in", (".vpt",))
    out = os.path.join(folder, stem + ".vpt")
    try:
        save_trains(path, out, edits)
    except VptWriteError as exc:
        raise RsidError(str(exc))
    return out


def register(trains: Sequence[Train], matched: Dict[int, Before], earlier: bool) -> List[List]:
    """One row per RSID: the RSID, brand, service group, its trains' headcodes, days, first and last dates, the
    first train's journey, how many train records carry it and, with an earlier timetable, what it was."""
    by: Dict[str, List[Train]] = defaultdict(list)
    for t in _ordered(trains):
        if t.plan != "C" and t.passenger and t.code() and re.fullmatch(r"[A-Z?]{2}\d{6}", t.code()):
            by[t.code()].append(t)
    rows = []
    for code in sorted(by, key=lambda c: (c[:2], c[2:])):
        ts = by[code]
        t = ts[0]
        r = range_of(int(code[2:6]), t.brand)
        days: Set[int] = set()
        for o in ts:
            days |= o.days
        row: List = [code, t.brand, r.name if r else "", ", ".join(dict.fromkeys(o.train for o in ts)),
                     days_words(days), min(o.first for o in ts), max(o.last for o in ts), t.origin,
                     _hhmm(t.dep), t.dest, len(ts)]
        if earlier:
            was = {m.train.number for o in ts for m in [matched.get(id(o))] if m is not None and m.train.number}
            row.append("Kept" if code[2:6] in was else ("Was " + ", ".join(sorted(was)) if was else "New"))
        rows.append(row)
    return rows


def _other_ranges(t: Train, matched: Train, earlier: Sequence[Train], taken: Set[int]) -> List[Tuple[Train, str]]:
    """The earlier timetable's other records of the train `t` was matched to (the same train between the same ends,
    leaving within EARLIER_NEAR, in another date range or on other days), and how `t` differs from each: `t` runs in
    place of them all, so none was withdrawn. A record another train of this timetable was matched to (`taken`, by
    id) is that train's: a train still in two date ranges is compared range with range, not each with both."""
    out = []
    for e in earlier:
        if (e is matched or id(e) in taken or e.plan == "C" or not e.passenger or e.train != matched.train
                or not e.days & t.days
                or (e.origin, e.dest, e.brand) != (matched.origin, matched.dest, matched.brand)
                or _overlap(e, matched)):
            continue
        gap = 0 if t.dep is None or e.dep is None else abs(t.dep - e.dep)
        if gap <= EARLIER_NEAR:
            out.append((e, "headcode" if e.headcode != t.headcode else "same" if gap < 60 else "retimed"))
    return out


def changes(trains: Sequence[Train], earlier: Sequence[Train], matched: Dict[int, Before]) -> List[List]:
    """The changes since the earlier timetable, train by train: new services, withdrawn ones, retimed, a new
    headcode on the same path, and RSIDs changed."""
    rows: List[List] = []
    seen: Set[int] = set()
    taken = {id(matched[id(t)].train) for t in trains if id(t) in matched}
    for t in _ordered(trains):
        if t.plan == "C" or not t.passenger:
            continue
        m = matched.get(id(t))
        if m is None:
            rows.append(["New service", *_where(t), t.code(), "", "", "", ""])
            continue
        for e, how in [(m.train, m.how), *_other_ranges(t, m.train, earlier, taken)]:
            if id(e) in seen and e is not m.train:
                continue
            seen.add(id(e))
            what = {"retimed": ["Retimed"], "headcode": ["New headcode"]}.get(how, [])
            if e.number and t.number and not _same_number(e, t):
                what.append("RSID changed")
            elif not e.number and t.number:
                what.append("RSID added")
            if what:
                rows.append([", ".join(what), *_where(t), t.code(), e.train, days_words(e.days), _hhmm(e.dep),
                             e.code()])
    for e in _ordered(earlier):
        if e.plan != "C" and e.passenger and id(e) not in seen:
            rows.append(["Withdrawn", *_where(e), "", e.train, days_words(e.days), _hhmm(e.dep), e.code()])
    return rows


def _hhmm(secs: Optional[int]) -> str:
    return f"{secs // 3600 % 24:02d}:{secs % 3600 // 60:02d}" if secs is not None else ""


def _where(t: Train) -> List:
    return [t.train, days_words(t.days), t.first, t.last, t.origin, _hhmm(t.dep), t.dest]


def write(path: str, src: str, trains: Sequence[Train], issues: Sequence[Issue], text: str,
          earlier: str = "", warnings: Sequence[str] = (), before: Sequence[Train] = (),
          ctx: Optional[Context] = None, filled: Sequence[Filled] = (), after: Sequence[Issue] = ()) -> None:
    from rstools import summarysheet
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    ctx = ctx or Context()
    wb = new_workbook()
    matched = match_earlier(trains, before, ctx) if before else {}
    dated = {3: "dd/mm/yyyy", 4: "dd/mm/yyyy"}
    rows = [[i.level, i.kind, *_where(i.train), i.train.code(), i.text] for i in issues]
    fills = {n: ("FFC7CE" if i.level == ERROR else "FFEB9C") for n, i in enumerate(issues)}
    add_sheet(wb, "RSID Issues", ["Level", "Issue", "Train", "Days", "From", "To", "Origin", "Departs",
                                  "Destination", "RSID", "What"], rows,
              [8, 12, 10, 8, 11, 11, 22, 8, 22, 12, 90], formats={5: "dd/mm/yyyy", 6: "dd/mm/yyyy"}, fills=fills,
              heading="RSID issues",
              note="Error: breaks the RSID rules (a passenger train with no RSID, one used twice on a day, a "
                   "portion with no partner, the wrong brand). Check: against the allocation rules, which an RSID "
                   "kept from before may outweigh.")
    count: Dict[int, int] = defaultdict(int)
    for i in issues:
        count[id(i.train)] += 1
    suggested = suggest(trains, issues, matched, ctx, before)
    listed = [t for t in _ordered(trains) if t.plan != "C" and t.passenger]
    heads = ["Train", "Days", "From", "To", "Origin", "Departs", "Destination", "Service code", "Brand", "RSID",
             "Range", "Issues", "Suggested RSID"]
    widths = [10, 8, 11, 11, 22, 8, 22, 11, 7, 12, 44, 8, 14]
    if before:
        heads.append("Earlier timetable")
        widths.append(24)

    def train_row(t: Train) -> List:
        r = range_of(int(t.number), t.brand) if t.number.isdecimal() else None
        row = [*_where(t), t.service, t.brand, t.code(), r.name if r else "", count.get(id(t)) or None,
               suggested.get(id(t), "")]
        if before:
            m = matched.get(id(t))
            row.append("" if m is None else f"{m.train.train} {m.train.code()}".strip())
        return row
    add_sheet(wb, "Trains", heads, [train_row(t) for t in listed], widths, formats=dated,
              heading="Every passenger train",
              note="Range: the service group the RSID number's range is for. Suggested RSID: for a train with no "
                   "RSID, the earlier timetable's, else a free number at its time band in the first service group "
                   "whose stations it starts and ends at (an STP train: the STP range). Check a suggestion before "
                   "using it.")
    reg_heads = ["RSID", "Brand", "Range", "Trains", "Days", "From", "To", "Origin", "Departs", "Destination",
                 "Records"]
    reg_widths = [12, 7, 44, 24, 8, 11, 11, 22, 8, 22, 8]
    if before:
        reg_heads.append("Earlier timetable")
        reg_widths.append(16)
    add_sheet(wb, "RSID Register", reg_heads, register(trains, matched, bool(before)), reg_widths,
              formats={6: "dd/mm/yyyy", 7: "dd/mm/yyyy"}, heading="Every RSID in use",
              note="One row per RSID, with its trains (a train with several date ranges or days is several "
                   "records). Origin, Departs and Destination are its first train's.")
    if before:
        add_sheet(wb, "Changes", ["Change", "Train", "Days", "From", "To", "Origin", "Departs", "Destination",
                                  "RSID", "Earlier train", "Earlier days", "Earlier departs", "Earlier RSID"],
                  changes(trains, before, matched), [22, 10, 8, 11, 11, 22, 8, 22, 12, 12, 10, 10, 12],
                  formats={4: "dd/mm/yyyy", 5: "dd/mm/yyyy"}, heading="Changes since the earlier timetable",
                  note="Matched by headcode, origin and destination, leaving within 10 minutes (Retimed when it "
                       "leaves at another time), or by another headcode on the same path (leaving within 2 "
                       "minutes).")
    if filled:
        add_sheet(wb, "RSIDs Filled In", ["Train", "Days", "From", "To", "Origin", "Departs", "Destination", "Was",
                                          "RSID", "From where"],
                  [[*_where(f.was), f.was.code(), f.now.code(), f.source or "None found"] for f in filled
                   if f.now.code() != f.was.code() or not f.now.number],
                  [10, 8, 11, 11, 22, 8, 22, 12, 12, 46], formats=dated, heading="RSIDs filled in",
                  note="The trains whose RSID is new or changed in the copy of the VPT saved beside this workbook. "
                       "Earlier timetable: the train's RSID there, kept. New: a free number in its service group's "
                       "range, by its time band.")
        add_sheet(wb, "Left to Check", ["Level", "Issue", "Train", "Days", "From", "To", "Origin", "Departs",
                                        "Destination", "RSID", "What"],
                  [[i.level, i.kind, *_where(i.train), i.train.code(), i.text] for i in after],
                  [8, 12, 10, 8, 11, 11, 22, 8, 22, 12, 90], formats={5: "dd/mm/yyyy", 6: "dd/mm/yyyy"},
                  fills={n: ("FFC7CE" if i.level == ERROR else "FFEB9C") for n, i in enumerate(after)},
                  heading="Left to check once the RSIDs are filled in",
                  note="The same checks made on the copy of the VPT with the RSIDs filled in.")
    lines = [f"Checked: {os.path.basename(src)}", *([f"Earlier timetable: {os.path.basename(earlier)}"] if earlier
                                                     else []), "Found: " + text,
             "The rules are those of the Revised RSID Process from the December 2027 timetable. Until then only "
             "trains in an attach or divide need an RSID, so trains with none are expected in earlier timetables.",
             "Service groups: the stations each range's trains start and end at come from the service group list "
             "in the data folder (rsid_rules\\service_groups.csv), drafted by the app for the planners to confirm."]
    summarysheet.add(wb, "What was checked", lines + [w.removeprefix("Warning: ") for w in warnings])
    save(wb, path, "RSID Issues")


FILL_NEEDS_VPT = ("RSIDs are filled in on a copy of a VPT, and the timetable chosen is an RSID list. Choose its Attune "
                  "VPT export, or untick the copy.")
NOTHING = "Warning: Nothing was checked"


def nothing_checked(trains: Sequence[Train]) -> List[str]:
    """The warning when no train in the file is one to check (GTR's, or of a brand not known), once _brands has
    given each its brand."""
    if any(t.plan != "C" and t.passenger and t.brand in KNOWN for t in trains):
        return []
    return [f"{NOTHING}: there is no GTR passenger train in the file."]


def run(path: str, earlier: str = "", out_dir: str = "", name: str = "", log: Log = lambda m: None,
        progress: Progress = lambda f, m: None, where: Optional[str] = None, fill_in: bool = False) -> Done:
    """Check the RSIDs of a VPT export or RSID list (with an earlier timetable's, if given) and save the workbook
    in `out_dir` (a new file, never over another). `where`: the data folder (the settings folder when None).
    `fill_in`: also save a copy of the VPT with every passenger train's RSID filled in (`fill`)."""
    from rstools.fsutil import output_folder, same_file, unique_stem
    if fill_in and not path.lower().endswith(".vpt"):
        raise RsidError(FILL_NEEDS_VPT)
    if earlier and same_file(path, earlier):
        raise RsidError("The timetable and the earlier timetable are the same file, so there is nothing to compare.")
    progress(0.05, "Reading the trains...")
    trains = read(path)
    if not trains:
        why = unread_words(trains)
        raise RsidError(f"No trains were found in '{os.path.basename(path)}'."
                        + (" " + why[0].removeprefix("Warning: ") if why else ""))
    before = read(earlier) if earlier else []
    unknown, other = _brands(trains)            # (before nothing_checked: other operators' trains are known by them)
    _brands(before)
    warnings: List[str] = (nothing_checked(trains) + unread_words(trains)
                           + unread_words(before, " in the earlier timetable"))
    if unknown:
        warnings.append(f"Warning: {plural(unknown, 'train')} had a service code the app does not know, so "
                        "their brand was not known: their RSIDs are checked against every GTR range.")
    if other:
        log(f"Note: {plural(other, 'train')} of other operators left out.")
    ctx = Context(groups(where, warnings.append), Places())
    progress(0.4, "Checking the RSIDs...")
    issues = check(trains, before, ctx)
    text = summary(trains, issues)
    progress(0.9, "Writing the workbook...")
    folder = output_folder(out_dir)
    stem = unique_stem(folder, name or default_name(path), (".xlsx",))
    out = os.path.join(folder, stem + ".xlsx")
    filled: List[Filled] = []
    after: List[Issue] = []
    if fill_in:
        progress(0.7, "Filling in the RSIDs...")
        filled = fill(trains, before, ctx)
        now = {id(f.was): f.now for f in filled}
        done = [now.get(id(t), t) for t in trains]
        after = check(done, before, ctx)
        changed = sum(f.now.number != "" and f.now.code() != f.was.code() for f in filled)
        text += f" {plural(changed, 'RSID')} filled in; then {summary(done, after)}"
    copy = save_vpt(path, filled, folder) if fill_in else ""
    write(out, path, trains, issues, text, earlier, warnings, before, ctx, filled, after)
    for w in warnings:
        log(w)
    progress(1.0, "Done")
    return Done(out, text, warnings, issues, copy)
