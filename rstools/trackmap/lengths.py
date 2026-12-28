"""Platform and siding lengths from Network Rail's Timetable Planning Rules (TPR) PDFs, for the track map view: a
platform's usable length in metres (section 5.4.2 'Platform Lengths') and how many cars a platform or siding can
berth (the 'Berthing Facilities' tables of section 5.3), each under its station; and the station's minimum
turn-rounds (section 5.3's turn-round tables, each row's words and minutes), for the crowding check, and its
platform re-occupation margins (the same way), for the platform workings check.

A TPR is read once, in a helper process, and only these lengths are kept (in the data folder, beside the track
maps): never the TPR itself. A unit's length in metres comes from the fleet data (Settings > Fleet), so a train is
drawn along its platform at its true share of the platform, and one longer than the platform is shown as such."""
from __future__ import annotations

import gzip
import json
import os
import re
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Set, Tuple

from rstools.plainerror import because, sentence
from .pdfmap import TrackMapError, norm_place, place_variants

STATION_SIZE = (11.5, 12.5)          # station headings: 12 pt bold (route headings 13 pt, sections 14 or 16 pt)
SECTION_SIZE = 13.8

_PLAT_CELL = re.compile(r"^(\d{1,2}[A-Za-z]?|[A-Z])[#$*]*$")       # '9', '3N', '10#', 'A'
_ROUTE_CODE = re.compile(r"^[A-Z]{2}\d{3}[A-Z]?\s*[-\u2013]\s*")    # 'SO250A - Stewarts Lane T&R.S.M.D'
_NAME_NUMBER_AFTER = {"no", "no.", "nos", "platform", "platforms", "plat", "p", "road", "roads", "siding", "sidings",
                      "shed", "bay", "line", "loop", "track", "berth"}
_PLATFORM = re.compile(r"^(?:platforms?|plat)\.?\s*(\d{1,2}[A-Za-z]?|[A-Z])\b", re.I)
_TURN_HEAD = re.compile(r"turn\s*-?\s*round|turnaround", re.I)
_REOCCUPY_HEAD = re.compile(r"\bre\s*-?\s*occupation\b", re.I)
_REOCCUPY_END = re.compile(r"(?:^|\s)(\d{1,2})(½)?[*#$]*\s*$")
_REOCCUPY_NOT_BEFORE = re.compile(r"(?:\band|\bto|\bor|(?<!\ball )\bplatforms?|\bnos?\.?|&|,|/)\s*$", re.I)
_TURN_FIGURE = re.compile(r"(?<![\w/.\-])(\d{1,2})(½)?[*#$]*(?![\w/.\-])")
_TURN_NOT_BEFORE = re.compile(r"(?:\bto|\bplatforms?|\bno less than|\bclass)\s*$", re.I)
_TURN_NOT_AFTER = re.compile(r"^\s*(?:to\s+\d|cars?\b|-?\s*car\b|minutes? (?:for|if))", re.I)
_NOTE_MARK = re.compile(r"[*#$]+")
_TURN_TABLE_HEAD = {"margin", "value", "minutes", "minimum", "time"}


def turn_minutes(text: str) -> Optional[float]:
    """A turn-round row's minutes: its first figure that is not a platform, a class or a number of cars ('Class
    998 17 for all trains', 'Trains of 9 to 12 Cars 14**', '14'), or None for a row with none ('From Quillby,
    Thornwick and')."""
    for m in _TURN_FIGURE.finditer(text):
        if _TURN_NOT_BEFORE.search(text[:m.start()]) or _TURN_NOT_AFTER.match(text[m.end():]):
            continue
        return float(m.group(1)) + (0.5 if m.group(2) else 0.0)
    return None


def reoccupy_minutes(text: str) -> Optional[float]:
    """A platform re-occupation row's minutes: the figure its line ends with ('Platforms 10 to 13 and 17 to 18 5*',
    'Same direction 7½'); None when the line ends with no figure, or with a platform's ('Platforms 3 and 4', but
    'All Platforms 8' is 8 minutes), so the row goes on to the next line."""
    m = _REOCCUPY_END.search(text)
    if not m or _REOCCUPY_NOT_BEFORE.search(text[:m.start(1)]):
        return None
    return int(m.group(1)) + (0.5 if m.group(2) else 0.0)


