"""Timetable sets (stage 11 of the plan to 5.0): a period's files chosen once (Attune XMLs, VPT, TRENT prints, crew
prints, compendiums, CWNs, loadings, Section 4, the route TPRs, the associations tracker, platform workings, the
berthing chart, the changes report) and its date split parts worked out once,
so every tool shows the same parts. A set remembers where its files are; nothing is copied. The sets are kept in the
data folder's timetable_sets.json, with each set's parts and the file details they were worked out from (path,
time and size): the parts are worked out again only when an XML changes. Names and colours of the parts are the
planner's, kept with every other tool's (rstools.datesplit.load_names / load_colours)."""
from __future__ import annotations

import datetime as _dt
import os
from dataclasses import asdict, dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple
from rstools.plainerror import because

VERSION = 1
NAME_MOST = 60                              # characters in a set's name

# the set's files: (key, label)
FILES: Tuple[Tuple[str, str], ...] = (
    ("xmls", "Attune XML"),
    ("stp_xmls", "STP XML"),
    ("vpts", "VPT"),
    ("trent", "TRENT unit prints"),
    ("crew_prints", "Crew prints"),
    ("compendiums", "Compendiums"),
    ("cwns", "CWNs"),
    ("loadings", "Loadings"),
    ("section4", "Section 4"),
    ("tprs", "Route TPRs"),
    ("trackers", "Associations tracker"),
    ("workings", "Platform workings"),
    ("charts", "Berthing chart"),
    ("changes", "Changes report"),
)


# what each box takes (rstools.filetypes.KINDS), for its file window and for files that cannot be what it asks for
KINDS: Dict[str, Tuple[str, ...]] = {
    "xmls": ("xml",), "stp_xmls": ("xml",), "vpts": ("vpt",), "trent": ("trent",), "crew_prints": ("crew_print",),
    "compendiums": ("compendium",), "cwns": ("cwn",), "loadings": ("loadings", "train_list"),
    "section4": ("section4",), "tprs": ("tpr",), "trackers": ("workbook",), "workings": ("workbook",),
    "charts": ("workbook",), "changes": ("pdf",)}


def fitting(key: str, paths: Sequence[str]) -> Tuple[List[str], str]:
    """(the files that can go in a box, by their type; what to say of the others, '' when there are none)."""
    from rstools.filetypes import exts
    takes = exts(*KINDS[key])
    ok = [p for p in paths if p.lower().endswith(takes)]
    wrong = [os.path.basename(p) or p for p in paths if p not in ok]
    if not wrong:
        return ok, ""
    label = dict(FILES)[key]
    return ok, (f"{', '.join(wrong[:3])}{' and others' if len(wrong) > 3 else ''} cannot go in {label}, so "
                f"{'it was' if len(wrong) == 1 else 'they were'} left out.\n{label} takes {', '.join(takes)} files.")


def missing_words(tset: "TimetableSet") -> str:
    """The set's files that are no longer there, in words ('' when all are)."""
    labels = [(label, p) for key, label in FILES for p in tset.files(key) if not os.path.isfile(p)]
    if not labels:
        return ""
    return "Not found: " + "; ".join(f"{os.path.basename(p)} ({label})" for label, p in labels[:4]) + (
        f" and {len(labels) - 4} more" if len(labels) > 4 else "") + ". Choose the file again, or take it out."


class SetError(Exception):
    """A set that cannot be made, named or found, in plain words."""


@dataclass
class TimetableSet:
    name: str
    xmls: List[str] = field(default_factory=list)
    stp_xmls: List[str] = field(default_factory=list)
    vpts: List[str] = field(default_factory=list)
    trent: List[str] = field(default_factory=list)
    crew_prints: List[str] = field(default_factory=list)
    compendiums: List[str] = field(default_factory=list)
    cwns: List[str] = field(default_factory=list)
    loadings: List[str] = field(default_factory=list)
    section4: List[str] = field(default_factory=list)
    tprs: List[str] = field(default_factory=list)            # (these four since 5.0.51: see `load`)
    trackers: List[str] = field(default_factory=list)
    workings: List[str] = field(default_factory=list)
    charts: List[str] = field(default_factory=list)
    changes: List[str] = field(default_factory=list)
    earlier: str = ""                       # the set it is compared with (a name), '' for none
    checked: str = ""                       # the last Check everything: 'dd/mm/yyyy HH:MM: what it found'
    checklist: str = ""                     # ... and its checklist's path
    left_out: List[str] = field(default_factory=list)       # the checks Check everything leaves out (checkall keys)
    added: List[str] = field(default_factory=list)          # ... and those off by default (checkall.OFF) ticked on

    def files(self, key: str) -> List[str]:
        return list(getattr(self, key))

    def missing(self) -> List[str]:
        """The set's files no longer where it remembers them."""
        return [p for key, _l in FILES for p in self.files(key) if not os.path.isfile(p)]


