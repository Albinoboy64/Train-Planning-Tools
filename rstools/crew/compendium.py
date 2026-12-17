"""Crew diagram compendiums (Word): the rules crew diagrams are built to, read into editable lists in the data
folder (`crew_rules`, one CSV per rule), so each new issue is read again rather than built into the app. Real
compendiums are for internal use only: read on the planner's PC, never shipped; the tests use made-up ones.

A compendium is read by its headings, as its writers lay it out: each rule is the paragraphs or table under the
heading that names it. A heading the file does not have leaves that list empty, and a list the planner has edited
is kept until a compendium is read again."""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from rstools import csvfile

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
FOLDER = "crew_rules"

# each list: its columns (Source last), and what it is, for the window and the guide
LISTS: Dict[str, Tuple[Tuple[str, ...], str]] = {
    "full_berth": (("Place", "Source"), "Full berth locations: trains berthed overnight are fully berthed and "
                   "prepped every night"),
    "depot_prep": (("Depot", "Classes", "Source"), "Trains prepped by depot staff: drivers only prepare to "
                   "couple (PC)"),
    "by_association": (("Siding", "Source"), "Sidings signed by association with the main line route"),
    "running_lines": (("Place", "Lines", "Classes", "Source"), "Running lines trains may berth on (Classes: only "
                      "these classes may)"),
    "immobilised": (("Place", "Lines", "Classes", "Source"), "Platforms where units may be left without a driver "
                    "for up to 2 hours"),
    "restricted_waiting": (("Place", "Minutes", "Note", "Source"), "Restricted waiting: the longest wait from the "
                           "end of a walk to the train"),
    "buffer_relief": (("Rule", "Source"), "Relief on buffer stops"),
    "prep": (("Traction", "Cars", "PB", "PP", "B", "PC", "TC", "Change ends", "Source"), "Prep, dispose and "
             "change-ends allowances in minutes"),
    "attach_detach": (("Traction", "Passenger", "Empty", "Source"), "Attach and detach allowances in minutes"),
    "sign_on": (("Depot", "Location", "Drivers on", "Drivers off", "Conductors on", "Conductors off", "OBS on",
                 "OBS off", "Source"), "Sign on and off allowances in minutes, walking included"),
    "walking": (("From", "To", "Minutes", "Source"), "Walking times in minutes"),
    "relief_points": (("Place", "TIPLOC", "Joins", "Leaves", "Depots", "Source"), "Relief points worked out from "
                      "the crew prints (add your own rows)"),
    "crew_work": (("Print", "Depot", "Turn", "Days", "From", "To", "Signs on", "Signs off", "Break before", "Train",
                   "Joins",
                   "Joins at", "Joins TIPLOC", "Leaves", "Leaves at", "Leaves TIPLOC", "Source"),
                  "Each turn's trains worked, from the crew prints (for the date splits report's crew tabs)"),
    "crew_turns": (("Print", "Depot", "Turn", "Plan", "Days", "From", "To", "Signs on", "Signs off", "Trains",
                    "Fingerprint", "Routes", "Work", "Source"),
                   "Each turn version from the crew prints, with its work (for the merge check)"),
    "taxi": (("From", "To", "Day minutes", "Night minutes", "Source"), "Taxi times in minutes (day 06:00-21:59, "
             "night 22:00-05:59)"),
    "route_codes": (("Code", "Route", "Source"), "Route knowledge codes and the routes they cover"),
    "route_upkeep": (("Code", "Route", "Kept up with", "Kept up with route", "Source"), "Route codes with few or no "
                     "booked turns, and the code whose booked work keeps them up (blank: any one of the codes "
                     "listed together keeps up the others)"),
}

_ROUTE_CODE = re.compile(r"^[A-Z]{2,4}\d{2,5}[A-Z]?$")


class CompendiumError(Exception):
    """A file that is not a crew diagram compendium in Word."""


@dataclass
class Section:
    heading: str
    paras: List[str] = field(default_factory=list)
    tables: List[List[List[str]]] = field(default_factory=list)      # rows of cells; a cell's paragraphs on lines


def _text(el) -> str:
    return "".join(t.text or "" for t in el.iter(W + "t"))