def reoccupy_words(text: str) -> str:
    """A platform re-occupation row less its minutes ('Platforms 10 to 13 and 17 to 18 5*' -> 'Platforms 10 to
    13 and 17 to 18'), so the figure is not read as a platform."""
    m = _REOCCUPY_END.search(text) if reoccupy_minutes(text) is not None else None
    return text[:m.start(1)].rstrip() if m else text


def note_for(words: str, notes: Dict[str, str]) -> str:
    """The TPR's note a turnaround or re-occupation row points to by the mark after its figure ('... 14**': the
    note printed under the table after '**'), '' for a row with none."""
    m = re.search(r"\d½?([*#$]+)(?=\s|$)", words)
    return notes.get(m.group(1), "") if m else ""


def _length_row(text: str, pending: str) -> Tuple[str, Optional[float]]:
    """(platform, usable metres) of a row of a platform lengths table: '1 - Up Chatham Main Up 991', '9 Both 992',
    '18 Both 981 to Signal ZZ 101' (the first length given), a row whose platform is on the line above ('# Both
    994' after '5'). ('', None) for anything else."""
    tokens = text.replace("\u2013", " - ").replace("\u2014", " - ").split()
    if not tokens:
        return "", None
    m = _PLAT_CELL.match(tokens[0])
    if m and len(tokens) > 1:
        plat, rest = m.group(1).upper(), tokens[1:]
    elif pending and not tokens[0][0].isalnum():
        plat, rest = pending, tokens[1:]
    else:
        return "", None
    for tok in rest:
        if re.fullmatch(r"\d{2,4}", tok) and int(tok) >= 20:
            return plat, float(tok)
    return "", None


def _berth_row(text: str) -> Tuple[str, Optional[int]]:
    """(name, cars) of a row of a berthing facilities table: 'Up No 1 Siding 8', 'Shed Road No 1 8', 'Platform 9
    12*', '1 14 2x 7 car 999' (siding 1, 14 cars), 'Wall Siding 9 Blue trains only'."""
    tokens = text.split()
    for i, tok in enumerate(tokens):
        if not re.fullmatch(r"\d{1,2}\*?", tok):
            continue
        prev = tokens[i - 1].casefold() if i else ""
        nxt = tokens[i + 1] if i + 1 < len(tokens) else ""
        follows = bool(re.fullmatch(r"\d{1,2}\*?", nxt))
        if prev in ("no", "no.", "nos") or ((i == 0 or prev in _NAME_NUMBER_AFTER) and follows):
            continue                                  # a number in the name ('No 1', 'Platform 9')
        name = " ".join(tokens[:i])
        if not name or not re.search(r"[A-Za-z0-9]", name):
            return "", None
        return name, int(tok.rstrip("*"))
    return "", None


@dataclass
class StationLengths:
    name: str                                                        # as the TPR writes it
    platforms: Dict[str, float] = field(default_factory=dict)        # platform -> usable metres (longest given)
    berths: Dict[str, int] = field(default_factory=dict)             # 'Wall Siding' / 'Platform 5' -> cars
    turns: List[Tuple[str, float]] = field(default_factory=list)     # turn-round rows: (the row's words, minutes)
    reoccupy: List[Tuple[str, float]] = field(default_factory=list)  # platform re-occupation rows, the same way
    turn_notes: Dict[str, str] = field(default_factory=dict)         # the notes under those tables, by mark ('**')
    reoccupy_notes: Dict[str, str] = field(default_factory=dict)
    margins_read: bool = True                        # False: kept by an app that did not read the re-occupation rows