@dataclass
class Parts:
    """A set's date split parts as the date splits report finds them (rstools.berthing.splitcheck.survey):
    `report` the report's parts (and Side by side's), `shown` the parts a run shows, `hidden` those a run leaves
    out or takes in, each with its kind."""
    report: List[dict]
    shown: List[dict]
    hidden: List[dict]
    stamp: List[list]                       # [[path, modified time, size]] of the XMLs read
    causes: Dict[str, str] = field(default_factory=dict)    # a part's dates -> its likely cause (splitcause), ''
    #                                                         where none is clear; none at all where not worked out

    def spans(self, which: str = "report"):
        return [_span(d) for d in getattr(self, which)]


def place(paths: Sequence[str]) -> Tuple[Dict[str, List[str]], List[str]]:
    """Files dropped anywhere on the Timetables page: (each box's files by its key, the files with no box of their
    own). An XML, VPT, Section 4 PDF, TPR PDF, compendium, crew print or TRENT print says what it is; a workbook can
    be a CWN, loadings, a tracker, platform workings or a chart, so it is left for the planner to drop on its box."""
    from rstools import filekind
    homes = {filekind.SECTION4: "section4", filekind.COMPENDIUM: "compendiums", filekind.CREW_PRINT: "crew_prints",
             filekind.TPR: "tprs"}
    by_ext = {".xml": "xmls", ".vpt": "vpts"}
    out: Dict[str, List[str]] = {}
    left: List[str] = []
    for p in paths:
        ext = os.path.splitext(p)[1].lower()
        key = by_ext.get(ext) or homes.get(filekind.kind(p) if ext in (".pdf", ".docx") else "")
        if not key and ext == ".docx":
            key = "trent"
        if key and os.path.isfile(p):
            out.setdefault(key, []).append(p)
        else:
            left.append(p)
    return out, left


def placed_words(placed: Dict[str, List[str]], left: Sequence[str], there: int = 0) -> str:
    """What a drop did, for the status line: the files added to each box, how many were `there` already, and those
    with no box of their own (`left`)."""
    from rstools.naming import plural
    labels = dict(FILES)
    said = []
    if placed:
        said.append("Added " + ", ".join(f"{plural(len(ps), 'file')} to {labels[k]}" for k, ps in placed.items()) + ".")
    if there:
        said.append(f"{plural(there, 'file')} {'was' if there == 1 else 'were'} already there.")
    if left:
        said.append(f"{plural(len(left), 'file')} {'was' if len(left) == 1 else 'were'} left out: drop a workbook on "
                    "the box it belongs in (CWNs, Loadings, Associations tracker, Platform workings or Berthing "
                    "chart), and a changes report on its own.")
    return " ".join(said)


def store_path() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "timetable_sets.json")


def _clean_name(name: str) -> str:
    name = " ".join((name or "").split())
    if not name:
        raise SetError("Give the timetable set a name, e.g. May 27 Proof 1.")
    return name


def _new_name(name: str) -> str:
    """A name typed for a set, or SetError when it is blank or too long (never cut short without a word)."""
    name = _clean_name(name)
    if len(name) > NAME_MOST:
        raise SetError(f"A timetable set's name can have up to {NAME_MOST} characters, and this one has {len(name)}. "
                       "Give it a shorter one.")
    return name


def _set_of(raw: dict) -> Optional[TimetableSet]:
    try:
        name = _clean_name(str(raw.get("name", ""))[:NAME_MOST])
    except SetError:
        return None
    lists = {key: [str(p) for p in raw.get(key, []) if isinstance(p, str) and p.strip()]
             for key, _l in FILES if isinstance(raw.get(key, []), list)}
    def keys(name: str) -> List[str]:
        got = raw.get(name, [])
        return [k for k in got if isinstance(k, str)] if isinstance(got, list) else []
    return TimetableSet(name, earlier=str(raw.get("earlier", "") or ""), checked=str(raw.get("checked", "") or ""),
                        checklist=str(raw.get("checklist", "") or ""),
                        left_out=keys("left_out"), added=keys("added"), **lists)


