"""Which day-specific trains and unit diagrams in an Attune plan could be merged into one (TO, WO and ThO into TWThO).

A train's versions can be merged when they share their TID and plan type, run on separate days, cover the same weeks
and have no difference in anything that matters: times, platforms, stops, lines, allowances, timing load and the rest
of the train's details (from the VPT, when one is chosen; the XML alone gives times, platforms and stops), and the
same formation (the units of the XML's diagrams working it). A unit diagram's versions can be merged when they share
their name, fleet and plan type, run on separate days and work the same trains at the same times with the same units
coupled, the same activities and the same notes. A note that differs only in a day code (BI20 04+29TO, BI20 04+29WO)
is merged too, its day codes put together. A diagram whose trains are separate versions on each day can be merged
only with those trains, which the sheet names.

Versions that differ in one thing only are listed as nearly the same, with what differs, for the planner to
look at. Edit stamps, Attune's own keys and the bid status are not compared."""
from __future__ import annotations

import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Callable, Dict, FrozenSet, List, Optional, Sequence, Set, Tuple

from rstools import days as daycodes
from rstools.naming import plural

from .engine import TimetableRunError

Log = Callable[[str], None]
Progress = Callable[[float, str], None]

NEAR_MOST = 1                  # a pair differing in up to this many things is 'nearly the same'


class DayMergeError(TimetableRunError):
    pass


@dataclass
class Version:
    """One day version of a train or diagram: what is compared (part -> value) and what the sheet shows."""
    name: str
    plan: str
    days: FrozenSet[int]
    parts: Dict[str, object]
    keys: Tuple[str, ...] = ()              # Attune's train keys (a train: its own; a diagram: those it works)
    origin: str = ""
    dest: str = ""
    time: Optional[int] = None
    fleet: str = ""
    notes: Tuple[str, ...] = ()
    moves: int = 0
    trains: Tuple[str, ...] = ()            # a diagram's trains, in order


@dataclass
class Group:
    kind: str                               # 'Train' or 'Diagram'
    versions: List[Version]
    needs: List[str] = field(default_factory=list)     # trains that must be merged with it (a diagram)

    @property
    def days(self) -> FrozenSet[int]:
        return frozenset().union(*(v.days for v in self.versions))


@dataclass
class Near:
    kind: str
    a: Version
    b: Version
    differs: List[str]


@dataclass
class Found:
    trains: List[Group]
    diagrams: List[Group]
    near: List[Near]
    blocked: List[Near]                     # diagrams the same but for trains that cannot be merged
    names: Dict[str, str] = field(default_factory=dict)     # the XML's place names


@dataclass
class Result:
    path: str
    summary: str
    found: Found


# ---------------------------------------------------------------------------------------------------- day codes
_CODE = re.compile(r"(?<![A-Za-z])((?:Su|Sa|Th|M|T|W|F|S)+)([OX])(?![A-Za-z])")


def code_free(note: str) -> Tuple[str, Tuple[str, ...]]:
    """A note with its day codes taken out (so 'BI20 04+29TO' and 'BI20 04+29WO' read the same), and the codes."""
    codes: List[str] = []

    def take(m: "re.Match[str]") -> str:
        if not daycodes.days_of_code(m.group(0)):
            return m.group(0)
        codes.append(m.group(0))
        return "\x00"
    return _CODE.sub(take, note), tuple(codes)


def merged_notes(versions: Sequence[Version]) -> List[str]:
    """The notes of a merged diagram: each note's day codes put together over its versions ('BI20 04+29TWO')."""
    out = []
    for i, note in enumerate(versions[0].notes):
        bare, _codes = code_free(note)
        slots = [code_free(v.notes[i])[1] for v in versions]
        parts = bare.split("\x00")
        text = parts[0]
        for n, rest in enumerate(parts[1:]):
            days: Set[int] = set()
            for s in slots:
                days |= daycodes.days_of_code(s[n])
            text += daycodes.only_code(days) + rest
        out.append(text)
    return out


def days_text(days) -> str:
    """Days as planners write them: SX (Monday to Friday), MSX (Monday to Friday but Monday), SuX (Monday to
    Saturday), else the days themselves (TWThO, MFO, SuO)."""
    days = set(days)
    weekdays = set(range(5))
    if days == set(range(6)):
        return "SuX"
    if days <= weekdays and days:
        missing = weekdays - days
        if not missing:
            return "SX"
        if len(missing) == 1 and len(days) > 2:
            return daycodes.DAY_LETTERS[missing.pop()] + "SX"
    return daycodes.only_code(days)