# --------------------------------------------------------------------------- reading a TPR (in a helper process)
def _lines(pdf_path: str) -> List[Tuple[int, float, bool, str]]:
    """Every line of text: (page, font size, bold, text)."""
    import pypdfium2 as pdfium
    import pypdfium2.raw as R
    from rstools import limits
    pdf = pdfium.PdfDocument(pdf_path)
    out: List[Tuple[int, float, bool, str]] = []
    try:
        limits.check_pages(len(pdf), pdf_path)          # TooLargeError: reported as an unreadable file
        for pno in range(len(pdf)):
            tp = pdf[pno].get_textpage()
            text = tp.get_text_range()
            pos, size, bold = 0, 0.0, False
            line: List[str] = []
            for ch in text:
                if ch in "\r\n":
                    if line and "".join(line).strip():
                        out.append((pno, size, bold, " ".join("".join(line).split())))
                    line, size = [], 0.0
                    pos += 1
                    continue
                if not line and ch.strip() and pos < tp.count_chars():
                    size = round(R.FPDFText_GetFontSize(tp.raw, pos), 1)
                    bold = R.FPDFText_GetFontWeight(tp.raw, pos) >= 600
                if line or ch.strip():
                    line.append(ch)
                pos += 1
            if line and "".join(line).strip():
                out.append((pno, size, bold, " ".join("".join(line).split())))
    finally:
        pdf.close()
    return out


def is_tpr(pdf_path: str) -> bool:
    """Whether a PDF is a Timetable Planning Rules document (its first pages say so)."""
    import pypdfium2 as pdfium
    from rstools import limits
    try:
        pdf = pdfium.PdfDocument(pdf_path)
    except Exception:
        return False
    try:
        limits.check_pages(len(pdf), pdf_path)
        head = " ".join(pdf[i].get_textpage().get_text_range() for i in range(min(3, len(pdf))))
    finally:
        pdf.close()
    return "timetable planning rules" in head.casefold()


def parse_lines(lines: List[Tuple[int, float, bool, str]]) -> List[StationLengths]:
    """The platform lengths and berthing capacities in a TPR's lines of text."""
    found: Dict[str, StationLengths] = {}
    in_lengths = False                               # in the 'Platform Lengths' section
    station = ""
    table = ""                                       # 'lengths' | 'berths' | ''
    pending = ""                                     # a platform number alone on its line
    row = ""                                         # a turn-round row's words so far (a row may run over lines)
    mark = ""                                        # the note under a table being read, by its mark
    for _pno, size, bold, text in lines:
        if size >= SECTION_SIZE:
            if re.match(r"^\d+(?:\.\d+)*\.?\s", text):
                in_lengths = "platform length" in text.casefold()
                station, table = "", ""
            elif size >= 13.5 and bold:              # a line of route's heading
                station, table = "", ""
            continue
        if bold or size > STATION_SIZE[1]:
            mark = ""
        if STATION_SIZE[0] <= size <= STATION_SIZE[1] and bold:
            station, table, pending, row = _ROUTE_CODE.sub("", text), "", "", ""
            continue
        if size > STATION_SIZE[1] or not station:
            continue
        low = text.casefold()
        if bold:
            row = ""
            if low.startswith("platform direction"):
                table = "lengths" if in_lengths else ""
            elif low.startswith("berthing facilities"):
                table = "berths"
            elif _TURN_HEAD.search(text) and "safety check" not in low and "ecs" not in low.split():
                table = "turns"                      # 'Minimum Turnround – Passenger Stock' (not ECS checks)
            elif _REOCCUPY_HEAD.search(text) and low.startswith("platform"):
                table = "reoccupy"                   # 'Platform Re-occupation'
            elif table in ("turns", "reoccupy") and low.strip(" :") in _TURN_TABLE_HEAD:
                pass                                 # the table's own header ('Margin', 'Value')
            elif not (table == "berths" and re.search(r"\bcars\b", low)):
                table = ""                           # the station's next heading (a table's own header is kept)
            continue
        st = found.setdefault(norm_place(station), StationLengths(station))
        if table == "lengths":
            if _PLAT_CELL.match(text.strip()):
                pending = _PLAT_CELL.match(text.strip()).group(1).upper()     # type: ignore[union-attr]
                continue
            plat, metres = _length_row(text, pending)
            pending = ""
            if plat and metres:
                st.platforms[plat] = max(st.platforms.get(plat, 0.0), metres)
        elif table in ("turns", "reoccupy"):
            said = st.turn_notes if table == "turns" else st.reoccupy_notes
            if text.startswith(("*", "#", "$", "NETWORK RAIL")):     # a note under the table, or the page's foot
                m = _NOTE_MARK.match(text)
                mark = m.group(0) if m else ""
                if m and mark not in said:
                    said[mark] = text[m.end():].strip()
                elif m:                              # (another table of the station uses the mark again)
                    said[mark] = f"{said[mark]} / {text[m.end():].strip()}"
                continue
            rows = st.turns if table == "turns" else st.reoccupy
            got = turn_minutes(text) if table == "turns" else reoccupy_minutes(text)
            if got is not None:
                mark = ""
            elif mark:                               # (a note's next line; the row's words stay as they were read)
                said[mark] = f"{said[mark]} {text}".strip()
            if got is None:
                row = f"{row} {text}".strip()        # a row's words before its figure
            elif got <= 60:
                if re.match(r"^\d", text) and not row and rows:
                    row = rows[-1][0]                # '10 (12-car)': more of the row above
                made = (f"{row} {text}".strip() if not text.startswith(row) else text, got)
                if made not in rows:                 # (a table given twice)
                    rows.append(made)
                row = ""
        elif table == "berths" and not text.startswith(("*", "#")):
            name, cars = _berth_row(text)
            if name and cars and len(name) <= 40 and not re.search(
                    r"\b(?:minutes?|allowance|page|timetable|each|will|hold)\b", name, re.I):
                st.berths[" ".join(name.split())] = cars
    return [s for s in found.values() if s.platforms or s.berths or s.turns or s.reoccupy]


