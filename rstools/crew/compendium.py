"""Crew diagram compendiums (Word): the rules crew diagrams are built to, read into editable lists in the data
folder (`crew_rules`, one CSV per rule), so each new issue is read again rather than built into the app. Real
compendiums are for internal use only: read on the planner's PC, never shipped; the tests use made-up ones.

A compendium is read by its headings, as its writers lay it out: each rule is the paragraphs or table under the
heading that names it, wherever in the file that heading comes again (a part for one operator or one depot repeats
the headings with tables of its own). A heading the file does not have leaves that list empty, and a list the planner
has edited is kept until a compendium is read again. Each operator's lists are kept apart, by the operator its
compendium's title names (operator_of): reading one replaces that operator's rows only. The walking times are also
kept by what gave them (keep_walks), as they come in a file of their own and from a compendium given as PDF too."""
from __future__ import annotations

import os
import re
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from typing import Callable, Dict, Iterable, List, Optional, Sequence, Tuple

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
                   "Prep", "Choice", "Joins",
                   "Joins at", "Joins TIPLOC", "Leaves", "Leaves at", "Leaves TIPLOC", "Source"),
                  "Each turn's trains worked, from the crew prints (for the date splits report's crew tabs), and "
                  "the trains it only prepares, attaches to, assists with or puts away (Prep: the activity; Choice: "
                  "1 A or 1 B, where the turn gives a choice of work)"),
    "crew_turns": (("Print", "Depot", "Turn", "Plan", "Days", "From", "To", "Signs on", "Signs off", "Trains",
                    "Prepares", "Fingerprint", "Routes", "Work", "Source"),
                   "Each turn version from the crew prints, with its work (for the merge check)"),
    "taxi": (("From", "To", "Day minutes", "Night minutes", "Source"), "Taxi times in minutes (day 06:00-21:59, "
             "night 22:00-05:59)"),
    "route_codes": (("Code", "Route", "Source"), "Route knowledge codes and the routes they cover"),
    "route_upkeep": (("Code", "Route", "Kept up with", "Kept up with route", "Source"), "Route codes with few or no "
                     "booked turns, and the code whose booked work keeps them up (blank: any one of the codes "
                     "listed together keeps up the others)"),
}
FROM_PRINTS = ("relief_points", "crew_work", "crew_turns")
# a compendium's lists say whose compendium each row is from, so that one operator's never replaces another's
LISTS.update({name: (cols[:-1] + ("Operator", "Source"), what) for name, (cols, what) in LISTS.items()
              if name not in FROM_PRINTS})

NOT_LISTED = "Any walk within a place not listed"    # the walking list's row (From) for what a compendium allows for
                                                    # a walk between platforms, rooms and taxi points it does not list
_ALLOWED = re.compile(r"\bwalking allowances?\b.*\bnot (?:mentioned|listed|shown)\b.*?\b(\d+) ?min", re.I)

_ROUTE_CODE = re.compile(r"^[A-Z]{2,4}\d{2,5}[A-Z]?$")


class CompendiumError(Exception):
    """A file that is not a crew diagram compendium in Word."""


@dataclass
class Section:
    heading: str
    paras: List[str] = field(default_factory=list)
    tables: List[List[List[str]]] = field(default_factory=list)      # rows of cells; a cell's paragraphs on lines
    grids: List[List[List[str]]] = field(default_factory=list)       # the same, a cell merged across columns
                                                                     # followed by a blank for each other column


def _text(el) -> str:
    return "".join(t.text or "" for t in el.iter(W + "t"))


def _span(tc) -> int:
    """The columns a cell is merged across (1 when it is not)."""
    el = tc.find(f"{W}tcPr/{W}gridSpan")
    n = _num(el.get(W + "val", "") if el is not None else "")
    return min(max(int(n), 1), 100) if n and len(n) < 4 else 1


