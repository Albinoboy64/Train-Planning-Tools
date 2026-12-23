"""Reader for the TRENT VehicleLayout29 unit diagram print (Word .docx): TIPLOCs, full headcodes, LTP / STP,
platforms and miles. TRENT's other layouts of the same diagrams (VehicleLayout23 - also the TLGN unit diagram print -
11 and 05) are recognised so they can be refused with FORMAT_HELP (engine._read_trents), but not read: they have less
in them and the stats pack never used them (IMP-20, the owner's decision). Several VL29 prints can be read together
(engine._read_trents).

VehicleLayout29 (SNGX):

Layout of each diagram (fixed-width text, one paragraph per line):

     BI 1   WO     LTP    FROM - 16/12/2026   UNTIL - 12/05/2027      FLEET   :387/3
              AP  DP Arr    Dep                    Route                    Mileage
     BRHM          1        04+35  5Y00BP                     1(1)          6.78   6.78
     HYWRDSH   3     06.09                  ATTTT
     ...
   Mileage:  (Loaded)  562.50   (Empty)   28.55   (Total)  591.05

Movement rows carry the headcode, the coupled diagrams in position order
('801(1)\\854(2)') and the miles from this location to the next row's location. AP and DP are the
arrival and departure platform or siding road ('10', '3A', 'S2'), with the unit's place on it where
two units share it ('10F' the front, '10R' the rear); the print cuts some lettered roads short in AP
('RE' for 'REC').
"""
from __future__ import annotations

import os
import re
import zipfile
from datetime import datetime
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, cast

from rstools.plainerror import because
from rstools import safexml
from rstools.days import days_of_code
from rstools.naming import agree, plural

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"

FORMAT_HELP = ("Use the TRENT unit print in the VehicleLayout29 layout (TIPLOCs, full headcodes such as 1F93BT, "
               "LTP/STP and miles), saved as Word (.docx). Other TRENT layouts (VehicleLayout23, 11, 05) are not used.")

_HEADER = re.compile(
    r"^\s*(?P<depot>[A-Z]{1,4})\s*(?P<num>\d+[A-Z]?)\s+(?P<days>\S+)\s+(?:(?P<plan>(?!FROM)\S+)\s+)?"
    r"FROM\s*-\s*(?P<frm>\d\d/\d\d/\d{4})\s+UNTIL\s*-\s*(?P<until>\d\d/\d\d/\d{4})\s+FLEET\s*:\s*(?P<fleet>\S+)")
_TOTALS = re.compile(r"Mileage:\s*\(Loaded\)\s*(?P<l>[\d.]+|\?+)\s*\(Empty\)\s*(?P<e>[\d.]+|\?+)\s*"
                     r"\(Total\)\s*(?P<t>[\d.]+|\?+)")
_HEADCODE = re.compile(r"^[0-9][A-Z][0-9]{2}[A-Z0-9]{2}$")
_ROUTE = re.compile(r"^\d+[A-Z]?\(\d+\)(?:[\\/]\d+[A-Z]?\(\d+\))*$")     # '1(1)\10(2)'
_POS = re.compile(r"(\d+[A-Z]?)\((\d+)\)")
_TIME = re.compile(r"^(\d{1,2})[.+:/](\d{2})½?$")         # a half minute ('06+09½') is read to the minute
_NUM = re.compile(r"^-?\d+(?:\.\d+)?$")
_OTHER_LAYOUTS = (re.compile(r"FROM - \d\d/\d\d/\d{4}\s*UNTIL"),)
# VehicleLayout11 / 05 headers (tabs read as spaces): only to recognise those prints
_HEADER11 = re.compile(r"^\s*DIAGRAM\s*:\s*(?P<depot>[A-Z]{1,4})\s*(?P<num>\d+[A-Z]?)\s+(?P<days>\S+)"
                       r"\s+Fleet\s+(?P<fleet>\S+)")
_HEADER05 = re.compile(r"^\s*Diagram\s+:\s*(?P<depot>[A-Z]{1,4})\s+(?P<num>\d+[A-Z]?)\s+(?P<days>\S+)"
                       r"\s+(?P<fleet>\S+)\s*$")


class TrentFormatError(Exception):
    pass


@dataclass
class TrentRow:
    loc: str
    arr: Optional[int]          # minutes after midnight of the diagram's start day (may exceed 1440)
    dep: Optional[int]
    headcode: str               # movement rows only
    activity: str               # activity rows (ATTACH, DETACH, REVRSE, STABLD, CET...)
    positions: List[str]        # coupled diagram numbers in position order (front first)
    miles: Optional[float]      # miles from this location to the next row's location
    ap: str = ""                # arrival platform or road ('10', '3A', 'S1'), with the unit's place on it at the end
    dp: str = ""                # ('10F': the front of the platform, '10R': the rear); departure platform or road


