"""Berthing rules and the units that break them: attaching or detaching where it is not allowed, more cars on a road
than it holds, a road blocked by the units on another, and 12-car Class 700s where they must not be planned.

The rules are read when the list or chart is made, never shipped with the app:
- the berthing chart's own notes and capacities (the built-in SNGX layout, or the planner's own): 'NO ATTACH
  /DETACH Allowed', a berth's capacity in cars, and its notes on access ('If more than 8 car is berthed in Down
  Siding South access is restricted/blocked');
- Network Rail's Timetable Planning Rules (TPR PDFs) the planner names: each station's Berthing Facilities table
  (cars, notes), 'Trains formed of a 12 car Class 700 EMU must not be planned into ...', 'Attaching and Detaching
  is not permitted in ...', '... will block access to/from ...', 'Stabling not allowed';
- a station-by-station rule book (.docx) the planner names: each location's Berthing Capacity and its Rules.

The same sources say where CET and washing can be done (17 Dec 2026, the owner: only certain roads can do CET and
only certain places can wash, and some wash on the way into the sidings in a set time): the roads named as CET
roads ('No 3 CET Road', 'No 3 Sdg (CET)', a TPR's 'CET facility', the chart's 'CET' and 'Max 12 CET' notes), the
places with a carriage washer, and the rule book's shunt times with a wash or CET ('WASH ONLY: Up to 9 cars 20
mins', 'VIA CARRIAGE WASHING MACHINE'). They are gathered as Facilities for the missing-activity checks.

A rule names its place and road in the source's own words; each is matched to the XML's locations (TIPLOC) and
platforms or roads by their words and numbers. Every rule read is listed with what it was matched to, or why it
was not, so none is used unseen (the 'Rules read' sheet of the next-day list).
"""
from __future__ import annotations

import dataclasses
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, FrozenSet, Iterable, Iterator, List, Optional, Sequence, Set, Tuple
from rstools.plainerror import because

NO_ATTACH, OVER, BLOCKED, NO_700 = "no_attach", "over", "blocked", "no_700"
# (5.0.21, the owner) a capacity such as Horsham No 2 Carriage's '8/4': an 8- or 4-car formation fits, any other
# blocks the berth its note says it is reached through (Down Siding South)
FORMATION = "formation"
# where CET and washing can be done (not rules a unit breaks): a CET road, a place with a carriage washer, and a
# place whose CET is done on the way into its sidings in a set time
CET_ROAD, WASH_AT, CET_AT = "cet_road", "wash_at", "cet_at"
CHART_SOURCE = "Chart: "                # how the source of a rule read from the chart's layout starts
FACILITY_KINDS = (CET_ROAD, WASH_AT, CET_AT)
# from the crew diagram compendium's lists (rstools.crew.compendium, 4.37.27): a class not allowed on a running
# line it berths on, and three notes for planners (not rules broken): full berth locations, trains prepped by depot
# staff and sidings signed by association
CLASS_ONLY, FULL_BERTH, DEPOT_PREP, BY_ASSOCIATION = "class_only", "full_berth", "depot_prep", "by_association"
RULE_KINDS = (NO_ATTACH, OVER, BLOCKED, NO_700, CLASS_ONLY, FULL_BERTH, DEPOT_PREP, BY_ASSOCIATION)
NOTE_KINDS = (FULL_BERTH, DEPOT_PREP, BY_ASSOCIATION)
COMPENDIUM_KINDS = (CLASS_ONLY,) + NOTE_KINDS       # named in a chart's key only when a compendium has been read
RULE_NAMES = {NO_ATTACH: "Attach or detach not allowed", OVER: "Over capacity", BLOCKED: "Blocked",
              NO_700: "12-car 700 not allowed", CLASS_ONLY: "Class not allowed to berth here",
              FULL_BERTH: "Full berth location", DEPOT_PREP: "Prepped by depot staff",
              BY_ASSOCIATION: "Siding signed by association"}
RULE_COLOURS = {NO_ATTACH: "FF7C80", OVER: "CCC0DA", BLOCKED: "66FFFF", NO_700: "FFCC99", CLASS_ONLY: "F4B084",
                FULL_BERTH: "B4C6E7", DEPOT_PREP: "C6E0B4", BY_ASSOCIATION: "FFE699"}
# what a rule is, in the Rules read sheet
WHAT = {NO_ATTACH: "No attaching or detaching", "cars": "Holds", "block": "Blocks when over",
        FORMATION: "Blocks unless formed of",
        NO_700: "No 12-car Class 700", CLASS_ONLY: "Only these classes berth", FULL_BERTH: "Full berth and prep "
        "every night", DEPOT_PREP: "Prepped by depot staff", BY_ASSOCIATION: "Signed by association",
        CET_ROAD: "CET road", WASH_AT: "Carriage washer", CET_AT: "CET on the way in"}

OPERATORS = {"southern", "arl", "swr", "gwr", "southeastern", "gatwick express", "thameslink", "great northern",
             "swr/southern", "southern / gatwick express", "southern/gatwick express", "gtr", "se"}


@dataclass(frozen=True)
class Rule:
    """A rule as its source gives it: what it is ('no_attach', 'cars', 'block', 'no_700'), the place and road in the
    source's words ('' road: the whole place), the cars it allows (for 'cars' and 'block': more than these blocks),
    the roads it blocks, where it was read and its own words."""
    what: str
    place: str
    road: str = ""
    cars: int = 0
    blocks: Tuple[str, ...] = ()
    source: str = ""
    text: str = ""
    tiploc: str = ""                # already known (a chart's berth): no matching needed
    codes: Tuple[str, ...] = ()
    block_codes: Tuple[Tuple[str, str], ...] = ()
    classes: Tuple[str, ...] = ()   # CLASS_ONLY, DEPOT_PREP: the classes ('377', '387')
    # WASH_AT, CET_AT: the shunt's time with it, by train length and route: (fewest cars, most cars, seconds,
    # route words such as 'station to shed', '' for any)
    times: Tuple[Tuple[int, int, int, str], ...] = ()
    sizes: Tuple[int, ...] = ()     # FORMATION: the formations (cars) that leave the road it blocks clear


@dataclass
class Placed:
    """A rule matched to the XML's roads: (TIPLOC, road) pairs it covers, and those it blocks."""
    rule: Rule
    roads: Set[Tuple[str, str]] = field(default_factory=set)
    blocks: Set[Tuple[str, str]] = field(default_factory=set)
    why_not: str = ""


# ------------------------------------------------------------------------------------------- words
_SAME = {"sdg": "siding", "sdgs": "siding", "sidings": "siding", "sds": "siding", "sidin": "siding",
         "plat": "platform", "platforms": "platform", "plats": "platform", "pltfm": "platform", "p": "platform",
         "rd": "road", "roads": "road", "dn": "down", "nth": "north", "sth": "south", "n": "north", "s": "south",
         "carr": "carriage", "recp": "reception", "rec": "reception", "lp": "loop", "csd": "depot",
         "t&rsmd": "depot", "tmd": "depot", "chs": "shed", "sheds": "shed", "loops": "loop", "sid": "siding",
         "stew": "stewarts", "rds": "road"}
_NOT_WORDS = {"no", "nos", "number", "numbers", "the", "and", "of", "to", "at", "only", "&", "inclusive", "both", "all",
              "berthing", "berth", "facilities", "station", "c", "cs"}
_CODE_WORDS = {"SDG": "siding", "UGL": "up goods loop", "DGL": "down goods loop", "REC": "reception",
               "CR": "carriage road", "UPL": "up platform loop", "DPL": "down platform loop", "LOOP": "loop",
               "S": "siding", "R": "road",
               "UL": "up loop", "DL": "down loop", "BAY": "bay", "SH": "shed", "Y": "yard"}


def words(text: str) -> Tuple[FrozenSet[str], Tuple[int, ...]]:
    """A name's words (abbreviations made whole, little words left out) and its numbers, for matching: 'No 2 Down
    Sdg N' -> ({'down', 'siding', 'north'}, (2,)); 'Nos 1/2/3 Carriage' -> ({'carriage'}, (1, 2, 3))."""
    t = str(text or "").lower().replace("’", "'")
    t = re.sub(r"(?<=[a-z])(?=\d)|(?<=\d)(?=[a-z]{2,})", " ", t)
    out: Set[str] = set()
    nums: List[int] = []
    for w in re.split(r"[^a-z0-9]+", t):
        if not w:
            continue
        if w.isdecimal():
            nums.append(int(w))
            continue
        m = re.fullmatch(r"(\d+)([a-z])", w)                 # '1n', '3a': a number and its part
        if m:
            nums.append(int(m.group(1)))
            w = m.group(2)
        w = _SAME.get(w, w)
        if w not in _NOT_WORDS:
            out.add(w)
    return frozenset(out), tuple(nums)