def read_tpr_lengths(pdf_path: str) -> List[dict]:
    """A TPR's lengths as plain data (runs in a helper process)."""
    return [{"name": s.name, "platforms": s.platforms, "berths": s.berths, "turns": s.turns,
             "reoccupy": s.reoccupy, "turn_notes": s.turn_notes, "reoccupy_notes": s.reoccupy_notes}
            for s in parse_lines(_lines(pdf_path))]


# --------------------------------------------------------------------------- kept in the data folder
def store_path() -> str:
    from .pdfmap import store_dir
    return os.path.join(store_dir(), "lengths.json.gz")


def import_tpr(pdf_path: str, log: Callable[[str], None] = lambda m: None) -> int:
    """Read a TPR's platform and siding lengths into the data folder (added to those of other TPRs; a station read
    again keeps the newer length of each platform or road). Returns how many stations it gave lengths for."""
    from rstools import limits
    from rstools.fsutil import atomic_path
    from rstools.isolate import run
    name = os.path.basename(pdf_path)
    if not os.path.isfile(pdf_path):
        from rstools.fsutil import no_file
        raise TrackMapError(no_file(pdf_path))
    try:
        limits.check_pdf(pdf_path)
    except OSError as exc:
        raise TrackMapError(sentence(exc))
    log(f"Reading platform and siding lengths from {name}...")
    try:
        rows = run(read_tpr_lengths, pdf_path, name=name)
    except Exception as exc:                  # PDFium's own errors: not a PDF, password protected...
        raise TrackMapError(f"'{name}' could not be read as a Timetable Planning Rules PDF ({because(exc)}).")
    if not rows:
        raise TrackMapError(f"No platform lengths or berthing facilities were found in '{name}'. Is it a route's "
                            "Timetable Planning Rules (with sections 5.3 and 5.4.2)?")
    data = _load_raw()
    for r in rows:                            # a station on two routes' TPRs (Clapham Junction): both parts
        old = data.get(norm_place(r["name"])) or {}
        data[norm_place(r["name"])] = {"name": r["name"],
                                       "platforms": {**(old.get("platforms") or {}), **r["platforms"]},
                                       "berths": {**(old.get("berths") or {}), **r["berths"]},
                                       "turns": r.get("turns") or old.get("turns") or [],
                                       "reoccupy": r.get("reoccupy") or old.get("reoccupy") or []}
    os.makedirs(os.path.dirname(store_path()), exist_ok=True)
    with atomic_path(store_path()) as tmp, gzip.open(tmp, "xt", encoding="utf-8") as fh:
        json.dump(data, fh, separators=(",", ":"))
    _CACHE.clear()
    return len(rows)


_CACHE: Dict[str, Dict[str, StationLengths]] = {}
_STAMP: Dict[str, Tuple[int, int]] = {}