def _week(iso: str) -> str:
    try:
        d = date.fromisoformat(iso)
    except ValueError:
        return iso
    return (d - timedelta(days=d.weekday())).isoformat()


# ---------------------------------------------------------------------------------------------------- reading
def read_xml(path: str):
    """(trains: [Version], diagrams: [Version], formation: {train key: ((origin, dest, fleet), ...)}, keys:
    {(TID, days): train key}, names: {TIPLOC: name}) from an Attune XML."""
    from rstools import attune_xml as ax
    from rstools.days import days_of_mask
    raw_trains: List[ax.RawTrain] = []
    diagrams: List[Version] = []
    names: Dict[str, str] = {}
    form: Dict[str, List[Tuple[str, str, str]]] = defaultdict(list)
    for kind, rec in ax.records(path):
        if kind == "train" and isinstance(rec, ax.RawTrain):
            raw_trains.append(rec)
        elif kind == "location" and isinstance(rec, tuple):
            names.setdefault(str(rec[0]), str(rec[1]))
        elif kind == "diagram" and isinstance(rec, ax.RawDiagram):
            for m in rec.moves:
                form[m.key].append((m.origin, m.dest, rec.fleet))
            stops = sorted(((loc, t or 0, tuple(sorted(acts))) for loc, t, acts in rec.stops), key=lambda s: s[:2])
            notes = tuple(rec.notes)
            parts: Dict[str, object] = {
                     "trains worked": tuple((m.train, m.origin, m.dest, m.dep, m.arr) for m in rec.moves),
                     "units coupled": tuple(tuple(m.coupled) for m in rec.moves),
                     "activities": (tuple(sorted(rec.activities.items())), tuple(sorted(stops))),
                     "notes": tuple(code_free(n)[0] for n in notes)}
            first = rec.moves[0] if rec.moves else None
            diagrams.append(Version(rec.key, (rec.type or "L").strip().upper()[:1],
                                    frozenset(days_of_mask(rec.days_mask)), parts,
                                    tuple(m.key for m in rec.moves), first.origin if first else "",
                                    rec.moves[-1].dest if first else "", first.dep if first else None, rec.fleet,
                                    notes, len(rec.moves), tuple(m.train for m in rec.moves)))
    formation = {k: tuple(sorted(v)) for k, v in form.items()}
    trains: List[Version] = []
    keys: Dict[Tuple[str, FrozenSet[int]], str] = {}
    for rec in raw_trains:
        a = rec.attrib
        tid, key = a.get("id", "").strip(), a.get("trainKey", "").strip()
        days = frozenset(days_of_mask(a.get("daysRun", "")))
        keys[(tid, days)] = key
        legs = rec.legs
        tparts: Dict[str, object] = {
                 "times": tuple((leg.get("origin"), leg.get("dest"), leg.get("dep"), leg.get("arr"), leg.get("depPub"),
                                 leg.get("arrPub")) for leg in legs),
                 "platforms": tuple((leg.get("depPlat"), leg.get("arrPlat")) for leg in legs),
                 "stops": tuple((leg.get("depStopType"), leg.get("arrStopType")) for leg in legs),
                 "dates": (_week(a.get("validFrom", "")), _week(a.get("validUntil", ""))),
                 "other details": (a.get("bus"), a.get("provisional")),
                 **({"formation": formation[key]} if key in formation else {})}
        trains.append(Version(tid, ax.plan_type(a), days, tparts, (key,), legs[0].get("origin", "") if legs else "",
                              legs[-1].get("dest", "") if legs else "",
                              ax.secs(legs[0].get("dep")) if legs else None))
    return trains, diagrams, formation, keys, names


# VPT columns (header 01, leg 04) left out of the comparison: the record kind, Attune's keys and version numbers,
# the dates and days (compared by week, and they are what is merged), edit stamps and the bid status.
_HEAD_SKIP = {0, 1, 2, 6, 12, 13, 48, 60, 61, 72, 73, 74, 75, 76, 77, 85}
_HEAD_NAMES = {11: "timing load", 46: "power type", 47: "limiting speed", 34: "train category", 20: "times",
               22: "times", 8: "times", 9: "times", 49: "next working", 35: "service code"}
_LEG_NAMES = {3: "times", 4: "times", 9: "times", 11: "times", 19: "platforms", 20: "activities", 21: "lines",
              22: "allowances",
              23: "allowances", 24: "allowances", 25: "allowances", 26: "stops"}