@dataclass
class TrentDiagram:
    depot: str
    number: str
    days_code: str
    plan: str                   # LTP / STP / draft ...
    start: str
    end: str
    fleet: str
    rows: List[TrentRow] = field(default_factory=list)
    loaded: Optional[float] = None
    empty: Optional[float] = None
    total: Optional[float] = None

    @property
    def key(self) -> str:
        return f"{self.depot}{self.number}"

    @property
    def days(self) -> Set[int]:
        return days_of_code(self.days_code)


@dataclass
class TrentData:
    path: str
    diagrams: List[TrentDiagram]
    warnings: List[str]
    layout: str = "VL29"        # VL29; VL23 (and the TLGN print) / VL11 / VL05: recognised, not read

    def days(self) -> Set[int]:
        out = set()
        for d in self.diagrams:
            out |= d.days
        return out

    def fleets(self) -> Set[str]:
        return {d.fleet for d in self.diagrams}


def _paragraph_lines(path: str) -> List[str]:
    try:
        from rstools import limits
        limits.check_size(path, "OFFICE_MAX_BYTES", "Office file")
        with zipfile.ZipFile(path) as z:
            from rstools.fsutil import check_parts
            check_parts(z)              # sizes, and no part has a declaration
            data = z.read("word/document.xml")
    except (zipfile.BadZipFile, KeyError) as exc:      # (not a Word file at all: Python's words would not help)
        raise TrentFormatError(f"'{os.path.basename(path)}' is not a readable Word (.docx) file. Check it is the "
                               "TRENT unit print saved as a Word document.") from exc
    except OSError as exc:
        raise TrentFormatError(f"'{os.path.basename(path)}' could not be opened: {because(exc)}") from exc
    try:
        root = safexml.fromstring(data, str(path))
    except ET.ParseError as exc:
        raise TrentFormatError(f"{os.path.basename(path)} could not be read: it may be damaged ({because(exc)}). "
                               "Open it in Word, save it and try again.")
    lines = []
    for p in root.iter(W + "p"):
        parts = []
        for node in p.iter():
            if node.tag == W + "t":
                parts.append(node.text or "")
            elif node.tag == W + "tab":
                parts.append("\t")
        lines.append("".join(parts))
    return lines


def _minutes(text: str) -> Optional[int]:
    m = _TIME.match(text.strip())
    if not m:
        return None
    return int(m.group(1)) * 60 + int(m.group(2))


def _float(text: str) -> Optional[float]:
    t = text.strip()
    return float(t) if _NUM.match(t) else None


def _parse_row(line: str) -> Optional[TrentRow]:
    if len(line) < 15 or not line[:5].strip() == "" or not line[5:14].strip():
        return None
    loc = line[5:14].strip()
    if loc.startswith("*"):
        return None                     # a note such as '*(Hand Bash Then via WM)*' or '*TRAFFIC SPARE*'
    arr_t, dep_t = line[21:28].strip(), line[28:35].strip()
    ap, dp = line[12:17].strip(), line[17:21].strip()      # the AP and DP columns (TIPLOCs are 7 letters at most)
    rest = line[35:].split()
    headcode = activity = ""
    positions: List[str] = []
    miles = None
    if rest and _HEADCODE.match(rest[0]):
        headcode = rest[0]
        for tok in rest[1:]:
            if _ROUTE.match(tok):
                positions = [num for num, _pos in sorted(_POS.findall(tok), key=lambda x: int(x[1]))]
        nums = [tok for tok in rest[1:] if _NUM.match(tok)]
        if nums:
            miles = float(nums[-1])
    elif rest:
        activity = rest[0]
    return TrentRow(loc=loc, arr=_minutes(arr_t), dep=_minutes(dep_t), headcode=headcode, activity=activity,
                    positions=positions, miles=miles, ap=ap, dp=dp)


_NAMES: Dict[str, Dict[str, str]] = {}


def _name_key(name: str) -> str:
    """A place name compared without case, full stops or extra spaces ('St. Leonards' = 'St Leonards')."""
    return " ".join(name.replace(".", " ").casefold().split())


def name_table() -> Dict[str, Dict[str, str]]:
    """{'name': {TIPLOC: TRENT name}} from trent_names.csv (the place names shown when there is no XML)."""
    if not _NAMES:
        import csv
        import os
        names: Dict[str, str] = {}
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "trent_names.csv")
        try:
            with open(path, encoding="utf-8-sig") as fh:
                for r in csv.DictReader(fh):
                    tip = (r.get("TIPLOC") or "").strip()
                    if not tip:
                        continue
                    if (r.get("TRENT name") or "").strip():
                        names[tip] = r["TRENT name"].strip()
        except OSError:
            pass
        _NAMES.update(name=names)
    return _NAMES