def code_words(code: str) -> Tuple[FrozenSet[str], Tuple[int, ...], bool]:
    """An XML platform or road code's words, numbers and whether it is a platform: '4' -> platform 4, 'S2' -> siding 2,
    'UGL' -> up goods loop."""
    c = str(code or "").upper().strip()
    m = re.fullmatch(r"(\d+)([A-Z]?)", c)
    if m:
        return frozenset({"platform"}), (int(m.group(1)),), True
    m = re.fullmatch(r"([A-Z]+?)(\d+)([A-Z]?)", c)
    if m:
        base = _CODE_WORDS.get(m.group(1), "siding" if m.group(1).startswith("S") else m.group(1).lower())
        return frozenset(base.split()), (int(m.group(2)),), False
    return frozenset(_CODE_WORDS.get(c, c.lower()).split()), (), False


# ------------------------------------------------------------------------------------------- reading
def _first_cars(text: str) -> Optional[int]:
    """The cars a cell gives: '12', '12*', '24 cars', '1 0' (a cell split in two), '12 (EMU) 300m (Other)'; None."""
    t = str(text or "").strip()
    if re.search(r"\bslu\b|\d\s*m\b|metres", t, re.I):
        return None                     # a length, not cars
    m = re.match(r"(\d)\s(\d)(?!\S)", t)
    if m:
        return int(m.group(1) + m.group(2))
    m = re.match(r"(\d{1,2})(?!\d)", t)
    return int(m.group(1)) if m else None


_NO_ATTACH = re.compile(r"\bno\b[^.;:]{0,40}\b(attach|detach)|\bunable to (attach|detach)|"
                        r"\b(attaching|attachments?)\s*(and|/|or)\s*detach\w*\s+(is|are)\s+not\s+(allowed|permitted)|"
                        r"\bnot possible to attach\s*/\s*detach", re.I)
_NO_700 = re.compile(r"12[- ]car class 700[^.]*?must not be planned (?:into|to use|in) (?:the )?(.+?)"
                     r"(?:,| due\b|\.|$)", re.I)
_NO_STABLING = re.compile(r"\bstabling not (allowed|permitted)\b", re.I)


def _blocks(text: str, road: str) -> List[Tuple[str, int, List[str]]]:
    """The blocking rules a sentence gives: (road that fills, cars it may hold, [roads it then blocks])."""
    t = " ".join(str(text or "").split())
    out = []
    for pat, fill, cars, target in (
            (r"will hold (\d+) cars? but if more than (\d+) cars?,? (?:it )?blocks? access to (?:all )?(.+?)\.?$",
             None, 2, 3),
            (r"will hold (\d+) cars? but if more than (\d+) cars? access to (?:all )?(.+?) is blocked", None, 2, 3),
            (r"if more (?:than|the) (\d+) cars? (?:are|is) berthed in (.+?),? (?:this )?will block access "
             r"to\s*/?\s*(?:from )?(.+?)\.?$", 2, 1, 3),
            (r"anything more than (\d+) cars? will block access to\s*/?\s*(?:from )?(.+?)\.?$", None, 1, 2),
            (r"can hold \d+ cars? but will block access to\s*/?\s*(?:from )?(.+?)\.?$", None, None, 1),
            (r"access to (.+?) is via (.+?)\. if more than (\d+) cars? (?:is|are) berthed in (.+?) access is",
             4, 3, 1),
            (r"\b((?:up|down|no\.?|back|middle)\b[\w ]{0,30}?) access is blocked when trains are berthed in "
             r"(?:the )?(.+?)\.", 2, 0, 1),
            (r"cannot bring stock out of (?:the )?(.+?) if there are berthed units in (?:the )?(.+?)\.?$", 2, 0, 1)):
        m = re.search(pat, t, re.I)
        if not m:
            continue
        where = m.group(fill) if fill else road
        n = -1 if cars is None else (int(m.group(cars)) if cars else 0)
        out.append((where.strip(), n, [m.group(target).strip()]))
        break
    return out


def berth_ids(layout) -> Dict[Tuple[str, str], Tuple[str, Tuple[str, ...]]]:
    """Each berth of a chart layout, (sheet, label) -> (TIPLOC, its platform or road codes): a sheet made from an
    XML keeps its own, the built-in SNGX ones come from the berth list (Settings > Berthing locations)."""
    from . import auto
    from .layout import GridSheet
    from .mapping import load as load_locations
    from .sets import _from_xml
    locations = load_locations()
    out: Dict[Tuple[str, str], Tuple[str, Tuple[str, ...]]] = {}
    for sh in layout.sheets:
        if not isinstance(sh, GridSheet):
            continue
        made = _from_xml(sh)
        for b in sh.blocks:
            if b.codes or made:
                tip, codes = auto.berth_tiploc(sh, b), tuple(c for c in re.split(r"[;,]", b.codes) if c)
            else:
                br = locations.berth(sh.name, b.label)
                tip, codes = (br.tiploc, tuple(c for c in br.codes if c)) if br else ("", ())
            if tip:
                out[(sh.name, b.label)] = (tip, codes or ("*",))
    return out


def from_layout(layout) -> List[Rule]:
    """Rules from a berthing chart's own notes and capacities, for berths whose TIPLOC and codes are known."""
    from .layout import GridSheet
    from .writer import LONG_DATA_NOTE
    ids = berth_ids(layout)
    out: List[Rule] = []
    for sh in layout.sheets:
        if not isinstance(sh, GridSheet):
            continue
        lead = " ".join(" ".join(x) for x in getattr(sh, "lead", []))
        for b in sh.blocks:
            tip, codes = ids.get((sh.name, b.label), ("", ()))
            if not tip:
                continue
            # (a long note goes across the day columns of the berth's box, and is read back from there: 5.0.33)
            said = [n for _k, n in sorted(b.notes.items())] + [
                (t, "") for _k, t in sorted(b.data_notes.items()) if len(t) > LONG_DATA_NOTE]
            notes = " ".join(" ".join(n) for n in said)
            src = f"{CHART_SOURCE}{sh.name}, {b.label}"
            n = _first_cars(b.capacity or "")
            if n:
                out.append(Rule("cars", sh.name, b.label, n, source=src, text=f"Capacity {b.capacity}",
                                tiploc=tip, codes=codes))
            # (a note that trains must be "CET'd" there says what is due, not that the road has CET: Q-029)
            cet = re.search(r"\bCET\b(?!['\u2019]d)", f"{b.label} {notes}")
            if cet:
                most = re.search(r"max(?:imum)?\s*(\d{1,2})\s*(?:cars?\s*)?CET", notes, re.I)
                out.append(Rule(CET_ROAD, sh.name, b.label, int(most.group(1)) if most else 0, source=src,
                                text=notes.strip() or b.label, tiploc=tip, codes=codes))
            if re.search(r"\bwash|\bCWM\b", f"{b.label} {notes}", re.I):
                out.append(Rule(WASH_AT, sh.name, b.label, source=src, text=notes.strip() or b.label, tiploc=tip,
                                codes=codes))
            if _NO_ATTACH.search(notes) or _NO_ATTACH.search(lead):
                out.append(Rule(NO_ATTACH, sh.name, b.label, source=src, text="NO ATTACH /DETACH Allowed",
                                tiploc=tip, codes=codes))
            rows = [" ".join(x for x in n if x) for n in said]
            for text in rows + [" ".join(rows)]:
                for fill, cars, targets in _blocks(re.sub(r"^\W*note\s*-\s*", "", text, flags=re.I), b.label):
                    filled = _in_sheet(fill, sh, ids) or (tip, codes)
                    blocked = tuple(x for t in targets for x in _in_sheet_all(t, sh, ids))
                    rule = Rule("block", sh.name, fill, max(cars, 0), tuple(targets), src, text,
                                tiploc=filled[0], codes=filled[1], block_codes=blocked)
                    if rule not in out:
                        out.append(rule)
                if any(r.what == "block" and r.source == src for r in out):
                    break
            sizes = re.fullmatch(r"\s*(\d{1,2})\s*/\s*(\d{1,2})\s*", b.capacity or "")
            via = [r for r in out if r.what == "block" and r.source == src and (r.tiploc, r.codes) != (tip, codes)]
            if sizes and via:
                out = [r for r in out if not (r.what == "cars" and r.source == src)]
                out.append(Rule(FORMATION, sh.name, b.label, blocks=(via[0].road,), source=src,
                                text=f"Capacity {b.capacity}", tiploc=tip, codes=codes,
                                block_codes=tuple((via[0].tiploc, c) for c in via[0].codes),
                                sizes=(int(sizes.group(1)), int(sizes.group(2)))))
    return _shared_capacity(out)