_LEG_SKIP = {0, 1, 27, 28, 29, 30, 31, 32}


def read_vpt(path: str, formation: Dict[str, tuple], keys: Dict[Tuple[str, FrozenSet[int]], str]) -> List[Version]:
    """The trains of a VPT, each with every detail that matters, and its formation from the XML where it has it."""
    from . import vpt
    from .vpt import days_from_bits
    from .prints import PrintError
    try:
        _top, heads, legs = vpt._records(path)
    except PrintError as exc:
        raise DayMergeError(str(exc)) from None
    out = []
    for h in heads:
        tid = h[1].strip()
        try:
            days = frozenset(days_from_bits(int(h[13] or 0)))
            rows = sorted(legs.get(h[6], []), key=lambda r: int(r[2] or 0))
        except ValueError:
            raise DayMergeError(f"'{os.path.basename(path)}' has a train ({tid}) that could not be read.") from None
        parts: Dict[str, list] = defaultdict(list)
        for j, value in enumerate(h):
            if j not in _HEAD_SKIP:
                parts[_HEAD_NAMES.get(j, "other details")].append((j, value.strip()))
        for n, r in enumerate(rows):
            for j, value in enumerate(r):
                if j not in _LEG_SKIP:
                    parts[_LEG_NAMES.get(j, "other details")].append((n, j, value.strip()))
        parts["dates"] = [_week(vpt._iso(h[2])), _week(vpt._iso(h[12]))]
        key = keys.get((tid, days))
        if key is not None and key in formation:            # (unknown where the XML has no diagram working it)
            parts["formation"] = list(formation[key])
        first = rows[0] if rows else None
        out.append(Version(tid, h[3].strip() or "L", days, {k: tuple(v) for k, v in parts.items()},
                           (key,) if key else (), first[3].strip() if first else "",
                           rows[-1][4].strip() if rows else "",
                           int(first[11] or 0) if first else None))
    return out


# ---------------------------------------------------------------------------------------------------- matching
UNKNOWN_OK = ("formation",)      # a part one version lacks (no diagram in the XML works it) is not a difference


def differs(a: Version, b: Version) -> List[str]:
    names = sorted(set(a.parts) | set(b.parts))
    return [n for n in names if a.parts.get(n) != b.parts.get(n)
            and not (n in UNKNOWN_OK and (n not in a.parts or n not in b.parts))]


def signature(v: Version) -> tuple:
    return tuple(sorted((k, val) for k, val in v.parts.items() if k not in UNKNOWN_OK))


def groups_of(versions: Sequence[Version], kind: str, fleet: bool = False) -> Tuple[List[Group], List[Near]]:
    """The versions that can be merged (same name and plan type, separate days, nothing different), and the pairs on
    separate days that differ in a few things."""
    by: Dict[Tuple[str, str, str], List[Version]] = defaultdict(list)
    for v in versions:
        by[(v.name, v.plan, v.fleet if fleet else "")].append(v)
    groups: List[Group] = []
    near: List[Near] = []
    for _name, vs in sorted(by.items()):
        vs = sorted(vs, key=lambda v: (min(v.days, default=9), sorted(v.days)))
        if len(vs) < 2:
            continue
        same: Dict[tuple, List[Version]] = defaultdict(list)
        for v in vs:
            same[signature(v)].append(v)
        placed: Dict[int, int] = {}
        for g in same.values():
            taken: Set[int] = set()
            pick: List[Version] = []
            for v in g:
                if v.days and not v.days & taken and not any(differs(v, p) for p in pick):
                    taken |= v.days
                    pick.append(v)
            if len(pick) > 1:
                groups.append(Group(kind, pick))
                for v in pick:
                    placed[id(v)] = len(groups)
        for i, a in enumerate(vs):
            for b in vs[i + 1:]:
                if a.days & b.days or (placed.get(id(a)) and placed.get(id(a)) == placed.get(id(b))):
                    continue
                d = differs(a, b)
                if 0 < len(d) <= NEAR_MOST:
                    near.append(Near(kind, a, b, d))
    return groups, near