def _load_raw() -> Dict[str, dict]:
    path = store_path()
    if not os.path.isfile(path):
        return {}
    from .pdfmap import _read_capped
    try:
        data = _read_capped(path)          # never unpacked past TRACKMAP_MAX_BYTES (IMP-17)
    except (OSError, ValueError, EOFError):
        return {}
    return {str(k): v for k, v in data.items() if isinstance(v, dict)} if isinstance(data, dict) else {}


def stored() -> Dict[str, StationLengths]:
    """Every station's lengths kept from the TPRs added (by its name as compared: norm_place). Read again when the
    file changes (another copy of the app may have added a TPR)."""
    try:
        st = os.stat(store_path())
        stamp: Tuple[int, int] = (st.st_mtime_ns, st.st_size)
    except OSError:
        stamp = (0, 0)
    if _STAMP.get("all") != stamp:
        _CACHE.clear()
        _STAMP["all"] = stamp
    if "all" not in _CACHE:
        out: Dict[str, StationLengths] = {}
        for key, v in _load_raw().items():
            try:
                out[key] = StationLengths(str(v.get("name", key)),
                                          {str(p): float(m) for p, m in (v.get("platforms") or {}).items()},
                                          {str(n): int(c) for n, c in (v.get("berths") or {}).items()},
                                          [(str(w), float(m)) for w, m in (v.get("turns") or [])],
                                          [(str(w), float(m)) for w, m in (v.get("reoccupy") or [])],
                                          margins_read="reoccupy" in v)
            except (TypeError, ValueError, AttributeError):
                continue
        _CACHE["all"] = out
    return _CACHE["all"]


def station_of(place: str, table: Optional[Dict[str, StationLengths]] = None) -> Optional[StationLengths]:
    """A place's TPR entry: by any of the ways it may be named ('London Victoria (C)' is 'London Victoria
    (Central)' in the TPR)."""
    table = stored() if table is None else table
    variants = place_variants(place)
    for v in variants:
        if v in table:
            return table[v]
    for key, st in table.items():                    # 'london victoria central' for 'london victoria'
        if any(key.startswith(v + " ") or v.startswith(key + " ") for v in variants):
            return st
    return None


def station_with(what: str, place: str, table: Dict[str, StationLengths], longer: bool = True
                 ) -> Optional[StationLengths]:
    """The place's TPR entry that has rows of `what` ('turns', 'reoccupy', 'platforms'), by one of the place's own
    names, or, when it has no entry of its own, the first entry for a part of it (part_of: 'London Victoria
    (Central)' for 'London Victoria') or for its name with 'City' after it ('St Albans City' for 'St Albans').
    Never another station whose name starts with its own (28 Dec 2026, the owner: a place with no entry took its
    longer-named neighbour's figures, with no note). Never the station a siding, junction or signal is at (26 Dec
    2026, the owner: Brighton Wall Siding and signal T1280 were held to Brighton station's turnarounds), nor one its
    name only starts with (Cambridge South is not Cambridge). `longer` False: by its own names only. The platform
    lengths are platforms_at's to give."""
    variants = place_variants(place, at=False)
    words = variants[0].split() if variants else []
    if len(words) > 1 and len(words[-1]) == 4 and variants[0].startswith(words[-1]):
        variants.append(" ".join(words[:-1]))        # ('Ashford International ASHF', the TIPLOC's start after it)
    here = [table[v] for v in variants if v in table]
    if not here and longer:
        names = set(variants)
        here = [st for key, st in table.items()
                if norm_place(part_of(st.name)[0] or "") in names or any(key == f"{v} city" for v in variants)][:1]
    return next((st for st in here if getattr(st, what)), None)


_SIDE_NAMES = r"(?:central|eastern|western|northern|southern|suburban|main\s+line)"
_LEVEL_NAMES = r"(?:high|low|upper|lower)[\s-]+level"
_PLATFORM_NAMES = r"platforms?\s+\d{1,2}[a-z]?(?:\s*(?:,|&|and|to|-|\u2013)\s*\d{1,2}[a-z]?)*"
_PART = re.compile(rf"^(?P<whole>.*\S)\s*\(\s*(?:(?P<level>{_LEVEL_NAMES})|{_PLATFORM_NAMES}|{_SIDE_NAMES}"
                   r"(?:\s+(?:side|section|part|lines?|platforms?))?|(?:north|south|east|west)\s+side)\s*\)$"
                   rf"|^(?P<whole2>.*\S)\s+(?:(?P<level2>{_LEVEL_NAMES})|{_PLATFORM_NAMES})$", re.I)