def sections(path: str) -> List[Section]:
    """The file's headings in order, each with the paragraphs and tables under it (the guards of every Office
    reader first)."""
    from rstools import limits, safexml
    from rstools.fsutil import check_parts
    limits.check_size(path, "OFFICE_MAX_BYTES", "Office file")
    try:
        with zipfile.ZipFile(path) as z:
            check_parts(z)
            root = safexml.fromstring(z.read("word/document.xml"), os.path.basename(path))
    except (zipfile.BadZipFile, KeyError) as exc:
        raise CompendiumError("it is not a Word file.") from exc
    except NotImplementedError as exc:          # audit 5: a zip packed in a way Python cannot open
        raise CompendiumError("it is packed in a way the app cannot open. Save it again in Word.") from exc
    except safexml.UnsafeXMLError as exc:
        raise CompendiumError(str(exc)) from exc
    except (ET.ParseError, RecursionError) as exc:  # audit 5: document.xml not well formed (damaged, half saved)
        raise CompendiumError("its text is damaged or was not saved in full. Save it again in Word.") from exc
    body = root.find(W + "body")
    out = [Section("")]
    for el in (body if body is not None else ()):
        if el.tag == W + "p":
            text = " ".join(_text(el).split())
            style = el.find(f"{W}pPr/{W}pStyle")
            if style is not None and style.get(W + "val", "").lower().startswith("heading") and text:
                out.append(Section(text))
            elif text:
                out[-1].paras.append(text)
        elif el.tag == W + "tbl":
            rows = [["\n".join(" ".join(_text(p).split()) for p in tc.iter(W + "p") if _text(p).strip())
                     for tc in tr.findall(W + "tc")] for tr in el.findall(W + "tr")]
            out[-1].tables.append(rows)
    return out


def _find(secs: Sequence[Section], *names: str) -> Optional[Section]:
    for s in secs:
        h = s.heading.lower()
        if any(n in h for n in names):
            return s
    return None


def _items(s: Optional[Section]) -> List[str]:
    """A section's list items: its paragraphs after the sentence that introduces them, less footnotes."""
    if s is None:
        return []
    out = []
    for p in s.paras:
        if p.endswith(":") or p.startswith("*") or len(p) > 80:
            continue
        out.append(p.strip(" .;"))
    return out


_CLASSES = re.compile(r"\bclass(?:es)?\s+((?:\d{3}(?:\s*(?:,|&|and)\s*)?)+)(?:\s+only)?", re.I)


def _classes(text: str) -> Tuple[str, str]:
    """('377 171', the text without it) from 'Platform 5 classes 171 & 377 only'."""
    m = _CLASSES.search(text)
    if not m:
        return "", text.strip()
    found = " ".join(sorted(set(re.findall(r"\d{3}", m.group(1)))))
    return found, " ".join((text[:m.start()] + text[m.end():]).replace("()", "").split()).strip(" ,(")


def _table(secs: Sequence[Section], first: str) -> Optional[List[List[str]]]:
    """The first table whose first cell is `first` (for the parts kept as one table with no heading)."""
    for sec in secs:
        for t in sec.tables:
            if t and t[0] and t[0][0].strip().lower() == first:
                return t
    return None


def _num(text: str) -> str:
    m = re.match(r"\s*(\d+)", text or "")
    return m.group(1) if m else ""