def sections(path: str) -> List[Section]:
    """The file's headings in order, each with the paragraphs and tables under it (the guards of every Office
    reader first)."""
    from rstools import safexml
    from rstools.fsutil import word_body
    try:
        root = word_body(path)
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
            rows, grid = [], []
            for tr in el.findall(W + "tr"):
                cells = [("\n".join(" ".join(_text(p).split()) for p in tc.iter(W + "p") if _text(p).strip()),
                          _span(tc)) for tc in tr.findall(W + "tc")]
                rows.append([text for text, _n in cells])
                grid.append([x for text, n in cells for x in [text] + [""] * (n - 1)])
            out[-1].tables.append(rows)
            out[-1].grids.append(grid)
    return out


def _find(secs: Sequence[Section], *names: str) -> List[Section]:
    """Every section whose heading has one of the names (CRW-5: only the first was read)."""
    return [s for s in secs if any(n in s.heading.lower() for n in names)]


def _items(secs: Sequence[Section]) -> List[str]:
    """The sections' list items: their paragraphs after the sentence that introduces them, less footnotes."""
    out = []
    for p in (p for s in secs for p in s.paras):
        if p.endswith(":") or p.startswith("*") or len(p) > 80:
            continue
        out.append(p.strip(" .;"))
    return out


def _first_cell(table: List[List[str]]) -> str:
    return table[0][0].strip().lower() if table and table[0] else ""


def _tables(secs: Sequence[Section]) -> List[List[List[str]]]:
    """The sections' tables laid out as their first is (a table of something else can share a heading)."""
    found = [t for s in secs for t in s.tables if t]
    return [t for t in found if _first_cell(t) == _first_cell(found[0])]


_CLASSES = re.compile(r"\bclass(?:es)?\s+((?:\d{3}(?:\s*(?:,|&|and)\s*)?)+)(?:\s+only)?", re.I)


def _classes(text: str) -> Tuple[str, str]:
    """('377 171', the text without it) from 'Platform 5 classes 171 & 377 only'."""
    m = _CLASSES.search(text)
    if not m:
        return "", text.strip()
    found = " ".join(sorted(set(re.findall(r"\d{3}", m.group(1)))))
    return found, " ".join((text[:m.start()] + text[m.end():]).replace("()", "").split()).strip(" ,(")


def _starting(secs: Sequence[Section], first: str) -> List[List[List[str]]]:
    """The tables whose first cell is `first` (for the parts kept as a table with no heading)."""
    return [t for sec in secs for t in sec.tables if _first_cell(t) == first]


def _num(text: str) -> str:
    m = re.match(r"\s*(\d+)", text or "")
    return m.group(1) if m else ""


def _place(row: List[str]) -> str:
    """The place a one-cell row of a walking times table names for the walks below it; '' for any other row, and for
    a footnote ('* A 2 min allowance can be used for...'), which the walks below it do not belong to."""
    name = " ".join(row[0].split()) if len(row) == 1 else ""
    return "" if name.startswith("*") else name


def _within(end: str, areas: Iterable[str]) -> bool:
    """Whether a walk's end names its own place: the table's place it is under, or another ('Selhurst Platforms'
    under Norwood)."""
    return any(re.match(re.escape(a) + r"(?!\w)", end, re.I) for a in areas)


_TITLE = re.compile(r"(?:.*\bD\d{3}(?:-\w)?\s+)?(.*?)[\s–-]*\b(?:train\s?crew|crew|drivers?|conductors?|obs|train|"
                    r"diagram\w*|compendium)\b", re.I)


def operator_of(title: str) -> str:
    """The operator a compendium's title or file name gives: the words before what it is ('Southern & Gatwick
    Express Traincrew Diagram Compendium' -> 'Southern & Gatwick Express', and the same after a document number);
    '' when it names none ('Drivers Compendium') or is no compendium's title."""
    title = " ".join(str(title or "").replace("_", " ").split())
    m = _TITLE.match(title) if "compendium" in title.lower() and len(title) <= 200 else None
    return re.sub(r"(?i)^the\b\s*", "", m.group(1)).strip(" ,.–-") if m else ""


def _same_operator(a: str, b: str) -> bool:
    return re.sub(r"[^a-z0-9]", "", a.lower().replace("&", "and")) == re.sub(
        r"[^a-z0-9]", "", b.lower().replace("&", "and"))