def find(xml: str = "", vpt: str = "") -> Found:
    """Every train and diagram that could be merged across days, from the XML (diagrams, formations, and the trains
    when there is no VPT) and the VPT (the trains, in full)."""
    trains: List[Version] = []
    diagrams: List[Version] = []
    formation: Dict[str, tuple] = {}
    keys: Dict[Tuple[str, FrozenSet[int]], str] = {}
    names: Dict[str, str] = {}
    if xml:
        trains, diagrams, formation, keys, names = read_xml(xml)
    if vpt:
        trains = read_vpt(vpt, formation, keys)
    tgroups, tnear = groups_of(trains, "Train")
    merged_with: Dict[str, int] = {}
    for n, g in enumerate(tgroups):
        for v in g.versions:
            for k in v.keys:
                merged_with[k] = n
    by_key = {k: v for v in trains for k in v.keys}
    dgroups, dnear = groups_of(diagrams, "Diagram", fleet=True)
    ok: List[Group] = []
    blocked: List[Near] = []
    for g in dgroups:
        first = g.versions[0]
        needs: List[str] = []
        stuck: List[str] = []
        for v in g.versions[1:]:
            for ka, kb, tid in zip(first.keys, v.keys, first.trains):
                if ka == kb:
                    continue
                if ka in merged_with and merged_with[ka] == merged_with.get(kb):
                    needs.append(tid)
                elif ka in by_key and kb in by_key:
                    stuck.append(f"{tid} ({', '.join(differs(by_key[ka], by_key[kb])) or 'days overlap'})")
                else:
                    stuck.append(f"{tid} (separate trains)")
        if stuck:
            why = "its trains differ: " + "; ".join(sorted(set(stuck)))
            blocked.append(Near("Diagram", first, g.versions[1], [why]))
        else:
            g.needs = sorted(set(needs))
            ok.append(g)
    return Found(tgroups, ok, tnear + dnear, blocked, names)


# ---------------------------------------------------------------------------------------------------- the sheet
def _hhmm(sec: Optional[int]) -> str:
    if sec is None:
        return ""
    sec %= 86400
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}"


def _formation(g: Group) -> str:
    """The units working the train (the same on every day), or what could not be checked."""
    known = [v for v in g.versions if "formation" in v.parts]
    if not known:
        return "Not checked (no diagram in the XML works it)"
    units = known[0].parts["formation"]
    fleets = Counter(str(f[2]) for f in units) if isinstance(units, (tuple, list)) else Counter()
    text = ", ".join(f"{n} x {fleet}" if n > 1 else fleet for fleet, n in sorted(fleets.items()))
    missing = [v for v in g.versions if "formation" not in v.parts]
    if missing:
        text += f" (not checked on {', '.join(days_text(v.days) for v in missing)})"
    return text


def _list(versions: Sequence[Version]) -> str:
    return ", ".join(days_text(v.days) for v in versions)


TRAIN_HEADINGS = ("TID", "Plan", "From", "To", "Departs", "Days now", "Merged days", "Versions", "Formation")
DIAGRAM_HEADINGS = ("Diagram", "Fleet", "Plan", "Days now", "Merged days", "Trains worked", "First train",
                    "Last train", "Merge with its trains", "Notes after merging")
NEAR_HEADINGS = ("Kind", "Name", "Plan", "Days", "Other days", "What differs")


def write(found: Found, path: str, names: Dict[str, str]) -> None:
    import openpyxl
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter

    from rstools.fsutil import clean_cell
    from rstools.xlsave import save_workbook

    def place(code: str) -> str:
        return names.get(code, code)

    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    plain, bold = Font(name="Calibri", size=11), Font(name="Calibri", size=11, bold=True)
    wrap = Alignment(wrap_text=True, vertical="top")

    def sheet(title: str, headings, rows, widths):
        ws = wb.create_sheet(title)
        ws.append(list(headings))
        for r in rows:
            ws.append([clean_cell(x) for x in r])
        if not rows:
            ws.append(["None identified"])
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
        ws.freeze_panes = "A2"
        for line in ws.iter_rows(min_row=1, max_row=ws.max_row, max_col=len(headings)):
            for cell in line:
                cell.font = bold if cell.row == 1 else plain
                cell.alignment = wrap
                cell.number_format = "@"

    trains = sorted(found.trains, key=lambda g: (g.versions[0].name, sorted(g.days)))
    sheet("Trains", TRAIN_HEADINGS,
          [[g.versions[0].name, g.versions[0].plan, place(g.versions[0].origin), place(g.versions[0].dest),
            _hhmm(g.versions[0].time), _list(g.versions), days_text(g.days), len(g.versions), _formation(g)]
           for g in trains],
          (10, 6, 26, 26, 9, 22, 13, 9, 30))
    diagrams = sorted(found.diagrams, key=lambda g: (g.versions[0].name, sorted(g.days)))
    sheet("Diagrams", DIAGRAM_HEADINGS,
          [[g.versions[0].name, g.versions[0].fleet, g.versions[0].plan, _list(g.versions), days_text(g.days),
            g.versions[0].moves, f"{g.versions[0].trains[0]} {_hhmm(g.versions[0].time)}" if g.versions[0].trains
            else "", g.versions[0].trains[-1] if g.versions[0].trains else "", ", ".join(g.needs),
            "\n".join(merged_notes(g.versions))] for g in diagrams],
          (10, 9, 6, 22, 13, 9, 16, 11, 30, 40))
    near = sorted(found.near + found.blocked, key=lambda n: (n.kind != "Diagram", n.a.name, sorted(n.a.days)))
    sheet("Nearly the same", NEAR_HEADINGS,
          [[n.kind, n.a.name, n.a.plan, days_text(n.a.days), days_text(n.b.days), "; ".join(n.differs)] for n in near],
          (9, 10, 6, 12, 12, 70))
    save_workbook(wb, path)