def load(path: str = "") -> Tuple[List[TimetableSet], Dict[str, Parts]]:
    """(the sets, oldest first; their parts by set name). Nothing when the file is missing or cannot be read. A kind
    of file the version that wrote it did not have is empty, and one this version does not know is passed over (so
    5.0.50 opens a file with 5.0.51's kinds, and leaves them out when it next saves the sets)."""
    from rstools.fsutil import read_json
    path = path or store_path()
    if not os.path.isfile(path):
        return [], {}
    try:
        data = read_json(path, "SETTINGS_MAX_BYTES", "Timetable sets file")
    except (OSError, ValueError, RecursionError):       # (audit 5: JSON nested too deep)
        return [], {}
    if not isinstance(data, dict):
        return [], {}
    raw_sets, raw_parts = data.get("sets"), data.get("parts")     # audit 5: {"sets": 5}, {"parts": 1.5}
    sets = [s for s in (_set_of(r) for r in (raw_sets if isinstance(raw_sets, list) else [])
                        if isinstance(r, dict)) if s is not None]
    parts: Dict[str, Parts] = {}
    for name, p in (raw_parts if isinstance(raw_parts, dict) else {}).items():
        if isinstance(p, dict) and all(isinstance(p.get(k), list) for k in ("report", "shown", "hidden", "stamp")) \
                and _spans_read(p):
            causes = p.get("causes")
            causes = causes if isinstance(causes, dict) else {}
            parts[str(name)] = Parts(p["report"], p["shown"], p["hidden"], p["stamp"],
                                     {str(k): str(v) for k, v in causes.items()})
    return sets, parts


def save(sets: Sequence[TimetableSet], parts: Dict[str, Parts], path: str = "") -> bool:
    from rstools.fsutil import write_json
    names = {s.name for s in sets}
    return write_json(path or store_path(), {
        "version": VERSION,
        "sets": [asdict(s) for s in sets],
        "parts": {n: asdict(p) for n, p in sorted(parts.items()) if n in names}})


def record_check(name: str, found: str, checklist: str, when=None, path: str = "") -> bool:
    """The set's last Check everything kept ('dd/mm/yyyy HH:MM: what it found' and the checklist), in the file
    as it is now (another window may have changed it meanwhile); False when the set is gone or it cannot be saved."""
    import datetime as _dt
    sets, parts = load(path)
    try:
        tset = find(sets, name)
    except SetError:
        return False
    tset.checked = f"{when or _dt.datetime.now():%d/%m/%Y %H:%M}: {found}"
    tset.checklist = checklist
    return save(sets, parts, path)


def find(sets: Sequence[TimetableSet], name: str) -> TimetableSet:
    for s in sets:
        if s.name.casefold() == (name or "").strip().casefold():
            return s
    raise SetError(f"There is no timetable set called {name}. Choose one of: "
                   + (", ".join(s.name for s in sets) or "none yet") + ".")


def put(sets: List[TimetableSet], new: TimetableSet, was: str = "") -> List[TimetableSet]:
    """The sets with `new` added, or put in place of `was` (renamed or changed). Names are unique, case aside."""
    new.name = _new_name(new.name)
    taken = next((s.name for s in sets if s.name.casefold() == new.name.casefold()
                  and s.name.casefold() != was.casefold()), "")
    if taken:                                    # (said first: a set renamed to its earlier timetable's name)
        raise SetError(f"There is already a timetable set called {taken}: give this one another name.")
    if new.earlier.casefold() == new.name.casefold():
        raise SetError("A timetable set cannot be compared with itself: choose another earlier timetable.")
    out, placed = [], False
    for s in sets:
        if was and s.name.casefold() == was.casefold():
            out.append(new)
            placed = True
        else:
            out.append(s)
    if not placed:
        out.append(new)
    if was and was != new.name:                  # sets compared with the renamed one follow it
        for s in out:
            if s.earlier.casefold() == was.casefold():
                s.earlier = new.name
    return out


def remove(sets: Sequence[TimetableSet], name: str) -> List[TimetableSet]:
    """The sets without `name`; sets compared with it are compared with none."""
    gone = find(sets, name)
    out = [s for s in sets if s is not gone]
    for s in out:
        if s.earlier.casefold() == gone.name.casefold():
            s.earlier = ""
    return out


# ------------------------------------------------------------------------------------------------- the parts
def _stamp(paths: Sequence[str]) -> List[list]:
    out = []
    for p in paths:
        try:
            st = os.stat(p)
            out.append([os.path.abspath(p), int(st.st_mtime_ns), st.st_size])
        except OSError:
            out.append([os.path.abspath(p), 0, -1])
    return out