def read(path: str) -> Dict[str, List[Dict[str, str]]]:
    """Every list a compendium gives (a list it does not give is left out), each row with its Operator and Source. A
    compendium given only as PDF gives its walking times (rstools.crew.pdfbook)."""
    src = os.path.basename(path)
    operator = operator_of(src)
    if path.lower().endswith(".pdf"):
        from .pdfbook import PdfBookError, walks as pdf_walks
        try:
            rows = pdf_walks(path)
        except PdfBookError as exc:
            raise CompendiumError(str(exc)) from None
        if not rows:
            raise CompendiumError("it has no walking times table (Location, From, To, Mins) the app can read. From "
                                  "a PDF only the walking times are read: save the compendium as Word for the rest.")
        return {"walking": [{**r, "Operator": operator, "Source": src} for r in rows]}
    secs = sections(path)
    titles = [t for s in secs[:2] for t in [s.heading] + s.paras[:5]]           # (before or as the first heading)
    operator = next((op for op in map(operator_of, titles) if op), operator)
    out: Dict[str, List[Dict[str, str]]] = {}

    def put(name: str, row: Dict[str, str]) -> None:
        kept = {**row, "Operator": operator, "Source": src}
        if kept not in out.setdefault(name, []):            # (a part's own table repeats rows of the main one)
            out[name].append(kept)
    for place in _items(_find(secs, "full berth")):
        put("full_berth", {"Place": place})
    for line in _items(_find(secs, "prepped by depot")):
        m = re.match(r"(.*?)\s+at\s+(.+)$", line)
        if m:
            put("depot_prep", {"Depot": m.group(2), "Classes": " ".join(sorted(set(re.findall(r"\d{3}",
                                                                                            m.group(1)))))})
    for s in _find(secs, "signed by association"):
        cells = [c for t in s.tables for r in t for c in r] + s.paras
        for cell in cells:
            for line in cell.split("\n"):
                line = line.strip(" .;")
                if line and not line.endswith(":") and len(line) <= 80 and not line.lower().startswith("as part"):
                    put("by_association", {"Siding": line})
    for s in _find(secs, "berthing of trains"):
        for k, table in enumerate(s.tables):
            for r in table:
                if len(r) < 2 or not r[0].strip() or r[0].strip().lower() == "place":
                    continue
                classes, lines = _classes(r[1])
                put("running_lines" if k == 0 else "immobilised",
                    {"Place": r[0].strip(), "Lines": lines, "Classes": classes})
    for s in _find(secs, "restricted waiting"):
        marks = {m.group(1): m.group(2).strip() for p in s.paras
                 for m in [re.match(r"(\*+)\s*[–-]\s*(.+)$", p)] if m}
        for line in _items([s]):
            m = re.match(r"(.+?)\s+[–-]\s+(\d+)\s*min\w*\s*(\**)\s*(.*)$", line)
            if m:
                note = "; ".join(x for x in (marks.get(m.group(3), ""), m.group(4).strip(" ()")) if x)
                put("restricted_waiting", {"Place": m.group(1), "Minutes": m.group(2), "Note": note})
    for s in _find(secs, "relief on buffer stops"):
        if s.paras:
            put("buffer_relief", {"Rule": " ".join(s.paras)})
    for table in _tables(_find(secs, "prep, disposal")):
        traction = ""
        for r in table[2:]:
            if len(r) < 7:
                continue
            traction = re.sub(r"(?i)^class\s*", "", r[0]).strip() or traction
            vals = [_num(x) for x in r[2:7]]
            if vals[0] or vals[3]:
                put("prep", {"Traction": traction, "Cars": _num(r[1]), "PB": vals[0], "PP": _num(r[3]),
                             "B": _num(r[4]), "PC": _num(r[5]), "TC": _num(r[6]),
                             "Change ends": _num(r[7]) if len(r) > 7 else ""})
    for table in _tables(_find(secs, "attach and detach")):
        for r in table[1:]:
            if len(r) >= 3 and _num(r[0]):
                put("attach_detach", {"Traction": r[0].strip(), "Passenger": _num(r[1]), "Empty": _num(r[2])})
    for table in (g for s in _find(secs, "sign on/off allowances") for g in s.grids):
        depot = ""                  # (read by column: a note can be merged across the columns a row leaves empty)
        for r in table[2:] if _first_cell(table).startswith("depot") else ():
            if len(r) < 7 or not r[2].strip():
                continue
            depot = r[0].strip() or depot
            r = r + [""] * (9 - len(r))                 # (a table with no OBS columns)
            put("sign_on", {"Depot": depot, "Location": r[2].strip(), "Drivers on": _num(r[3]),
                            "Drivers off": _num(r[4]), "Conductors on": _num(r[5]), "Conductors off": _num(r[6]),
                            "OBS on": _num(r[7]), "OBS off": _num(r[8])})
    walks = [t for s in _find(secs, "walking times") for t in s.tables] or _starting(secs, "locations")
    areas = {_place(r) for t in walks for r in t[1:]} - {""}
    for table in walks:
        area = ""
        for r in table:                 # (the headings have no minutes, so are no walk)
            if len(r) == 1:
                area = _place(r) or area
            elif len(r) >= 3 and _num(r[2]):
                ends = [x if not area or _within(x, areas) else f"{area} {x}" for x in (r[0].strip(), r[1].strip())]
                put("walking", {"From": ends[0], "To": ends[1], "Minutes": _num(r[2])})
    for allowed in (m for s in _find(secs, "walking times") for p in s.paras for m in [_ALLOWED.search(p)] if m):
        put("walking", {"From": NOT_LISTED, "To": "", "Minutes": allowed.group(1)})
    for r in (r for t in _tables(_find(secs, "code order")) for r in t[1:]):
        if len(r) >= 2 and _ROUTE_CODE.match(r[0].strip()) and r[1].strip():
            put("route_codes", {"Code": r[0].strip(), "Route": " ".join(r[1].split())})
    by = ("", "")              # (the code that keeps the rows below up, its route); the cell is merged down
    for r in (r for t in _tables(_find(secs, "signed collectively")) for r in t[1:]):
        if len(r) < 3 or not _ROUTE_CODE.match(r[0].strip()):
            continue
        right = r[2].strip()
        if _ROUTE_CODE.match(right):
            by = (right, " ".join(r[3].split()) if len(r) > 3 else "")
        elif right:
            by = ("", " ".join(right.split()))        # (a note in place of a code: any one of these codes)
        put("route_upkeep", {"Code": r[0].strip(), "Route": " ".join(r[1].split()), "Kept up with": by[0],
                             "Kept up with route": by[1]})
    for taxis in _starting(secs, "from"):
        if len(taxis[0]) < 4 or taxis[0][1].strip().lower() != "to":
            continue
        for r in taxis[1:]:
            if len(r) >= 4 and _num(r[2]):
                put("taxi", {"From": r[0].strip(), "To": r[1].strip(), "Day minutes": _num(r[2]),
                             "Night minutes": _num(r[3])})
    if not out:
        raise CompendiumError("it has none of a crew diagram compendium's headings (Full Berth Locations, Walking "
                              "Times...). Check it is a compendium saved as Word.")
    from rstools import formats       # a heading found with nothing under it read: its layout may have changed
    formats.unread(path, "sections whose tables or lists", [
        s.heading for key, words in HEADINGS for s in _find(secs, *words)[:1]
        if (s.paras or s.tables) and key not in out])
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