def read(path: str) -> Dict[str, List[Dict[str, str]]]:
    """Every list a compendium gives (a list it does not give is left out), each row with its Source. A compendium
    given only as PDF gives its walking times (rstools.crew.pdfbook)."""
    src = os.path.basename(path)
    if path.lower().endswith(".pdf"):
        from .pdfbook import PdfBookError, walks as pdf_walks
        try:
            rows = pdf_walks(path)
        except PdfBookError as exc:
            raise CompendiumError(str(exc)) from None
        if not rows:
            raise CompendiumError("it has no walking times table (Location, From, To, Mins) the app can read. From "
                                  "a PDF only the walking times are read: save the compendium as Word for the rest.")
        return {"walking": [{**r, "Source": src} for r in rows]}
    secs = sections(path)
    out: Dict[str, List[Dict[str, str]]] = {}

    def put(name: str, row: Dict[str, str]) -> None:
        out.setdefault(name, []).append({**row, "Source": src})
    for place in _items(_find(secs, "full berth")):
        put("full_berth", {"Place": place})
    for line in _items(_find(secs, "prepped by depot")):
        m = re.match(r"(.*?)\s+at\s+(.+)$", line)
        if m:
            put("depot_prep", {"Depot": m.group(2), "Classes": " ".join(sorted(set(re.findall(r"\d{3}",
                                                                                            m.group(1)))))})
    s = _find(secs, "signed by association")
    if s is not None:
        cells = [c for t in s.tables for r in t for c in r] + s.paras
        for cell in cells:
            for line in cell.split("\n"):
                line = line.strip(" .;")
                if line and not line.endswith(":") and len(line) <= 80 and not line.lower().startswith("as part"):
                    put("by_association", {"Siding": line})
    s = _find(secs, "berthing of trains")
    if s is not None:
        for k, table in enumerate(s.tables):
            for r in table:
                if len(r) < 2 or not r[0].strip() or r[0].strip().lower() == "place":
                    continue
                classes, lines = _classes(r[1])
                put("running_lines" if k == 0 else "immobilised",
                    {"Place": r[0].strip(), "Lines": lines, "Classes": classes})
    s = _find(secs, "restricted waiting")
    marks = {m.group(1): m.group(2).strip() for p in (s.paras if s else ())
             for m in [re.match(r"(\*+)\s*[–-]\s*(.+)$", p)] if m}
    for line in _items(s):
        m = re.match(r"(.+?)\s+[–-]\s+(\d+)\s*min\w*\s*(\**)\s*(.*)$", line)
        if m:
            note = "; ".join(x for x in (marks.get(m.group(3), ""), m.group(4).strip(" ()")) if x)
            put("restricted_waiting", {"Place": m.group(1), "Minutes": m.group(2), "Note": note})
    s = _find(secs, "relief on buffer stops")
    if s is not None and s.paras:
        put("buffer_relief", {"Rule": " ".join(s.paras)})
    s = _find(secs, "prep, disposal")
    if s is not None and s.tables:
        traction = ""
        for r in s.tables[0][2:]:
            if len(r) < 7:
                continue
            traction = re.sub(r"(?i)^class\s*", "", r[0]).strip() or traction
            vals = [_num(x) for x in r[2:7]]
            if vals[0] or vals[3]:
                put("prep", {"Traction": traction, "Cars": _num(r[1]), "PB": vals[0], "PP": _num(r[3]),
                             "B": _num(r[4]), "PC": _num(r[5]), "TC": _num(r[6]),
                             "Change ends": _num(r[7]) if len(r) > 7 else ""})
    s = _find(secs, "attach and detach")
    if s is not None and s.tables:
        for r in s.tables[0][1:]:
            if len(r) >= 3 and _num(r[0]):
                put("attach_detach", {"Traction": r[0].strip(), "Passenger": _num(r[1]), "Empty": _num(r[2])})
    s = _find(secs, "sign on/off allowances")
    if s is not None and s.tables:
        depot = ""
        for r in s.tables[0][2:]:
            if len(r) < 9:
                continue
            depot = r[0].strip() or depot
            put("sign_on", {"Depot": depot, "Location": r[2].strip(), "Drivers on": _num(r[3]),
                            "Drivers off": _num(r[4]), "Conductors on": _num(r[5]), "Conductors off": _num(r[6]),
                            "OBS on": _num(r[7]), "OBS off": _num(r[8])})
    s = _find(secs, "walking times")
    walks = s.tables[0] if s is not None and s.tables else _table(secs, "locations")
    area = ""
    for r in (walks or [])[1:]:
        if len(r) == 1:
            area = r[0].strip()
        elif len(r) >= 3 and _num(r[2]):
            ends = [x.strip() if not area or x.strip().lower().startswith(area.lower()) else f"{area} {x.strip()}"
                    for x in r[:2]]
            put("walking", {"From": ends[0], "To": ends[1], "Minutes": _num(r[2])})
    s = _find(secs, "code order")
    for r in (s.tables[0] if s is not None and s.tables else [])[1:]:
        if len(r) >= 2 and _ROUTE_CODE.match(r[0].strip()) and r[1].strip():
            put("route_codes", {"Code": r[0].strip(), "Route": " ".join(r[1].split())})
    s = _find(secs, "signed collectively")
    by = ("", "")              # (the code that keeps the rows below up, its route); the cell is merged down
    for r in (s.tables[0] if s is not None and s.tables else [])[1:]:
        if len(r) < 3 or not _ROUTE_CODE.match(r[0].strip()):
            continue
        right = r[2].strip()
        if _ROUTE_CODE.match(right):
            by = (right, " ".join(r[3].split()) if len(r) > 3 else "")
        elif right:
            by = ("", " ".join(right.split()))        # (a note in place of a code: any one of these codes)
        put("route_upkeep", {"Code": r[0].strip(), "Route": " ".join(r[1].split()), "Kept up with": by[0],
                             "Kept up with route": by[1]})
    taxis = _table(secs, "from")
    if taxis and len(taxis[0]) >= 4 and taxis[0][1].strip().lower() == "to":
        for r in taxis[1:]:
            if len(r) >= 4 and _num(r[2]):
                put("taxi", {"From": r[0].strip(), "To": r[1].strip(), "Day minutes": _num(r[2]),
                             "Night minutes": _num(r[3])})
    if not out:
        raise CompendiumError("it has none of a crew diagram compendium's headings (Full Berth Locations, Walking "
                              "Times...). Check it is a compendium saved as Word.")
    from rstools import formats       # a heading found with nothing under it read: its layout may have changed
    formats.unread(path, "sections whose tables or lists", [
        s.heading for key, words in HEADINGS for s in [_find(secs, *words)]
        if s is not None and (s.paras or s.tables) and key not in out])
    return out