def default_stem(xml: str, vpt: str = "") -> str:
    base = os.path.splitext(os.path.basename(xml or vpt))[0]
    return f"{base} – days that could merge"


def read(xml: str = "", vpt: str = "") -> Found:
    """find(), with a plan that cannot be read raised as DayMergeError in plain words."""
    import xml.etree.ElementTree as ET
    if not xml and not vpt:
        raise DayMergeError("Choose the plan's Attune XML (and, for every detail of its trains, its VPT).")
    try:
        return find(xml, vpt)
    except ET.ParseError as exc:
        raise DayMergeError(f"'{os.path.basename(xml)}' could not be read as an Attune XML ({exc}).") from None
    except OSError as exc:
        raise DayMergeError(f"The plan could not be read ({exc}).") from None


def place_names(found: Found) -> Dict[str, str]:
    """TIPLOC -> name: the built-in list, then the XML's own names."""
    names: Dict[str, str] = {}
    try:
        from .base import load_tiplocs
        names = dict(load_tiplocs())
    except OSError:
        pass
    names.update(found.names)
    return names


def summary_of(found: Found, xml: str, vpt: str) -> str:
    """The check's result in a few sentences (the window, the command line and Side by side)."""
    ntv = sum(len(g.versions) for g in found.trains)
    ndv = sum(len(g.versions) for g in found.diagrams)
    parts = " and ".join(([f"{plural(len(found.trains), 'train')} ({plural(ntv, 'version')})"] if found.trains else [])
                         + ([f"{plural(len(found.diagrams), 'diagram')} ({plural(ndv, 'version')})"]
                            if found.diagrams else []))
    if parts:
        summary = (f"Could be merged across days: {parts}, which would leave "
                   f"{ntv - len(found.trains) + ndv - len(found.diagrams):,} fewer in Attune.")
    else:
        summary = "No trains or diagrams could be merged across days."
    if found.near or found.blocked:
        summary += (f" {plural(len(found.near) + len(found.blocked), 'pair')} nearly the same, with what differs, "
                    "on the Nearly the same tab.")
    if not vpt:
        summary += " Without the VPT, trains are compared by times, platforms, stops and formation only."
    elif not xml:
        summary += " Without the XML, formations are not compared."
    return summary


def run(xml: str, vpt: str = "", out_dir: str = "", name: str = "", log: Log = lambda _m: None,
        progress: Progress = lambda _f, _m: None) -> Result:
    """Find the trains and diagrams that could be merged across days and save them as a workbook."""
    from rstools import naming
    from rstools.fsutil import output_folder, save_output, unique_stem
    if not xml and not vpt:
        raise DayMergeError("Choose the plan's Attune XML (and, for every detail of its trains, its VPT).")
    progress(0.1, "Reading the XML..." if xml else "Reading the VPT...")
    found = read(xml, vpt)
    names = place_names(found)
    progress(0.8, "Writing the workbook...")
    folder = output_folder(out_dir)
    stem = unique_stem(folder, naming.clip(naming.output_stem(name) or default_stem(xml, vpt)))
    out = os.path.join(folder, stem + ".xlsx")
    save_output(lambda: write(found, out, names), out, DayMergeError)
    log(f"Saved: {out}")
    return Result(out, summary_of(found, xml, vpt), found)