def _shared_capacity(rules: List[Rule]) -> List[Rule]:
    """(5.0.21, the owner) berths of one sheet that the XML cannot tell apart (one TIPLOC, the same road codes, as
    Preston Park's two sidings) hold their capacities together: one 'cars' rule with their sum, in place of each."""
    groups: Dict[Tuple[str, str, Tuple[str, ...]], List[Rule]] = defaultdict(list)
    for r in rules:
        if r.what == "cars" and r.tiploc:
            groups[(r.place, r.tiploc, tuple(sorted(r.codes)))].append(r)
    out: List[Rule] = []
    done: Set[Tuple[str, str, Tuple[str, ...]]] = set()
    for r in rules:
        k = (r.place, r.tiploc, tuple(sorted(r.codes)))
        shared = groups.get(k, []) if r.what == "cars" and r.tiploc else []
        if len(shared) < 2:
            out.append(r)
        elif k not in done:
            done.add(k)
            out.append(dataclasses.replace(
                r, road=" and ".join(x.road for x in shared), cars=sum(x.cars for x in shared),
                source=f"{CHART_SOURCE}{r.place}, " + " and ".join(x.road for x in shared),
                text=f"Capacity {sum(x.cars for x in shared)} together ("
                     + ", ".join(f"{x.road} {x.cars}" for x in shared) + ")"))
    return out


def _in_sheet(name: str, sheet, ids) -> Optional[Tuple[str, Tuple[str, ...]]]:
    """The berth of a chart sheet a note names ('Down Siding South' -> its 'Down Sdg S'), by words and number."""
    hits = _in_sheet_hits(name, sheet, ids)
    return hits[0] if len(hits) == 1 else None


def _in_sheet_all(name: str, sheet, ids) -> List[Tuple[str, str]]:
    return [(tip, c) for tip, codes in _in_sheet_hits(name, sheet, ids) for c in codes]


def _in_sheet_hits(name: str, sheet, ids) -> List[Tuple[str, Tuple[str, ...]]]:
    nw, nn = words(name)
    best: List[Tuple[int, Tuple[str, Tuple[str, ...]]]] = []
    for b in sheet.blocks:
        if (sheet.name, b.label) not in ids:
            continue
        bw, bn = words(b.label)
        if nn and not set(nn) & set(bn):
            continue
        score = len(nw & bw) * 2 - len((nw - bw) & (_KIND | {"down", "up", "north", "south", "back", "carriage"}))
        if score > 0 or (nn and set(nn) & set(bn) and not (nw - bw) & _KIND):
            best.append((score, ids[(sheet.name, b.label)]))
    if not best:
        return []
    top = max(x for x, _v in best)
    return [v for x, v in best if x == top]


def read_rulebook(path: str) -> List[Rule]:
    """Rules from a station-by-station rule book (.docx): each location's Berthing Capacity rows and Rules."""
    from rstools.fsutil import word_body
    root = word_body(path, str(path))
    w = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    lines: List[str] = []
    for p in root.iter(w + "p"):
        text = "".join(t.text or "" for t in p.iter(w + "t"))
        text = re.sub(r'\s*TC ".*$', "", text).replace("\xa0", " ").strip()
        if text and "PAGEREF" not in text:
            lines.append(text)
    return rules_from_lines(lines, os.path.basename(path))


def _is_operator(line: str) -> bool:
    return line.strip().lower().rstrip(":") in OPERATORS


def rules_from_lines(lines: Sequence[str], source: str) -> List[Rule]:
    """The rule book's rules from its lines of text (a paragraph or table cell each)."""
    out: List[Rule] = []
    place, section, road = "", "", ""
    shunts: Dict[str, Any] = {"mode": "", "bands": [], "route": "", "times": defaultdict(list)}
    n = len(lines)
    i = 0
    while i < n:
        line = lines[i].strip()
        ahead = [x.strip() for x in lines[i + 1:i + 4]]
        if (ahead and _is_operator(ahead[0])) or (len(ahead) >= 2 and ahead[0].startswith("(")
                                                    and _is_operator(ahead[1])) or (
                len(ahead) >= 3 and _is_operator(ahead[2]) and re.fullmatch(r"\d{1,2}", ahead[1] or "")):
            if not re.search(r"\d", line) and len(line) <= 40 and not line.endswith(":"):
                new = re.sub(r"\s*[-–]\s*cont(inued)?\.?$", "", line, flags=re.I)
                if new.lower() != place.lower():         # (a place 'continued' on the next page keeps its section)
                    _end_shunts(out, shunts, place, source)
                    place, section, road = new, "", ""
                    shunts = {"mode": "", "bands": [], "route": "", "times": defaultdict(list)}
                i += 1
                continue
        head = line.rstrip(":").strip().lower()
        if head in ("platform lengths", "platform length", "rules", "berthing capacity", "shunt moves",
                    "turnaround times", "general remarks", "general remark"):
            section, road = head, ""
            i += 1
            continue
        if not place:
            i += 1
            continue
        src = f"{source}: {place.title() if place.isupper() else place}"
        if section == "shunt moves" or (section in ("general remarks", "general remark", "rules")
                                        and _SHUNT_MODE.search(line)):
            section = "shunt moves"
            _shunt_line(line, shunts)
            i += 1
            continue
        if section == "berthing capacity":
            nxt = lines[i + 1].strip() if i + 1 < n else ""
            cars = _first_cars(nxt)
            if line and cars is not None and not re.fullmatch(r"\d{1,2}", line) and line.lower() != "platforms:":
                name = line.rstrip(":").replace("**", "").strip()
                if re.search(r"\(\s*CET\s*\)", name, re.I):
                    name = re.sub(r"\s*\(\s*CET\s*\)", "", name, flags=re.I).strip()
                    out.append(Rule(CET_ROAD, place, name, source=src, text=f"{line} {nxt}"))
                out.append(Rule("cars", place, name, cars, source=src, text=f"{line} {nxt}"))
                m = re.search(r"\((\d+) electrified\)", nxt, re.I)
                if m:
                    out.append(Rule("cars", place, name, int(m.group(1)), source=src, text=f"{line} {nxt}"))
                i += 2
                continue
        elif section in ("rules", "general remarks", "general remark"):
            short = len(line) <= 45 and not line.endswith(".") and not re.search(r"\d{3,}|\bmin", line, re.I)
            inline = re.match(r"(.+?):-\s*(.+)$", line)
            if inline:
                road, line = inline.group(1).strip(), inline.group(2)
                road = re.sub(r"^" + re.escape(place) + r"\s*", "", road, flags=re.I) or road
            elif short and not _NO_ATTACH.search(line):
                road = "" if line.rstrip(":").lower() in ("general", "attaching / detaching", "attaching/detaching",
                                                          "platforms") else line.rstrip(":").strip()
                if re.search(r"\bCET\b", road) and not re.search(r"\bno\s+CET\b", road, re.I):
                    out.append(Rule(CET_ROAD, place, road, source=src, text=line))
                i += 1
                continue
            if _NO_ATTACH.search(line) and not re.search(r"\b(only|before)\b.*\bplatform", line, re.I):
                out.append(Rule(NO_ATTACH, place, road, source=src, text=line))
            for fill, cars, targets in _blocks(line, road):
                out.append(Rule("block", place, fill, cars, tuple(targets), src, line))
            m = _NO_700.search(line)
            if m:
                out.append(Rule(NO_700, place, road, source=src, text=line))
        i += 1
    _end_shunts(out, shunts, place, source)
    # (a Rules heading's 'No 3 CET Road' named as the place's capacities name it, which may come after it)
    return [Rule(r.what, r.place, _cet_road(r.road, r.place, out), r.cars, source=r.source, text=r.text)
            if r.what == CET_ROAD and re.search(r"\bCET\b", r.road) else r for r in out]


_WASHER = re.compile(r"carriage wash|\bwasher\b|\bCWM\b|washing facilit", re.I)
_NO_WASH = re.compile(r"\bno\b[^.;]{0,30}(wash|cwm)|not (?:for|via) (?:the )?(?:carriage )?wash", re.I)
_CET_FACILITY = re.compile(r"\bCET\b", re.I)
_NO_CET = re.compile(r"\bno\b[^.;]{0,30}\bCET\b|not for CET|must have been[^.;]*\bCET", re.I)
_SHUNT_MODE = re.compile(r"^(no wash or cet|wash only|cet only|wash\s*&\s*cet|wash and cet|"
                         r"(not )?via (the )?carriage wash(ing)? machine)\s*:?$", re.I)
_BAND = re.compile(r"^(?:up to (\d{1,2})|(\d{1,2})\s*(?:-|to)\s*(\d{1,2}))\s*cars?$", re.I)
_MINS = re.compile(r"^(\d{1,3})\s*mins?(?:\s*\+.*)?$", re.I)


def _band(text: str) -> Optional[Tuple[int, int]]:
    """'Up to 9 cars' -> (1, 9), '10-12 cars' / '9 to 12 cars' -> (10, 12) / (9, 12), else None."""
    m = _BAND.match(text.strip())
    if not m:
        return None
    return (1, int(m.group(1))) if m.group(1) else (int(m.group(2)), int(m.group(3)))