# each list read under a heading, and the heading's words (read() finds them the same way)
HEADINGS = (("full_berth", ("full berth",)), ("depot_prep", ("prepped by depot",)),
            ("by_association", ("signed by association",)), ("running_lines", ("berthing of trains",)),
            ("restricted_waiting", ("restricted waiting",)), ("prep", ("prep, disposal",)),
            ("attach_detach", ("attach and detach",)), ("sign_on", ("sign on/off allowances",)),
            ("walking", ("walking times",)), ("route_codes", ("code order",)),
            ("route_upkeep", ("signed collectively",)))


def folder(where: Optional[str] = None) -> str:
    if where:
        return where
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), FOLDER)


def save(lists: Dict[str, List[Dict[str, str]]], where: Optional[str] = None) -> List[str]:
    """Write each list given (replacing that list), the others kept. Returns the files written."""
    d = folder(where)
    os.makedirs(d, exist_ok=True)
    done = []
    for name, rows in lists.items():
        cols = LISTS[name][0]
        p = os.path.join(d, name + ".csv")
        csvfile.write(p, cols, rows)
        done.append(p)
    return done


def load(where: Optional[str] = None, warn: Callable[[str], None] = lambda m: None) -> Dict[str, List[Dict[str, str]]]:
    """Every list kept in the data folder (a list not read yet is empty)."""
    d = folder(where)
    out: Dict[str, List[Dict[str, str]]] = {name: [] for name in LISTS}
    for name in LISTS:
        p = os.path.join(d, name + ".csv")
        if os.path.exists(p):
            try:
                out[name] = csvfile.read(p, what="crew rules list")[1]
            except OSError as exc:
                warn(f"Warning: {exc}, so its crew rules were left out.")
    return out


def add(paths: Sequence[str], where: Optional[str] = None) -> Tuple[Dict[str, int], List[str]]:
    """Read each compendium and keep its lists ((list name -> rows kept), a message for each file that could not
    be read). Lists from several files given together are joined."""
    joined: Dict[str, List[Dict[str, str]]] = {}
    errors = []
    for p in paths:
        try:
            for name, rows in read(p).items():
                have = joined.setdefault(name, [])
                seen = {tuple(v for k, v in r.items() if k != "Source") for r in have}
                have.extend(r for r in rows if tuple(v for k, v in r.items() if k != "Source") not in seen)
        except (OSError, ValueError, CompendiumError) as exc:
            errors.append(f"{os.path.basename(p)}: {exc}")
    save(joined, where)
    return {name: len(rows) for name, rows in joined.items()}, errors