COMPENDIUM, PDF, WALKS = "Compendium", "Compendium (PDF)", "Walking times file"     # what a walk was read from, first
                                                            # in its Source: 'Walking times file: Walking times.docx'


def _walks_from(lists: Dict[str, List[Dict[str, str]]], path: str) -> str:
    """What a file read gives its walking times as: a compendium in Word, one in PDF, or a file of them alone."""
    return PDF if path.lower().endswith(".pdf") else COMPENDIUM if set(lists) - {"walking"} else WALKS


def _walk_source(row: Dict[str, str], others: Iterable[str]) -> str:
    """What a kept walk was read from; '' for a row the planner added. A row kept before 5.0.32 has its file's name
    only: a PDF, a compendium when another list came from that file (`others`: those lists' Sources), else a walking
    times file."""
    source = str(row.get("Source") or "").strip()
    for kind in (COMPENDIUM, PDF, WALKS):
        if source.startswith(kind + ": "):
            return kind
    if source.lower().endswith(".pdf"):
        return PDF
    return (COMPENDIUM if source in others else WALKS) if source.lower().endswith((".docx", ".docm")) else ""


def _operator(row: Dict[str, str]) -> Optional[str]:
    """A kept row's operator: '' when its compendium named none. A row kept before 5.0.33 has no Operator column:
    the operator its Source's file name gives, else None (not known)."""
    if "Operator" in row:
        return str(row["Operator"] or "")
    source = str(row.get("Source") or "")
    return operator_of(source.split(": ", 1)[-1]) or None