def _shunt_line(line: str, st: Dict[str, Any]) -> None:
    """One line of a rule book's Shunt Moves: a heading ('WASH ONLY:', 'VIA CARRIAGE WASHING MACHINE') sets what the
    times below it are for; a band ('Up to 9 cars') then its time ('20 mins'), or a table's bands then a route
    ('Station to Shed') and a time for each band."""
    text = line.strip()
    m = _SHUNT_MODE.match(text)
    if m:
        h = m.group(1).lower()
        st["mode"] = ("" if h.startswith(("no wash", "not via")) else "wash cet" if "&" in h or " and " in h
                      else "cet" if h.startswith("cet") else "wash")
        st["bands"], st["route"], st["band"], st["col"] = [], "", None, 0
        return
    if not st["mode"]:
        return
    band = _band(text)
    mins = _MINS.match(text)
    if band is not None:
        if st.get("route"):                              # (a new table's header after a route's row)
            st["bands"], st["route"] = [], ""
        st["bands"].append(band)
        st["band"] = band
        return
    if mins is not None:
        secs = int(mins.group(1)) * 60
        if st.get("route") and st["bands"]:
            if st["col"] < len(st["bands"]):
                lo, hi = st["bands"][st["col"]]
                st["times"][st["mode"]].append((lo, hi, secs, st["route"]))
            st["col"] += 1
        elif st.get("band") is not None:
            lo, hi = st["band"]
            st["times"][st["mode"]].append((lo, hi, secs, ""))
            st["band"] = None
        return
    if re.search(r"\bto\b", text, re.I) and len(text) <= 40 and not re.search(r"\d", text):
        st["route"], st["col"] = " ".join(text.lower().split()), 0


def _end_shunts(out: List[Rule], st: Dict[str, Any], place: str, source: str) -> None:
    """The place's wash and CET shunt times as rules (a wash with CET only says both are there)."""
    if not place:
        return
    src = f"{source}: {place.title() if place.isupper() else place}"
    times = st["times"]
    if times.get("wash") or times.get("wash cet"):
        out.append(Rule(WASH_AT, place, source=src, text="Shunt moves with a wash",
                        times=tuple(times.get("wash") or ())))
    if times.get("cet"):
        out.append(Rule(CET_AT, place, source=src, text="Shunt moves with CET", times=tuple(times["cet"])))


def _cet_road(road: str, place: str, out: List[Rule]) -> str:
    """A rule book's 'No 3 CET Road' as the place's own name for that road where its capacities name one with the
    same number that is not a platform ('No 3 Sdg'), else its words without 'CET'."""
    bare = " ".join(re.sub(r"\bCET\b", " ", road).split())
    _w, nums = words(bare)
    for r in out:
        if r.what == "cars" and r.place == place and nums and words(r.road)[1] == nums \
                and "platform" not in words(r.road)[0]:
            return r.road
    return bare


def read_tpr_rules(path: str, places: Sequence[str]) -> List[Rule]:
    """Rules from a TPR PDF: under each station's heading (one of `places`, the XML's and the chart's place names),
    its Berthing Facilities rows and the sentences on 12-car 700s, attaching, blocking and stabling."""
    from rstools.timetable.tpr import read_tpr
    doc = read_tpr([path])
    items: List[Tuple[int, int, str, list]] = []
    for k, t in enumerate(doc.tables):
        items.append((t.pages[0] if t.pages else 0, k, "t", [t.title, t.headers] + list(t.rows)))
    for k, (_sec, text, page) in enumerate(doc.paragraphs):
        items.append((page, 10 ** 6 + k, "p", [text]))
    return rules_from_tpr_items([(kind, body) for _pg, _k, kind, body in sorted(items, key=lambda x: (x[0], x[1]))],
                                places, _tpr_source(path))


def _tpr_source(path: str) -> str:
    """A TPR as a rule's source: 'TPR' and its file's name, said once ('TPR 2027 V4 SX', not 'TPR TPR 2027 V4 SX')."""
    stem = os.path.splitext(os.path.basename(path))[0]
    return stem if re.match(r"TPR\b", stem, re.I) else f"TPR {stem}"


def _place_of(text: str, starts: Dict[str, FrozenSet[str]]) -> str:
    """`text` as a place heading ('Horsham', 'Brighton Wall Sidings', 'Streatham Hill Berthing Facilities'), else ''."""
    t = " ".join(str(text or "").split())
    t = re.sub(r"\s*berthing facilities$", "", t, flags=re.I)
    if not t or len(t) > 45 or not t[0].isalpha() or re.search(r"\d{2,}|margin|allowance|headway|dwell|"
                                                                  r"connectional|permissive|adjustment|planning|"
                                                                  r"restriction|movement|limit of", t, re.I):
        return ""
    ws, _n = words(t)
    first = t.split()[0].lower()
    return t if ws and any(first == f and ws <= allw | ws for f, allw in starts.items()) else ""


def rules_from_tpr_items(items: Sequence[Tuple[str, list]], places: Sequence[str], source: str) -> List[Rule]:
    """The TPR's rules from its tables ('t': [title, headers, row...]) and paragraphs ('p': [text]), in page order."""
    starts: Dict[str, FrozenSet[str]] = {}
    for p in places:
        ws, _n = words(p)
        if p.split():
            first = p.split()[0].lower()
            starts[first] = starts.get(first, frozenset()) | ws
    out: List[Rule] = []
    place = ""
    berthing = False
    for kind, body in items:
        texts: List[List[str]] = []
        if kind == "t":
            title, headers, rows = body[0], body[1], body[2:]
            texts = [[title]] + [list(headers)] + [list(r) for r in rows]
        else:
            texts = [[body[0]]]
        for cells in texts:
            cells = [" ".join(str(c or "").split()) for c in cells]
            filled = [c for c in cells if c]
            if not filled:
                continue
            joined = " | ".join(filled)
            if len(filled) == 1:
                hit = _place_of(filled[0], starts)
                if hit:
                    place, berthing = hit, "berthing facilities" in filled[0].lower()
                    continue
            if re.search(r"berthing facilities|overnight berthing", joined, re.I):
                berthing = True
                lead = re.split(r"\s*berthing facilities", filled[0], flags=re.I)[0]
                if lead and _place_of(lead, starts):
                    place = _place_of(lead, starts)
            elif re.search(r"connectional allowance|dwell times|junction margins|headways?\b", joined, re.I):
                berthing = False
            washer = _WASHER.search(joined)
            if washer and not _NO_WASH.search(joined):
                lead = _place_of(joined[:washer.start()].strip(" -|"), starts)
                if lead:                                   # 'Littlehampton Washer Road', 'St Leonards CWM/CET Road'
                    out.append(Rule(WASH_AT, lead, source=f"{source}: {lead}", text=joined))
            if not place:
                continue
            src = f"{source}: {place}"
            if berthing and len(filled) >= 2 and not re.match(r"\d", filled[0]) and \
                    not re.fullmatch(r"(location|siding|platform)?", filled[0].lower()):
                note = " ".join(filled[1:])
                if _CET_FACILITY.search(note) and not _NO_CET.search(note):
                    out.append(Rule(CET_ROAD, place, filled[0], source=src, text=joined))
                if _WASHER.search(note) and not _NO_WASH.search(note):
                    out.append(Rule(WASH_AT, place, filled[0], source=src, text=joined))
            if berthing and len(filled) >= 2 and not re.fullmatch(r"(location|siding|platform)?", filled[0].lower()):
                cars = _first_cars(filled[1])
                if cars is not None and not re.match(r"\d", filled[0]):
                    note = " ".join(filled[2:])
                    m = re.search(r"maximum (\d+) cars", note, re.I)
                    holds = re.search(r"can hold (\d+) cars? but will block", note, re.I)
                    # 'Can hold 10 cars but will block...': the column's number is where it starts to block
                    most = int(holds.group(1)) if holds else min(cars, int(m.group(1))) if m else cars
                    out.append(Rule("cars", place, filled[0], most, source=src, text=joined))
                    if _NO_700.search(note):
                        out.append(Rule(NO_700, place, filled[0], source=src, text=note))
                    if _NO_ATTACH.search(note):
                        out.append(Rule(NO_ATTACH, place, filled[0], source=src, text=note))
                    for fill, n, targets in _blocks(note, filled[0]):
                        out.append(Rule("block", place, fill, cars if n < 0 else n, tuple(targets), src, note))
                    continue
            if _NO_STABLING.search(joined) and len(filled) >= 2:
                out.append(Rule("cars", filled[0], "", 0, source=src, text=joined))
                continue
            for sentence in re.split(r"(?<=\.)\s+", joined):
                m = _NO_700.search(sentence)
                if m and berthing:
                    target = re.sub(r"^" + re.escape(place) + r"\s*", "", m.group(1), flags=re.I)
                    whole = re.search(r"this station", m.group(1), re.I)
                    out.append(Rule(NO_700, place, "" if whole else target, source=src, text=sentence))
                m = re.search(r"attaching and detaching is not permitted in (.+?)(?: for\b|\.|$)", sentence, re.I)
                if m:
                    for part in re.split(r"\s+and\s+(?=[A-Z])", m.group(1)):
                        out.append(Rule(NO_ATTACH, place, part.strip(), source=src, text=sentence))
    return out