def _dict(span) -> dict:
    core = span.core
    return {"start": span.start.isoformat(), "end": span.end.isoformat(), "name": span.name, "kind": span.kind,
            "days": span.days, "core": [core.start.isoformat(), core.end.isoformat()] if core is not None else None}


def _spans_read(p: dict) -> bool:
    """Audit 5: whether every part kept for a set reads as a span (a date missing or of the wrong type, damaged
    days or core); a set whose parts do not is left without them, so they are worked out again when needed."""
    try:
        for k in ("report", "shown", "hidden"):
            for d in p[k]:
                _span(d)
    except (KeyError, ValueError, TypeError, IndexError, OverflowError, AttributeError):
        return False
    return True


def _span(d: dict):
    from rstools.datesplit import Span
    core = d.get("core")
    return Span(_dt.date.fromisoformat(d["start"]), _dt.date.fromisoformat(d["end"]), str(d.get("name", "")),
                Span(_dt.date.fromisoformat(core[0]), _dt.date.fromisoformat(core[1])) if core else None,
                int(d.get("days", 0) or 0), str(d.get("kind", "")))


def parts_for(tset: TimetableSet, kept: Optional[Parts] = None, log: Callable[[str], None] = lambda m: None,
              progress: Callable[[float, str], None] = lambda f, m: None) -> Parts:
    """The set's date split parts: `kept` when its XMLs are unchanged since they were worked out, else worked out
    again from the XMLs as the date splits report does (splitcheck.survey). Names are left off: they are the
    planner's, put on when shown (datesplit.name_all with load_names). SetError when the set has no XML."""
    xmls = tset.xmls + tset.stp_xmls
    if not xmls:
        raise SetError(f"The timetable set {tset.name} has no Attune XML, so it has no date split parts.")
    stamp = _stamp(xmls)
    if kept is not None and up_to_date(tset, kept):
        return kept
    from rstools.berthing import engine
    from rstools.berthing.splitcheck import survey
    try:
        found = survey(xmls, {}, log, progress)
    except engine.BerthingError as exc:
        raise SetError(str(exc)) from None
    return Parts([_dict(s) for s in found.spans], [_dict(s) for s in found.shown], [_dict(s) for s in found.hidden],
                 stamp, _causes(found.xmls, found.spans, log))


def _causes(xmls: Sequence[Any], spans, log: Callable[[str], None]) -> Dict[str, str]:
    """Each part's likely cause, against the main part (rstools.splitcause: a summer timetable or leaf fall), by
    its dates, from the XMLs as read; none for the main part, '' for a part with no clear cause. Only a help: {} when
    it cannot be worked out."""
    from rstools import splitcause as SC
    try:
        found = SC.details(SC.from_xml(xmls), spans)
    except Exception as exc:                # the parts stand without their causes
        log(f"Note: the date split parts' likely causes could not be worked out ({because(exc)}).")
        return {}
    out = {}
    for span in spans:
        c = found.get(span.dates())
        if c is not None:
            out[span.dates()] = SC.cause(c, span)
    return out


def up_to_date(tset: TimetableSet, parts: Optional[Parts]) -> bool:
    """The parts were worked out from the set's XMLs as they are now, their likely causes too (an earlier version
    kept them without)."""
    return (parts is not None and parts.stamp == _stamp(tset.xmls + tset.stp_xmls)
            and (len(parts.report) < 2 or bool(parts.causes)))


def parts_text(parts: Parts, names: Optional[Dict[str, str]] = None) -> str:
    """'3 parts: Main, Summer, 29/08/27 to 30/08/27' (a part without a name by its dates); 'no date splits'."""
    from rstools.datesplit import name_all
    from rstools.naming import plural
    shown = name_all(parts.spans(), names or {})
    if len(shown) <= 1:
        return "no date splits"
    return f"{plural(len(shown), 'part')}: " + ", ".join(s.label() for s in shown)


# --------------------------------------------------------------------------------------- filling a tool's boxes
def fill(boxes: Dict[str, str], tset: TimetableSet, wants: Dict[str, str], again: bool = False) -> Dict[str, str]:
    """A page's boxes filled from the set: `wants` maps a box to the set's file key it takes (e.g. {'xml':
    'xmls'}). Only empty boxes are filled, unless `again` (Fill from the set again), and a box the set has no file
    for is left as it is. Several files go in one box as the app writes them ('a.xml; b.xml')."""
    out = dict(boxes)
    for box, key in wants.items():
        got = tset.files(key)
        if got and (again or not (out.get(box) or "").strip()):
            out[box] = "; ".join(got)
    return out