def _read_again(row: Dict[str, str], operators: Iterable[str]) -> bool:
    """Whether a kept row goes when these operators' compendiums are read: its own operator's, or a row nothing says
    whose it is."""
    mine = _operator(row)
    return mine is None or not str(row.get("Source") or "").strip() or any(_same_operator(mine, x) for x in operators)


def _operators(rows: Iterable[Dict[str, str]]) -> List[str]:
    return list(dict.fromkeys(str(r.get("Operator") or "") for r in rows))


def _others(kept: Iterable[Dict[str, str]]) -> List[Dict[str, str]]:
    """Rows kept from other operators' compendiums, each with its operator (one from before 5.0.33 had none)."""
    return [{**r, "Operator": _operator(r) or ""} for r in kept]


def keep_walks(read_now: Dict[str, List[Dict[str, str]]], where: Optional[str] = None) -> List[Dict[str, str]]:
    """The walking list with the walks just read ({what they were read from: rows}): they replace those read before
    from the same operator's same kind of file (its next issue has another file name), and the rest stay beside them.
    Each file read took every other's walks away. The first of two rows for one walk is the one used (`Walks`), so
    the order is what wins: the
    planner's own rows, then what was read last, and of files read together a walking times file, then a compendium,
    then one in PDF."""
    kept = load(where)
    others = {str(r.get("Source") or "") for name, rows in kept.items() if name != "walking" for r in rows}
    old = [(_walk_source(r, others), r) for r in kept["walking"]]
    return ([r for kind, r in old if not kind]
            + [{**r, "Source": f"{kind}: {r['Source']}"} for kind in (WALKS, COMPENDIUM, PDF)
               for r in read_now.get(kind, ())]
            + _others(r for kind, r in old if kind and not (kind in read_now and _read_again(
                r, _operators(read_now[kind])))))


def add(paths: Sequence[str], where: Optional[str] = None) -> Tuple[Dict[str, int], List[str]]:
    """Read each compendium and keep its lists ((list name -> rows read), a message for each file that could not
    be read). Lists from several files given together are joined; another operator's rows read before stay, before
    these (where two operators give one traction an allowance, the one read last is used, as with one operator's)."""
    joined: Dict[str, List[Dict[str, str]]] = {}
    walks: Dict[str, List[Dict[str, str]]] = {}         # what gave them -> its walks
    errors = []

    def join(have: List[Dict[str, str]], rows: List[Dict[str, str]]) -> None:
        seen = {tuple(v for k, v in r.items() if k != "Source") for r in have}
        have.extend(r for r in rows if tuple(v for k, v in r.items() if k != "Source") not in seen)
    for p in paths:
        try:
            lists = read(p)
        except (OSError, ValueError, CompendiumError) as exc:
            errors.append(f"{os.path.basename(p)}: {exc}")
            continue
        for name, rows in lists.items():
            join(joined.setdefault(name, []), rows)
        if "walking" in lists:
            join(walks.setdefault(_walks_from(lists, p), []), lists["walking"])
    before = load(where) if joined else {}
    made = {name: _others(r for r in before[name] if not _read_again(r, _operators(rows))) + rows
            for name, rows in joined.items() if name != "walking"}
    save({**made, "walking": keep_walks(walks, where)} if walks else made, where)
    return {name: len(rows) for name, rows in joined.items()}, errors