# ------------------------------------------------------------------------------------------- matching
@dataclass(frozen=True)
class Road:
    """A platform or road the XML uses: its TIPLOC, code, and the words of its place's name and its own."""
    tiploc: str
    code: str
    place: FrozenSet[str]
    own: FrozenSet[str]
    nums: Tuple[int, ...]
    platform: bool
    labelled: bool = False          # named by the chart's own berth label (so its place's words say less)
    firsts: FrozenSet[str] = frozenset()    # the first word of its place's names


def roads_of(pairs: Iterable[Tuple[str, str]], names: Dict[str, str], layout=None) -> List[Road]:
    """Every (TIPLOC, road) of the XML as a Road: by the chart's own name for it where the layout has one, else by its
    code ('S2': siding 2) or, for a siding with a TIPLOC of its own and no code, its place's name."""
    out: List[Road] = []
    labels: Dict[Tuple[str, str], List[Tuple[str, str]]] = defaultdict(list)
    pairs = sorted(set(pairs))
    for (sheet, label), (tip, codes) in (berth_ids(layout) if layout is not None else {}).items():
        for c in codes:
            for each in ([pc for pt, pc in pairs if pt == tip] if c == "*" else [c]):
                labels[(tip, each)].append((sheet, label))
    def first(name: str) -> str:
        w = next((x for x in re.split(r"[^a-z0-9]+", str(name).lower()) if x), "")
        return _SAME.get(w, w)
    for tip, code in pairs:
        place, _n = words(names.get(tip, tip))
        own, nums, plat = code_words(code) if code else (place, (), False)
        named = labels.get((tip, code), [])
        for sheet, label in named:
            sw, _sn = words(sheet)
            lw, ln = words(label)
            out.append(Road(tip, code, sw | place, lw | (frozenset() if code else place), ln or nums,
                            plat or "platform" in lw, True, frozenset({first(sheet), first(names.get(tip, tip))})))
        if not named:
            out.append(Road(tip, code, place, own, nums, plat, False, frozenset({first(names.get(tip, tip))})))
    return out


_GENERIC = {"central", "regis", "international", "airport", "parkway", "town", "junction"}
_KIND = {"siding", "platform", "road", "loop", "shed", "carriage", "reception", "depot", "bay", "yard"}
_SIDES = _KIND | {"down", "up", "north", "south", "middle", "back", "wall", "goods", "branch", "park", "jubilee"}


def match(place: str, road: str, roads: Sequence[Road]) -> Tuple[Set[Tuple[str, str]], str]:
    """The (TIPLOC, road) pairs a place and road (in a source's words) name, and '' or why none is matched. The
    place is found by its first word ('Bognor Regis' finds Bognor Regis and Bognor Sidings), the road by its number
    and words, the place's other words breaking a tie."""
    pw, _pn = words(place)
    if re.match(r"\s*(these|this|the)\s+(sidings?|station|roads?)\b", road or "", re.I):
        road = ""
    first = next((_SAME.get(w, w) for w in re.split(r"[^a-z0-9]+", str(place).lower()) if _SAME.get(w, w) in pw), "")
    need = pw - _GENERIC
    here = [r for r in roads if first and first in r.firsts and need <= r.place | r.own]
    if not here:
        return set(), "the place is not in the XML"

    def pscore(r: Road) -> int:
        return len(pw & r.place) - len(r.place - pw - _SIDES - {"sidings"}) // 2
    if not road:
        top = max(pscore(r) for r in here)
        return {(r.tiploc, r.code) for r in here if pscore(r) == top}, ""
    rw, rn = words(road)
    many = bool(re.search(r"\b(all|sdgs|sidings|sheds|roads|platforms)\b|&|\d\s*-\s*\d|/", road, re.I))
    if re.search(r"\d\s*-\s*\d", road):
        m = re.search(r"(\d+)\s*-\s*(\d+)", road)
        if m:
            rn = tuple(range(int(m.group(1)), int(m.group(2)) + 1))
    wanted = rw - (pw - _SIDES)
    if not wanted and not rn:
        return set(), "no road named"
    scored: Dict[Tuple[str, str], Tuple[int, Tuple[int, ...]]] = {}
    for r in here:
        if rn and not set(rn) & set(r.nums):
            continue
        if "platform" in wanted and not r.platform:
            continue
        if r.platform and "platform" not in wanted and wanted & {"siding", "road", "shed", "depot", "loop"}:
            continue
        have = r.own if r.labelled else r.own | (r.place - pw)
        hit = len(wanted & have)
        if not hit and (not rn or wanted - {"platform", "siding"}):
            continue
        if not rn and wanted - have:
            continue                    # ('Up Platform Loop' is not every platform)
        score = (2 * hit - len((wanted - have) & _SIDES) - len((have & _SIDES) - wanted)) * 3 + pscore(r)
        key = (r.tiploc, r.code)
        if key not in scored or score > scored[key][0]:
            scored[key] = (score, tuple(set(rn) & set(r.nums)))
    if not scored:
        return set(), "no platform or road of the XML matches"
    if rn:
        got: Set[Tuple[str, str]] = set()
        for n in rn:
            with_n = {k: v for k, (v, ns) in scored.items() if n in ns}
            if not with_n:
                continue
            top = max(with_n.values())
            hits = {k for k, v in with_n.items() if v == top}
            if len({t for t, _c in hits}) > 1:
                return set(), "more than one road matches: " + ", ".join(f"{t} {c}" for t, c in sorted(hits))
            got |= hits
        return got, ""
    top = max(v for v, _ns in scored.values())
    hits = {k for k, (v, _ns) in scored.items() if v == top}
    if len({t for t, _c in hits}) > 1 and not many:
        return set(), "more than one road matches: " + ", ".join(f"{t} {c}" for t, c in sorted(hits))
    return hits, ""


def at_place(place: str, roads: Sequence[Road]) -> Set[str]:
    """Every TIPLOC of a place, in a source's words, its sidings and depots included ('Eastbourne' finds Eastbourne
    and Eastbourne Sidings), found by its first word as match() finds it."""
    pw, _pn = words(place)
    first = next((_SAME.get(w, w) for w in re.split(r"[^a-z0-9]+", str(place).lower()) if _SAME.get(w, w) in pw), "")
    need = pw - _GENERIC - _SIDES - {"sidings"}
    return {r.tiploc for r in roads if first and first in r.firsts and need <= r.place | r.own}


Times = Tuple[Tuple[int, int, int, str], ...]


@dataclass
class Facilities:
    """Where CET and washing can be done, from the rules read (FACILITY_KINDS). A place no source says anything about
    is left to the plan, as before (None from can_cet / can_wash)."""
    cet_roads: Set[Tuple[str, str]] = field(default_factory=set)          # (TIPLOC, road)
    cet_reach: Dict[Tuple[str, str], int] = field(default_factory=dict)   # the cars CET reaches from the end
    cet_named: Set[str] = field(default_factory=set)    # TIPLOCs of places whose CET roads a source names
    wash: Set[str] = field(default_factory=set)         # TIPLOCs of places with a carriage washer
    wash_read: bool = False                             # any source named a washer anywhere
    wash_times: Dict[str, Times] = field(default_factory=dict)
    cet_times: Dict[str, Times] = field(default_factory=dict)
    places: Dict[str, FrozenSet[str]] = field(default_factory=dict)    # a washer's TIPLOC -> its place's TIPLOCs

    def can_cet(self, loc: str, road: str) -> Optional[bool]:
        """At a place whose CET roads are named, whether this is one; elsewhere True where CET is done on the way
        in, None where no source says."""
        if loc in self.cet_named:
            return (loc, road) in self.cet_roads
        return True if loc in self.cet_times else None

    def can_wash(self, loc: str) -> Optional[bool]:
        """True at a place with a washer, False elsewhere once any source names washers, else None."""
        return True if loc in self.wash else False if self.wash_read else None