def parse_vehicle_layout(path: str) -> TrentData:
    """A VehicleLayout29 print's diagrams. Another layout's print is recognised and returned unread (its `layout`
    says which), for the stats pack to refuse by name."""
    from rstools.fsutil import long_path
    path = long_path(path)              # files in very deep folders
    lines = _paragraph_lines(path)
    head = [line.replace("\t", " ") for line in lines[:400]]
    if any(_HEADER11.match(h) for h in head):
        return TrentData(path, [], [], "VL11")
    if any(_HEADER05.match(h) for h in head):
        return TrentData(path, [], [], "VL05")
    if any("\t" in line and _HEADER.match(line) for line in lines[:400]):
        return TrentData(path, [], [], "VL23")                         # also the TLGN unit diagram print
    diagrams: List[TrentDiagram] = []
    warnings: List[str] = []
    cur: Optional[TrentDiagram] = None
    for line in lines:
        m = _HEADER.match(line)
        if m:
            g = m.groupdict()
            cur = TrentDiagram(depot=g["depot"], number=g["num"], days_code=g["days"], plan=g.get("plan") or "",
                               start=g.get("frm") or "", end=g.get("until") or "", fleet=g["fleet"])
            diagrams.append(cur)
            continue
        if cur is None:
            continue
        t = _TOTALS.search(line)
        if t:
            cur.loaded, cur.empty, cur.total = (_float(t["l"]), _float(t["e"]), _float(t["t"]))
            continue
        if "AP  DP" in line or not line.strip():
            continue
        row = _parse_row(line)
        if row:
            cur.rows.append(row)

    if not diagrams:
        start_text = "\n".join(lines[:60])
        if any(p.search(start_text) for p in _OTHER_LAYOUTS):
            raise TrentFormatError("This TRENT unit print is not one of the layouts the app reads. " + FORMAT_HELP)
        raise TrentFormatError("No unit diagrams were found in this file. " + FORMAT_HELP)

    mismatched = []
    for d in diagrams:
        _unroll_times(d)
        if not d.plan:          # no plan printed: a diagram for a week or less is a short-term one
            d.plan = "STP" if 0 <= _span_days(d.start, d.end) <= 6 else "LTP"
        if not d.days:
            warnings.append(f"Diagram {d.key} has an unrecognised days code '{d.days_code}' and was skipped.")
        elif not _totals_match(d):
            mismatched.append(f"{d.key} {d.days_code}")
    if mismatched:
        warnings.append(f"{plural(len(mismatched), 'diagram')} in the TRENT print "
                        f"{agree(len(mismatched), 'has', 'have')} service miles that do not add up to "
                        f"the printed mileage total (e.g. {', '.join(mismatched[:8])}) – part of the print may not "
                        "have been read, or TRENT's own total counts miles no printed move carries. Check the file "
                        "is a complete TRENT print.")
    return TrentData(path, [d for d in diagrams if d.days], warnings, "VL29")


def _span_days(start: str, end: str) -> int:
    """Days from a 'dd/mm/yyyy' start to end; -1 when either is missing."""
    try:
        return (datetime.strptime(end, "%d/%m/%Y") - datetime.strptime(start, "%d/%m/%Y")).days
    except ValueError:
        return -1


def is_empty_headcode(headcode: str) -> bool:
    """Class 5 / 3 / 0 moves are empty (ECS); TRENT's '(Empty)' total uses the same rule."""
    return headcode[:1] in ("5", "3", "0")


def _totals_match(d: TrentDiagram, tol: float = 0.5) -> bool:
    """Do the rows' miles add up to the diagram's printed Loaded / Total figures?"""
    if d.total is None or d.loaded is None:
        return True
    moves = [r for r in d.rows if r.headcode]
    if any(r.miles is None for r in moves):
        return True                     # '???' miles: nothing to check against
    loaded = sum(cast(float, r.miles) for r in moves if not is_empty_headcode(r.headcode))   # none are None
    total = sum(cast(float, r.miles) for r in moves)
    return abs(loaded - d.loaded) <= tol and abs(total - d.total) <= tol


def _unroll_times(d: TrentDiagram):
    """Times after midnight continue past 24:00 (00+23 -> 24:23), each from the one before it (rstools.clock
    .roll_on), so a time the print already writes past midnight ('24.46') stays as printed."""
    from rstools.clock import roll_on
    last: Optional[int] = None
    for r in d.rows:
        for attr in ("arr", "dep"):
            v = getattr(r, attr)
            if v is None:
                continue
            last = roll_on(v * 60, last)
            setattr(r, attr, last // 60)