def part_of(name: str) -> Tuple[str, str]:
    """(the station, its level or '') of a name for a part of a station: a side in brackets ('Anytown (Central)'), a
    level or a group of platforms, in brackets or not ('Anytown Low Level', 'Anytown Platforms 1 and 2'). ('', '') for
    any other name: a county or another place in brackets ('Anytown (Northshire)') tells two stations apart, and a
    side with no brackets ('Anytown Central') is a station's own name."""
    m = _PART.match(" ".join((name or "").split()))
    if not m:
        return "", ""
    level = m.group("level") or m.group("level2") or ""
    return m.group("whole") or m.group("whole2"), " ".join(level.casefold().replace("-", " ").split())


def parts_at(place: str, table: Dict[str, StationLengths]) -> List[StationLengths]:
    """The entries the TPRs have for parts of a place (part_of), in the TPRs' order. A place that is one level of a
    station has none of another level."""
    whole, level = part_of(place)
    named = whole or re.sub(r"\(\s*[A-Za-z]{1,2}\s*\)", " ", place or "")
    names = {norm_place(named)} if "(" in named else set(place_variants(named, at=False))
    out = []
    for st in table.values():
        station, its_level = part_of(st.name)
        if station and norm_place(station) in names and not (level and its_level != level):
            out.append(st)
    return out


def platforms_at(place: str, table: Optional[Dict[str, StationLengths]] = None
                 ) -> Tuple[Dict[str, float], Dict[str, str]]:
    """({platform: usable metres}, {platform: the TPR's heading it is under}) of a place, for the checks of a train's
    length and the STP macros. The station's own entry comes first, then the entries the TPR has for parts of it
    (part_of), each for its own platforms: a station may have an entry with no platforms, only its sidings, and its
    lengths under its two sides (26 Dec 2026, the owner). Only a place with neither takes a longer name's, as
    station_with gives it, and not one told apart by a county in brackets. A platform two parts give different lengths
    has none, and a place that is one level of a station takes nothing from another level."""
    table = stored() if table is None else table
    own = station_with("platforms", place, table, longer=False)
    out = dict(own.platforms) if own else {}
    said = {p: own.name for p in out} if own else {}
    parts: Dict[str, float] = {}
    unsure: Set[str] = set()
    for st in parts_at(place, table):
        if st is own:
            continue
        for plat, metres in st.platforms.items():
            if plat in out:
                continue
            if parts.setdefault(plat, metres) != metres:
                unsure.add(plat)
            said.setdefault(plat, st.name)
    for plat in unsure:
        del parts[plat], said[plat]
    out.update(parts)
    county = "(" in (part_of(place)[0] or re.sub(r"\(\s*[A-Za-z]{1,2}\s*\)", " ", place or ""))
    longer = None if out or unsure or county else station_with("platforms", place, table)
    return (dict(longer.platforms), {p: longer.name for p in longer.platforms}) if longer else (out, said)


@dataclass
class RoadLength:
    metres: Optional[float] = None                   # usable length (platforms)
    cars: Optional[int] = None                       # cars it can berth
    source: str = ""                                 # what the TPR calls it