def facilities(placed: Sequence[Placed], roads: Sequence[Road]) -> Facilities:
    """The Facilities the placed rules name."""
    out = Facilities()
    for p in placed:
        r = p.rule
        if r.what not in FACILITY_KINDS:
            continue
        tips = at_place(r.place, roads) | ({r.tiploc} if r.tiploc else set()) | {t for t, _c in p.roads}
        if r.what == CET_ROAD:
            if not p.roads:
                continue
            out.cet_roads |= p.roads
            out.cet_named |= tips
            for k in p.roads:
                if r.cars:
                    out.cet_reach[k] = max(out.cet_reach.get(k, 0), r.cars)
        elif r.what == WASH_AT:
            out.wash_read = True
            out.wash |= tips
            for t in tips:
                out.places[t] = out.places.get(t, frozenset()) | frozenset(tips)
            if r.times:
                for t in tips:
                    out.wash_times[t] = tuple(r.times)
        elif r.what == CET_AT and r.times:
            for t in tips:
                out.cet_times[t] = tuple(r.times)
                out.places[t] = out.places.get(t, frozenset()) | frozenset(tips)
    return out


def needed(times: Times, cars: int, route: str = "") -> Optional[int]:
    """The shunt's time for a train of `cars` on `route` ('station to shed'; '' any): the route's own where the
    times name it, else the least of those for its length; None when no band holds it."""
    fits = [(secs, rt) for lo, hi, secs, rt in times if lo <= cars <= hi]
    if not fits:
        return None
    own = [secs for secs, rt in fits if rt == route]
    return min(own) if own else min(secs for secs, _rt in fits)


def place_all(rules: Sequence[Rule], roads: Sequence[Road]) -> List[Placed]:
    """Each rule matched to the XML's roads (a chart's rule keeps its own TIPLOC and codes)."""
    out: List[Placed] = []
    for r in rules:
        if r.tiploc:
            got = {(r.tiploc, c) for c in r.codes if c != "*"}
            if "*" in r.codes:
                got |= {(x.tiploc, x.code) for x in roads if x.tiploc == r.tiploc} or {(r.tiploc, "")}
            why = "" if got else "the chart's berth has no platform or road code"
        else:
            got, why = match(r.place, r.road, roads)
        blocked: Set[Tuple[str, str]] = {b for b in r.block_codes if b[1] != "*"}
        for tip, c in r.block_codes:
            if c == "*":
                blocked |= {(x.tiploc, x.code) for x in roads if x.tiploc == tip} or {(tip, "")}
        for b in ([] if r.block_codes else r.blocks):
            hit, bwhy = match(r.place, _whole(b, r.road), roads)
            if not hit and not why:
                why = f"what it blocks ({b}): {bwhy}"
            blocked |= hit
        if r.what == "cars" and len(got) > 1 and r.cars > 24 and not why:
            why = "a total for several platforms or roads, so not checked road by road"
            got = set()
        out.append(Placed(r, set(got), blocked - set(got), why))
    return out


def _whole(target: str, road: str) -> str:
    """A blocked road named in short ('No 3', 'all Carriage Sdgs') with the kind of road the rule is about."""
    tw, _tn = words(target)
    if tw - {"platform"}:
        return target
    rw, _rn = words(road)
    return f"{target} {' '.join(sorted(rw & _KIND))}"


# ------------------------------------------------------------------------------------------- gathering
def gather(rule_files: Sequence[str], places: Sequence[str], layout=None,
           log: Callable[[str], None] = lambda m: None) -> Tuple[List[Rule], List[str]]:
    """Every rule: the chart's (from `layout`), then each TPR (.pdf) and rule book (.docx) the planner named.
    Returns the rules and warnings for files that could not be read."""
    out = from_layout(layout) if layout is not None else []
    warnings: List[str] = []
    from rstools.crew import compendium
    out += from_crew_rules(compendium.load(warn=warnings.append))
    for path in rule_files:
        name = os.path.basename(path)
        try:
            if path.lower().endswith(".docx"):
                log(f"Reading rules from {name}")
                out += read_rulebook(path)
            elif path.lower().endswith(".pdf"):
                log(f"Reading rules from {name}")
                out += _cached(path, places)
            else:
                warnings.append(f"Berthing rules: '{name}' is not a TPR (.pdf) or rule book (.docx), so it was left "
                                "out.")
        except (OSError, ValueError, zipfile.BadZipFile, KeyError, RuntimeError, ET.ParseError, RecursionError) as exc:
            warnings.append(f"Berthing rules: '{name}' could not be read ({because(exc)}), so its rules were left out.")
    return out, warnings


_ROAD_START = re.compile(r"\b(up|down|no|platforms?|sidings?|sdgs?|loops?|yard|depot|shed|berthing|carriage|"
                         r"station)\b", re.I)


def _place_and_road(text: str) -> Tuple[str, str]:
    """'Horsham Down Siding South' -> ('Horsham', 'Down Siding South'); a road that says 'station' is the whole
    place ('Tattenham Corner station and siding')."""
    m = _ROAD_START.search(text)
    if not m or m.start() == 0:
        return text.strip(), ""
    road = text[m.start():].strip()
    return text[:m.start()].strip(), "" if re.search(r"\bstation\b", road, re.I) else road


def from_crew_rules(lists: Dict[str, List[Dict[str, str]]]) -> List[Rule]:
    """The berthing rules in the compendium's lists kept in the data folder (rstools.crew.compendium.load)."""
    out: List[Rule] = []
    for row in lists.get("running_lines", []):
        classes = tuple(row.get("Classes", "").split())
        if classes:
            out.append(Rule(CLASS_ONLY, row.get("Place", ""), row.get("Lines", ""), source=row.get("Source", ""),
                            text=f"{row.get('Place', '')} {row.get('Lines', '')}: class "
                                 f"{' and '.join(classes)} only".replace("  ", " "), classes=classes))
    for name, kind in (("full_berth", FULL_BERTH), ("by_association", BY_ASSOCIATION)):
        for row in lists.get(name, []):
            said = row.get("Place") or row.get("Siding") or ""
            place, road = _place_and_road(said)
            out.append(Rule(kind, place, road, source=row.get("Source", ""), text=said))
    for row in lists.get("depot_prep", []):
        place, road = _place_and_road(row.get("Depot", ""))
        classes = tuple(row.get("Classes", "").split())
        out.append(Rule(DEPOT_PREP, place, road, source=row.get("Source", ""), classes=classes,
                        text=f"Class {' and '.join(classes)} at {row.get('Depot', '')}: drivers only prepare to "
                             "couple (PC)"))
    # (once each: two operators' compendiums, each kept, can give one rule)
    return list({(r.what, r.place, r.road, r.classes, r.text): r for r in reversed(out) if r.place}.values())[::-1]


_CACHE: Dict[Tuple[str, int, float, int], List[Rule]] = {}


def _cached(path: str, places: Sequence[str]) -> List[Rule]:
    """A TPR's rules, read once per run of the app for each version of the file (reading one takes a while)."""
    st = os.stat(path)
    key = (os.path.abspath(path), st.st_size, st.st_mtime, hash(tuple(sorted(places))))
    if key not in _CACHE:
        _CACHE[key] = read_tpr_rules(path, places)
    return _CACHE[key]


# ------------------------------------------------------------------------------------------- the checks
_JOINS = {"ATTACH", "ATTTT", "DETACH", "DETTT"}


_DAY, _WEEK = 86400, 7 * 86400


