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

A rule names its place and road in the source's own words; each is matched to the XML's locations (TIPLOC) and
platforms or roads by their words and numbers. Every rule read is listed with what it was matched to, or why it
was not, so none is used unseen (the 'Rules read' sheet of the next-day list).
"""
from __future__ import annotations

import os
import re
import zipfile
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, FrozenSet, Iterable, List, Optional, Sequence, Set, Tuple

NO_ATTACH, OVER, BLOCKED, NO_700 = "no_attach", "over", "blocked", "no_700"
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
        NO_700: "No 12-car Class 700", CLASS_ONLY: "Only these classes berth", FULL_BERTH: "Full berth and prep "
        "every night", DEPOT_PREP: "Prepped by depot staff", BY_ASSOCIATION: "Signed by association"}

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
            notes = " ".join(" ".join(n) for _k, n in sorted(b.notes.items()))
            src = f"Chart: {sh.name}, {b.label}"
            n = _first_cars(b.capacity or "")
            if n:
                out.append(Rule("cars", sh.name, b.label, n, source=src, text=f"Capacity {b.capacity}",
                                tiploc=tip, codes=codes))
            if _NO_ATTACH.search(notes) or _NO_ATTACH.search(lead):
                out.append(Rule(NO_ATTACH, sh.name, b.label, source=src, text="NO ATTACH /DETACH Allowed",
                                tiploc=tip, codes=codes))
            rows = [" ".join(x for x in n if x) for _k, n in sorted(b.notes.items())]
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
    from rstools import limits, safexml
    from rstools.fsutil import check_parts
    limits.check_size(path, "OFFICE_MAX_BYTES", "Office file")
    with zipfile.ZipFile(path) as z:
        check_parts(z)
        root = safexml.fromstring(z.read("word/document.xml"), str(path))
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
    n = len(lines)
    i = 0
    while i < n:
        line = lines[i].strip()
        ahead = [x.strip() for x in lines[i + 1:i + 4]]
        if (ahead and _is_operator(ahead[0])) or (len(ahead) >= 2 and ahead[0].startswith("(")
                                                    and _is_operator(ahead[1])) or (
                len(ahead) >= 3 and _is_operator(ahead[2]) and re.fullmatch(r"\d{1,2}", ahead[1] or "")):
            if not re.search(r"\d", line) and len(line) <= 40 and not line.endswith(":"):
                place, section, road = re.sub(r"\s*[-–]\s*cont(inued)?\.?$", "", line, flags=re.I), "", ""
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
        if section == "berthing capacity":
            nxt = lines[i + 1].strip() if i + 1 < n else ""
            cars = _first_cars(nxt)
            if line and cars is not None and not re.fullmatch(r"\d{1,2}", line) and line.lower() != "platforms:":
                name = line.rstrip(":").replace("**", "").strip()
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
    return out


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
                                places, f"TPR {os.path.splitext(os.path.basename(path))[0]}")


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
            if not place:
                continue
            src = f"{source}: {place}"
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
        except (OSError, ValueError, zipfile.BadZipFile, KeyError, RuntimeError) as exc:
            warnings.append(f"Berthing rules: '{name}' could not be read ({exc}), so its rules were left out.")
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
    return [r for r in out if r.place]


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


def _nights(day: int, leaves: int) -> List[int]:
    """The nights (weekdays) a unit that berths on `day` and leaves on `leaves` (-1: not in the week) is there."""
    n = 7 - day if leaves < 0 else (leaves - day) % 7 or 7
    return [(day + i) % 7 for i in range(n)]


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
    most: Dict[Tuple[str, str], Rule] = {}
    no700: Dict[Tuple[str, str], Rule] = {}
    notes: Dict[str, Dict[Tuple[str, str], Rule]] = defaultdict(dict)       # CLASS_ONLY and the NOTE_KINDS
    blocking: List[Placed] = []
    for p in placed:
        if not p.roads:
            continue
        for k in p.roads:
            if p.rule.what == NO_ATTACH:
                banned.setdefault(k, p.rule)
            elif p.rule.what == "cars" and (k not in most or p.rule.cars < most[k].cars):
                most[k] = p.rule
            elif p.rule.what == NO_700:
                no700.setdefault(k, p.rule)
            elif p.rule.what in (CLASS_ONLY,) + NOTE_KINDS:
                notes[p.rule.what].setdefault(k, p.rule)
        if p.rule.what == "block" and p.blocks:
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
    on: Dict[Tuple[str, str, int], List] = defaultdict(list)
    for lk in links:
        for night in _nights(lk.day, lk.next_day):
            on[(lk.loc, lk.road, night)].append(lk)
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
    by_road: Dict[Tuple[str, str], Dict[int, List]] = defaultdict(dict)
    for (loc, rd, night), units in on.items():
        by_road[(loc, rd)][night] = units
    for (loc, rd), nights in sorted(by_road.items()):
        rule = most.get((loc, rd))
        if rule is None:
            continue
        over = {night: units for night, units in nights.items() if total(units) > rule.cars}
        if not over:
            continue
        what = ("Stabling is not allowed here" if rule.cars == 0 else
                f"It holds {rule.cars} cars and has up to {max(total(u) for u in over.values())} on "
                f"{night_words(over)}")
        for units in over.values():
            for u in units:
                add(OVER, u.key, (u.day, u.key), loc, rd, u.train_in, u.train_out, f"{what}: {_said(rule)}")
    for p in blocking:
        for (loc, rd) in p.roads:
            full = [night for night, units in by_road.get((loc, rd), {}).items() if total(units) > p.rule.cars]
            if not full:
                continue
            for (bl, br) in sorted(p.blocks):
                hit = [night for night in full if by_road.get((bl, br), {}).get(night)]
                for night in hit:
                    for u in by_road[(bl, br)][night]:
                        add(BLOCKED, u.key, (u.day, u.key), bl, br, u.train_in, u.train_out,
                            f"{p.rule.road or 'Another road'} has "
                            f"{f'more than {p.rule.cars} cars' if p.rule.cars else 'units'} on {night_words(hit)}, "
                            f"which blocks this road: {_said(p.rule)}")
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


class Checker:
    """The rules of one run, placed on the XML(s)' roads, ready to check each part of the timetable."""

    def __init__(self, placed: List[Placed], warnings: List[str], cars_of: Callable[[str], Optional[int]]) -> None:
        self.placed, self.warnings, self.cars_of = placed, warnings, cars_of
        self.kinds = {"over" if p.rule.what == "cars" else p.rule.what for p in placed}

    def shown(self, kind: str) -> bool:
        """Whether a chart's key names this kind: a compendium's only when one has been read."""
        return kind not in COMPENDIUM_KINDS or kind in self.kinds

    def check(self, best: Dict, links: Sequence, road) -> list:
        return check(self.placed, best, links, road, self.cars_of)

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
    placed = place_all(rules, roads_of(pairs, names, layout))
    units = Units(table)
    return Checker(placed, warnings, lambda fleet: units.of(fleet).cars)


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