def road_length(place: str, loc_name: str, plat: str,
                table: Optional[Dict[str, StationLengths]] = None) -> RoadLength:
    """The TPR's length of one platform or road of a place: platform `plat` of the station itself (usable metres,
    and the cars it may berth), or a siding or depot road ('Brighton Wall Siding' road 2) by the berthing entry
    naming it, under the station or under an entry of its own ('Brighton Wall Sidings': 'No 2 Siding')."""
    from .scene import _words
    table = stored() if table is None else table
    variants = place_variants(place)
    own = norm_place(loc_name) in variants
    m = re.match(r"^(\d+[A-Z]?|[A-Z])", (plat or "").upper())
    if own and m:
        st = station_of(place, table)
        if st is None:
            return RoadLength()
        p = m.group(1)
        metres = st.platforms.get(p) or st.platforms.get(re.sub(r"(?<=\d)[A-Z]$", "", p))
        cars = next((c for n, c in st.berths.items()
                     if (pm := _PLATFORM.match(n)) and pm.group(1).upper() == p), None)
        return RoadLength(metres, cars, f"Platform {p}")
    base = set(_words(min(variants or [""], key=len)))
    want = [w for w in _words(norm_place(loc_name)) if w not in base]
    digits = re.findall(r"\d+", plat or "") or [w for w in want if w.isdecimal()]       # road 'S2': '2'
    words = [w for w in want if not w.isdecimal()] + [w for w in _words(plat or "")
                                                     if not any(c.isdecimal() for c in w) and len(w) > 1]
    best: Optional[Tuple[float, RoadLength]] = None
    for key, st in table.items():
        if not any(key == v or key.startswith(v + " ") for v in variants):
            continue
        head = [w for w in _words(key) if w not in base]
        for name, cars in st.berths.items():
            have = set(head) | set(_words(name))
            if not all(w in have for w in words):
                continue
            nums = [w for w in _words(name) if w.isdecimal()]
            if digits and nums and not set(digits) & set(nums):
                continue                             # another road of those sidings
            score = len(words) + (2 if digits and set(digits) & set(nums) else 0) - len(have - set(words)) * 0.01
            if best is None or score > best[0]:
                best = (score, RoadLength(None, cars, f"{st.name}: {name}"))
    return best[1] if best else RoadLength()


# --------------------------------------------------------------------------- the berthing chart's capacities
_CAPACITY = re.compile(r"^\s*(\d{1,2})(?!\d)")


def _cars_of(text: str) -> Optional[int]:
    """A berth's capacity as the chart writes it: '12', '8(16)' (8; the second figure is two trains' worth)."""
    m = _CAPACITY.match(text or "")
    return int(m.group(1)) if m and 1 <= int(m.group(1)) <= 30 else None


_BERTHS: Dict[str, object] = {}


def berth_cars() -> Dict[Tuple[str, str], int]:
    """The cars each platform or road can berth, by (TIPLOC, its code in the XML; '*' for any of the TIPLOC's
    roads), from the built-in berthing chart's capacities and the berth list (Settings: the user's copy of it
    first) that ties each berth to the XML ('Bognor', 'Sdg 1', 16 cars: BOGNSID S1). Worked out once, again when
    the berth list changes; {} when the chart or list cannot be read."""
    from rstools.berthing import mapping
    from rstools.berthing.layout import load_default
    from rstools.berthing.xmlread import BerthingError
    path = mapping.user_path()
    try:
        stamp: object = (path, os.path.getmtime(path))
    except OSError:
        stamp = (path, None)
    if _BERTHS.get("stamp") == stamp:
        return _BERTHS["cars"]  # type: ignore[return-value]
    out: Dict[Tuple[str, str], int] = {}
    try:
        layout = load_default()
        locations = mapping.load()
    except (BerthingError, OSError, ValueError):
        layout, locations = None, None
    if layout is not None and locations is not None:
        for sheet in layout.sheets:
            for block in getattr(sheet, "blocks", []):
                cars = _cars_of(getattr(block, "capacity", ""))
                berth = locations.berth(sheet.name, block.label) if cars else None
                if berth is None or not berth.tiploc or cars is None:
                    continue
                for code in berth.codes:
                    out.setdefault((berth.tiploc, code.upper()), cars)
    _BERTHS.update(stamp=stamp, cars=out)
    return out


def chart_cars(loc: str, plat: str, table: Optional[Dict[Tuple[str, str], int]] = None) -> Optional[int]:
    """The berthing chart's cars for one road of the XML ((TIPLOC, platform or road code)), else for any road of
    its TIPLOC ('*': Bognor's Middle Road); None when the chart has no capacity for it."""
    table = berth_cars() if table is None else table
    code = (plat or "").upper()
    return table.get((loc, code)) or table.get((loc, "*"))