def _spells(links: Sequence) -> Dict[Tuple[str, str], List[Tuple[int, int, Any]]]:
    """Each road's units, (TIPLOC, road) -> [(arrival, departure, link)] in seconds from Monday 00:00; a unit with no
    departure in the week stays to noon the next day."""
    spells: Dict[Tuple[str, str], List[Tuple[int, int, Any]]] = defaultdict(list)
    for lk in links:
        a = lk.day * _DAY + lk.arrived
        if lk.next_day >= 0:
            b = lk.next_day * _DAY + lk.left
            while b <= a:
                b += _WEEK
        else:
            b = max(a + 1, (lk.day + 1) * _DAY + _DAY // 2)
        spells[(lk.loc, lk.road)].append((a, b, lk))
    return spells


def _there_at(spells: Sequence[Tuple[int, int, Any]], t: int) -> List:
    """The units on a road at a moment (seconds from Monday 00:00), round the week."""
    t %= _WEEK
    return [u for a, b, u in spells for w in (-_WEEK, 0, _WEEK) if a + w <= t < b + w]


def _access(lk) -> List[int]:
    """When a unit needs the way onto its road: as it comes in and, when it leaves in the week, as it leaves."""
    a = lk.day * _DAY + lk.arrived
    return [a] + ([lk.next_day * _DAY + lk.left] if lk.next_day >= 0 else [])


def _too_much(rule: Rule, units: Sequence, cars_of: Callable[[str], Optional[int]],
              total: Callable[[Sequence], int]) -> bool:
    """Whether the units on a road at one moment block the roads its rule names: a formation other than the
    rule's sizes (FORMATION), else more cars than it allows."""
    if rule.what == FORMATION:
        return any(n not in rule.sizes for n in _formations(units, cars_of))
    return total(units) > rule.cars


def _at_once(links: Sequence, total: Callable[[Sequence], int]) -> Dict[Tuple[str, str], Dict[int, Tuple]]:
    """For each road and night, the most cars on it at one time that night, the units there then, and every unit
    there that night: (TIPLOC, road) -> night -> (cars, the units there at the peak, all).
    A unit is there from its arrival to its departure, round the week; one with no departure in the week is
    counted for its own night only (to noon the next day). A night runs from noon to noon."""
    out: Dict[Tuple[str, str], Dict[int, Tuple]] = {}
    for k, got in _spells(links).items():
        round_week = [(a + w, b + w, u) for a, b, u in got for w in (-_WEEK, 0, _WEEK)]
        nights: Dict[int, Tuple] = {}
        for a, _b, _u in round_week:
            if not 0 <= a < _WEEK:
                continue
            here = [u for x, y, u in round_week if x <= a < y]
            night = ((a - _DAY // 2) // _DAY) % 7
            cars = total(here)
            best = nights.get(night)
            if best is None or cars > best[0]:
                nights[night] = (cars, here, best[2] if best else [])
            seen = nights[night][2]
            for u in here:
                if not any(u is v for v in seen):
                    seen.append(u)
        out[k] = nights
    return out


def _over_full(placed: Sequence[Placed], links: Sequence, cars_of: Callable[[str], Optional[int]]
               ) -> Iterator[Tuple[str, str, Rule, Dict[int, Tuple]]]:
    """Each road with more cars on it at once than it holds: (TIPLOC, road, the rule with its cars, {night: (cars, the
    units there then, all)}), in order. (17 Dec 2026, the owner: 'over capacity' where there is room) The cars are
    those there at one time, from each unit's arrival and departure: a unit that leaves before another comes is not
    counted with it."""
    most: Dict[Tuple[str, str], Rule] = {}
    for p in placed:
        for k in p.roads if p.rule.what == "cars" else ():
            if k not in most or p.rule.cars < most[k].cars:
                most[k] = p.rule
    for (loc, rd), nights in sorted(_at_once(links, lambda us: sum(cars_of(u.fleet) or 0 for u in us)).items()):
        rule = most.get((loc, rd))
        over = {night: got for night, got in nights.items() if got[0] > rule.cars} if rule is not None else {}
        if rule is not None and over:
            yield loc, rd, rule, over


def _night_runs(nights: Iterable[int]) -> str:
    """Weekday nights in words, three or more in a row as one: 'Monday to Sunday nights', 'Tuesday night'."""
    from rstools.days import DAY_NAMES
    runs: List[List[int]] = []
    for n in sorted(set(nights)):
        if runs and n == runs[-1][-1] + 1:
            runs[-1].append(n)
        else:
            runs.append([n])
    said = [t for r in runs for t in ([f"{DAY_NAMES[r[0]]} to {DAY_NAMES[r[-1]]}"] if len(r) > 2 else
                                      [DAY_NAMES[n] for n in r])]
    return (", ".join(said[:-1]) + " and " + said[-1] if len(said) > 1 else said[0]) + " night" + \
        ("s" if sum(map(len, runs)) > 1 else "")


def _formations(units: Sequence, cars_of: Callable[[str], Optional[int]]) -> List[int]:
    """The cars of each formation among a night's units at a berth: those one train brought in together."""
    by_train: Dict[Tuple[int, str], int] = defaultdict(int)
    for u in units:
        by_train[(u.day, u.train_in)] += cars_of(u.fleet) or 0
    return sorted(by_train.values())


def _said(r: Rule) -> str:
    return f"{r.text.strip()} ({r.source})" if r.text else f"({r.source})"


def check(placed: Sequence[Placed], best: Dict, links: Sequence, road, cars_of: Callable[[str], Optional[int]]):
    """Every unit that breaks a rule, as rstools.berthing.activities.Missing (kinds RULE_KINDS): attaching or
    detaching on a road where it is not allowed (planned in a diagram, or a formation that changes overnight at the
    berth), more cars on a road on a night than it holds, a unit on a road blocked that night by the cars on
    another, and a 12-car Class 700 where it must not be planned. `cars_of(fleet)`: a unit's cars."""
    from rstools.days import DAY_NAMES
    from .activities import Missing, _day_words, _units
    banned: Dict[Tuple[str, str], Rule] = {}
    no700: Dict[Tuple[str, str], Rule] = {}
    notes: Dict[str, Dict[Tuple[str, str], Rule]] = defaultdict(dict)       # CLASS_ONLY and the NOTE_KINDS
    blocking: List[Placed] = []
    for p in placed:
        if not p.roads:
            continue
        for k in p.roads:
            if p.rule.what == NO_ATTACH:
                banned.setdefault(k, p.rule)
            elif p.rule.what == NO_700:
                no700.setdefault(k, p.rule)
            elif p.rule.what in (CLASS_ONLY,) + NOTE_KINDS:
                notes[p.rule.what].setdefault(k, p.rule)
        if p.rule.what in ("block", FORMATION) and p.blocks:
            blocking.append(p)
    grouped: Dict[Tuple, List[Tuple[int, str]]] = defaultdict(list)

    def add(kind: str, key: str, at: Tuple[int, str], loc: str, rd: str, tin: str, tout: str, why: str,
            ends: bool = True) -> None:
        grouped[(kind, key, loc, rd, tin, tout, why, ends)].append(at)
    # attaching and detaching planned in the diagrams
    for (day, _k), d in sorted(best.items(), key=lambda kv: kv[0]):
        for n, loc, ids in d.stops:
            joins = sorted(set(ids) & _JOINS)
            if not joins:
                continue
            rd, tin, tout = "", "", ""
            if n > 0 and d.moves[n - 1].dest == loc:
                rd, tin = road(d, d.moves[n - 1], loc, True), d.moves[n - 1].train
            if n < len(d.moves) and d.moves[n].origin == loc:
                rd = rd or road(d, d.moves[n], loc, False)
                tout = d.moves[n].train
            rule = banned.get((loc, rd))
            if rule is not None:
                add(NO_ATTACH, d.key, (day, d.key), loc, rd, tin, tout,
                    f"{' and '.join(joins)} planned here, where attaching and detaching is not allowed: {_said(rule)}",
                    ends=n > 0)
    # overnight at the berth
    for lk in links:
        a, nx = best.get((lk.day, lk.key)), best.get((lk.next_day, lk.next_key)) if lk.next_key else None
        rule = banned.get((lk.loc, lk.road))
        if rule is not None and a is not None and nx is not None and a.moves and nx.moves:
            came, goes = _units(a.moves[-1]), _units(nx.moves[0])
            if came != goes:
                add(NO_ATTACH, lk.key, (lk.day, lk.key), lk.loc, lk.road, lk.train_in, lk.train_out,
                    f"It berths as {came} and leaves as {goes} units, where attaching and detaching is not allowed: "
                    f"{_said(rule)}")
        rule = no700.get((lk.loc, lk.road))
        if rule is not None and lk.fleet.split("/")[0] == "700" and (cars_of(lk.fleet) or 0) >= 12:
            add(NO_700, lk.key, (lk.day, lk.key), lk.loc, lk.road, lk.train_in, lk.train_out,
                f"A 12-car Class 700 berths here: {_said(rule)}")
        cls = lk.fleet.split("/")[0]
        rule = notes[CLASS_ONLY].get((lk.loc, lk.road))
        if rule is not None and cls and cls not in rule.classes:
            add(CLASS_ONLY, lk.key, (lk.day, lk.key), lk.loc, lk.road, lk.train_in, lk.train_out,
                f"A Class {cls} berths on this running line: {_said(rule)}")
        rule = notes[FULL_BERTH].get((lk.loc, lk.road))
        if rule is not None:
            add(FULL_BERTH, lk.key, (lk.day, lk.key), lk.loc, lk.road, lk.train_in, lk.train_out,
                f"Fully berthed and prepped every night here: {_said(rule)}")
        rule = notes[DEPOT_PREP].get((lk.loc, lk.road))
        if rule is not None and (not rule.classes or cls in rule.classes):
            add(DEPOT_PREP, lk.key, (lk.day, lk.key), lk.loc, lk.road, lk.train_in, lk.train_out,
                f"Prepped by depot staff: {_said(rule)}")
        rule = notes[BY_ASSOCIATION].get((lk.loc, lk.road))
        if rule is not None:
            add(BY_ASSOCIATION, lk.key, (lk.day, lk.key), lk.loc, lk.road, lk.train_in, lk.train_out,
                f"Any driver who signs the main line may work it: {_said(rule)}")

    def total(units: Sequence) -> int:
        return sum(cars_of(u.fleet) or 0 for u in units)

    def night_words(nights: Iterable[int]) -> str:
        names = [DAY_NAMES[n] for n in sorted(set(nights))]
        return (", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else names[0]) + " night" + \
            ("s" if len(names) > 1 else "")
    for loc, rd, rule, over in _over_full(placed, links, cars_of):
        what = ("Stabling is not allowed here" if rule.cars == 0 else
                f"It holds {rule.cars} cars and has up to {max(got[0] for got in over.values())} on "
                f"{night_words(over)}")
        for _cars, units, _all in over.values():
            for u in units:
                add(OVER, u.key, (u.day, u.key), loc, rd, u.train_in, u.train_out, f"{what}: {_said(rule)}")
    # (22 Dec 2026) a road is blocked only while the other holds too much: a unit on it is flagged when it comes in
    # or leaves at such a time (Horsham's No. 3 Down Siding filled at 19:08 and left at 08:06, while No. 2 held 8
    # cars from 01:10 to 05:25 only)
    spells = _spells(links)
    for p in blocking:
        for (loc, rd) in p.roads:
            there = spells.get((loc, rd), [])
            if not there:
                continue
            said = (f"{p.rule.road} has a formation other than {' or '.join(str(n) for n in p.rule.sizes)} cars"
                    if p.rule.what == FORMATION else
                    f"{p.rule.road or 'Another road'} has "
                    f"{f'more than {p.rule.cars} cars' if p.rule.cars else 'units'}")
            for (bl, br) in sorted(p.blocks):
                hit = [lk for _a, _b, lk in spells.get((bl, br), [])
                       if any(_too_much(p.rule, _there_at(there, t), cars_of, total) for t in _access(lk))]
                for u in hit:
                    add(BLOCKED, u.key, (u.day, u.key), bl, br, u.train_in, u.train_out,
                        f"{said} when this unit comes in or leaves on {night_words([u.day])}, which blocks this "
                        f"road: {_said(p.rule)}")
    out = []
    for (kind, key, loc, rd, tin, tout, why, ends), ats in grouped.items():
        ats = sorted(set(ats))
        out.append(Missing(kind, key, _day_words(day for day, _k in ats), loc, rd, tin, tout, why, tuple(ats),
                           ends))
    return sorted(out, key=lambda m: (RULE_KINDS.index(m.kind), m.loc, m.road, m.key))


READ_HEADERS = ["Source", "Rule", "Place", "Platform or road", "Cars", "Blocks", "Matched to", "Not matched because",
                "Its words"]
READ_WIDTHS = [34, 22, 26, 24, 6, 24, 30, 40, 90]


def read_rows(placed: Sequence[Placed]) -> List[list]:
    """The Rules read sheet: every rule, what it was matched to or why it was not."""
    out = []
    for p in placed:
        r = p.rule
        what = WHAT.get(r.what, r.what)
        out.append([r.source, what, r.place, r.road, r.cars if r.what in ("cars", "block") else "",
                    ", ".join(r.blocks), ", ".join(f"{t} {c}".strip() for t, c in sorted(p.roads)),
                    p.why_not, r.text])
    return out


def summary(parts: Sequence[Tuple[str, list]]) -> str:
    """'3 units break a berthing rule (2 over capacity, 1 blocked): see the Berthing rules sheet.' ('' when none)."""
    from rstools.naming import plural
    counts = {k: 0 for k in RULE_KINDS}
    for _label, found in parts:
        for m in found:
            counts[m.kind] += 1
    said = [f"{n} {RULE_NAMES[k] if k == NO_700 else RULE_NAMES[k].lower()}" for k, n in counts.items()
            if n and k not in NOTE_KINDS]
    total = sum(n for k, n in counts.items() if k not in NOTE_KINDS)
    noted = [f"{n} {RULE_NAMES[k].lower()}" for k, n in counts.items() if n and k in NOTE_KINDS]
    broke = (f"{plural(total, 'unit')} {'breaks' if total == 1 else 'break'} a berthing rule ({', '.join(said)}): see "
             "the Berthing rules sheet.") if total else ""
    return " ".join(x for x in (broke, f"Notes from the crew compendium: {', '.join(noted)} (on the Berthing rules "
                                       "sheet)." if noted else "") if x)


def over_line(rule: Rule, cars: Iterable[int], nights: str) -> str:
    """'Hove Yard, Siding 3: holds 12 cars, has 20 on Monday to Sunday nights.'"""
    most = sorted(set(cars))
    return (f"{rule.place}, {rule.road}: holds {rule.cars} cars, has {'up to ' if len(most) > 1 else ''}{most[-1]} on "
            f"{nights}.")


class Checker:
    """The rules of one run, placed on the XML(s)' roads, ready to check each part of the timetable."""

    def __init__(self, placed: List[Placed], warnings: List[str], cars_of: Callable[[str], Optional[int]],
                 found: Optional[Facilities] = None) -> None:
        self.placed, self.warnings, self.cars_of = placed, warnings, cars_of
        self.kinds = {"over" if p.rule.what == "cars" else p.rule.what for p in placed}
        self.facilities = found if found is not None else Facilities()

    def shown(self, kind: str) -> bool:
        """Whether a chart's key names this kind: a compendium's only when one has been read."""
        return kind not in COMPENDIUM_KINDS or kind in self.kinds

    def check(self, best: Dict, links: Sequence, road) -> list:
        return check(self.placed, best, links, road, self.cars_of)

    def over(self, links: Sequence) -> Dict[Rule, Dict[int, int]]:
        """The chart's berths with more cars than they hold: each one's rule (its place and road are the sheet and the
        berth) -> {night: the most cars there at once}."""
        out: Dict[Rule, Dict[int, int]] = {}
        for _loc, _rd, rule, nights in _over_full(self.placed, links, self.cars_of):
            if rule.source.startswith(CHART_SOURCE):
                got = out.setdefault(rule, {})
                for night, (cars, *_units) in nights.items():
                    got[night] = max(got.get(night, 0), cars)
        return out

    def over_lines(self, links: Sequence) -> List[str]:
        """The Notes lines for them on a chart whose berthing rules are not checked (5.0.36, the owner's words)."""
        return [over_line(rule, cars.values(), _night_runs(cars)) for rule, cars in self.over(links).items()]

    def for_parts(self, xmls, parts: Sequence[Tuple[str, Any, Any]]) -> List[Tuple[str, list]]:
        """Each part's broken rules ((label, keep, worked) as rstools.berthing.activities.for_parts takes them)."""
        from .activities import road_finder
        from .nextday import chosen
        trains = {(x.diagrams[0].source if x.diagrams else 0, k): t for x in xmls for k, t in x.trains.items()}
        road = road_finder(trains)
        return [(label or "Whole timetable", self.check(chosen(xmls, keep)[0], getattr(worked, "links", []), road))
                for label, keep, worked in parts]


def prepare(rule_files: Sequence[str], xmls, layout=None, log: Callable[[str], None] = lambda m: None,
            table=None) -> Checker:
    """The rules (the chart's in `layout`, and each TPR or rule book in `rule_files`) placed on the platforms and
    roads the XML(s)' units use. `table`: the fleet table (rstools.statspack.fleet), for each unit's cars."""
    from .activities import road_finder
    from .chart import Units
    names: Dict[str, str] = {}
    for x in xmls:
        names.update(x.locations)
    trains = {(x.diagrams[0].source if x.diagrams else 0, k): t for x in xmls for k, t in x.trains.items()}
    road = road_finder(trains)
    pairs: Set[Tuple[str, str]] = set()
    for x in xmls:
        for d in x.diagrams:
            for m in d.moves:
                pairs.add((m.dest, road(d, m, m.dest, True)))
                pairs.add((m.origin, road(d, m, m.origin, False)))
    pairs = {p for p in pairs if p[0]}
    places = sorted(set(names.values()) | ({s.name for s in layout.sheets} if layout is not None else set()))
    rules, warnings = gather(rule_files, places, layout, log)
    roads = roads_of(pairs, names, layout)
    placed = place_all(rules, roads)
    units = Units(table)
    return Checker(placed, warnings, lambda fleet: units.of(fleet).cars, facilities(placed, roads))


HEADERS = ["Part", "Rule", "Location", "TIPLOC", "Platform or road", "Diagram", "Days", "Train in", "Train out",
           "Why"]
WIDTHS = [18, 22, 26, 10, 14, 10, 12, 10, 10, 110]


def rows(parts: Sequence[Tuple[str, list]], names: Dict[str, str]) -> Tuple[List[list], Dict[int, str]]:
    """The Berthing rules sheet's rows and their fills (a row's colour by the rule it breaks)."""
    out: List[list] = []
    fills: Dict[int, str] = {}
    for label, found in parts:
        for m in found:
            fills[len(out)] = RULE_COLOURS[m.kind]
            out.append([label, RULE_NAMES[m.kind], names.get(m.loc, m.loc), m.loc, m.road, m.key, m.days,
                        m.train_in, m.train_out, m.why])
    return out, fills
