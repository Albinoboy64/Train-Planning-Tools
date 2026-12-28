"""Check platform workings (stage 14, the owner's function 5 of the STP macro plan, built in the app first): each
day tab's trains at each platform, from the time they arrive (Due) to the time they leave, for
- **clashes:** two trains in the same platform at the same time, where they are not shown sharing it (one in the
  front part, e.g. 15F, the other behind it in 15) or dividing (the same train in);
- **leaving or arriving past a train:** where two share a platform, the train in the back part leaving while the one
  in the front part (the F part) still stands there, or arriving after it;
- **too long:** the trains in a platform at once longer than the platform (the TPRs' platform lengths, else those of
  the Sectional Appendix the planner has added: rstools.network.platformlengths; the fleet data's unit lengths, else
  20.4 m a car);
- **re-occupation:** a train arriving sooner after the last one left than the TPRs' platform re-occupation margin
  for that platform allows (the largest that applies), else DEFAULT_MARGIN.

A train from a berth stands there from the start of the day (DAY_FROM); a train berthed for the night stays to its
end. A train due after midnight that leaves after DAY_FROM is there to the end of its day and at the start of the
next day's tab, where the file has it (carried_over; 28 Dec 2026, the owner). Times before DAY_FROM are after
midnight. The TPRs and fleet data are those kept in the data folder (Settings > Track maps, Settings > Fleet). The
output is a copy of the workings with each train found marked on its platform
cell, a hover note saying why, and a Platform Checks sheet listing them all."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Callable, Collection, Dict, List, Optional, Sequence, Set, Tuple

from rstools.plainerror import sentence
from rstools import naming
from rstools.clock import CWN_DAY_FROM, cwn_day_minutes, cwn_minutes
from rstools.days import DAY_NAMES
from rstools.fsutil import no_file, output_folder, unique_stem
from rstools.naming import DASH, plural

from .model import Block, SheetModel, parse_workbook
from .workings_berthing import WorkingsError, day_tabs, station_layout

if TYPE_CHECKING:
    from rstools.trackmap.lengths import StationLengths

Log = Callable[[str], None]
DAY_FROM = CWN_DAY_FROM              # the workings' day starts at 03:00: earlier times are after midnight
DAY_TO = DAY_FROM + 24 * 60
DEFAULT_MARGIN = 3.0                 # minutes: the TPRs' route-wide re-occupation with a change of direction
CAR_M = 20.4                         # metres a car, where the fleet data gives no unit length
TPR_NAMES = {"Victoria": "London Victoria", "London Bridge": "London Bridge", "Brighton": "Brighton"}
CLASH, PAST, LONG, MARGIN = "Clash", "Leaves past a train", "Too long", "Re-occupation"
ARRIVES_PAST = "Arrives past a train"
KINDS = (CLASH, PAST, ARRIVES_PAST, LONG, MARGIN)
FILLS = {CLASH: "FFC7CE", PAST: "FFC7CE", ARRIVES_PAST: "FFC7CE", LONG: "FFC7CE", MARGIN: "FFEB9C"}
COUNTED = {CLASH: ("clash", "clashes"), PAST: ("train leaving past another", "trains leaving past another"),
           ARRIVES_PAST: ("train arriving past another", "trains arriving past another"),
           LONG: ("platform too short", "platforms too short"),
           MARGIN: ("arrival inside the re-occupation margin", "arrivals inside the re-occupation margin")}


@dataclass
class Stay:
    """A train in a platform: from `arrive` to `leave` (minutes after midnight of the tab's day)."""
    block: Block
    train: str                       # the train it leaves as (or the train in, for one berthed)
    plat: str                        # as written ('15F')
    base: str                        # the platform ('15')
    front: bool                      # in the front part (F)
    arrive: int
    leave: int
    from_start: bool                 # there from the start of the day
    to_end: bool                     # there to its end (berthed)
    in_id: str
    metres: float
    across: Optional[int] = None     # it stays across 03:00: when it leaves, on the next day's tab's clock
    carried: bool = False            # the day before's train still there at the start of this day (its row is on
    #                                  that day's tab)


@dataclass
class Finding:
    day: int
    plat: str
    time: int
    kind: str
    train: str
    other: str
    detail: str
    row: int                         # the train's first row on its tab


@dataclass
class Checked:
    path: str
    summary: str
    findings: List[Finding] = field(default_factory=list)
    notes: List[str] = field(default_factory=list)
    unchecked: List[str] = field(default_factory=list)      # what could not be checked, in words


def _time(text: str) -> Optional[int]:
    n = cwn_minutes((text or "").strip())
    if n is None:
        return None
    return cwn_day_minutes(n)


def hhmm(n: int) -> str:
    n %= 1440
    return f"{n // 60:02d}:{n % 60:02d}"


def _unit_metres(cls: str, cars: int, metres: Dict[str, float], fleet_cars: Dict[str, int]) -> float:
    """A unit's length: the fleet data's for its class (per car where the fleet's car count differs), else its cars
    at CAR_M."""
    for key in (cls, cls[:3]):
        if metres.get(key):
            per = metres[key] / (fleet_cars.get(key) or cars or 1)
            return per * cars if cars else metres[key]
    return (cars or 4) * CAR_M


def stays(sm: SheetModel, metres: Dict[str, float], fleet_cars: Dict[str, int]) -> List[Stay]:
    """The trains of one day tab in their platforms."""
    out: List[Stay] = []
    for b in sm.blocks:
        plat = (b.raw.get("plat") or "").strip().upper()
        m = re.match(r"^(\d{1,2})([A-Z]*)", plat)
        if not m:
            continue
        units = [u for u in b.units if re.sub(r"[()\s]", "", u.unit or "")]
        from_berth = any((u.frm or "").strip().casefold() == "berth" for u in b.units) or \
            (b.main.get("from") or "") == "berth"
        due, leaves = _time(b.raw.get("inwards", "")), _time(b.raw.get("time", ""))
        if b.is_berth:
            if due is None:
                continue
            arrive, leave = due, DAY_TO
        else:
            if leaves is None:
                continue
            arrive = DAY_FROM if from_berth else due if due is not None else leaves
            leave = max(leaves, arrive)
        # (28 Dec 2026, the owner) due after midnight and leaving after 03:00: there to the end of its day, and at
        # the start of the next day's tab until it leaves (carried_over), where it had no length before
        across = leaves if (not b.is_berth and not from_berth and due is not None and leaves is not None
                            and due >= 24 * 60 and leaves < due) else None
        if across is not None:
            leave = DAY_TO
        length = 0.0
        for u in units:
            cls = re.sub(r"[()\s]", "", u.unit)
            number = re.search(r"\d+", u.cars or "")
            cars = int(number.group(0)) if number else 0
            length += _unit_metres(cls, cars, metres, fleet_cars)
        out.append(Stay(b, (b.raw.get("id") or b.raw.get("in_id") or b.base_id or "").upper(), plat, m.group(1),
                        m.group(2).startswith("F"), arrive, leave, from_berth and not b.is_berth, b.is_berth,
                        (b.main.get("in_id") or "").casefold(), round(length, 1), across))
    return out


def carried_over(before: Sequence[Stay]) -> List[Stay]:
    """The day before's trains still in their platforms at the start of a day: those that stay across 03:00, from
    the start of the day until they leave."""
    from dataclasses import replace
    return [replace(s, arrive=DAY_FROM, leave=s.across, from_start=True, across=None, carried=True)
            for s in before if s.across is not None]


def _platforms_named(words: str) -> Optional[Set[str]]:
    """The platforms a re-occupation row names ('Platforms 10 to 13 and 17 to 18'); None when it names none or
    all of them (the row applies to every platform)."""
    from rstools.trackmap.lengths import reoccupy_words
    low = reoccupy_words(words).casefold()               # (the row's own minutes, '... 17 to 18 5*', are no platform)
    if "all platforms" in low or not re.search(r"\bplatforms?\b", low):
        return None
    tail = re.split(r"\bplatforms?\b", low, maxsplit=1)[1]
    tail = re.split(r"[a-z]{4,}", re.sub(r"\b(?:to|and|or)\b", lambda x: x.group(0)[0].upper(), tail), maxsplit=1)[0]
    got: Set[str] = set()
    for a, b in re.findall(r"(\d{1,2})\s*T\s*(\d{1,2})", tail):
        got |= {str(n) for n in range(int(a), int(b) + 1)}
    got |= set(re.findall(r"\d{1,2}", re.sub(r"\d{1,2}\s*T\s*\d{1,2}", "", tail)))
    return got or None


def margin_for(rows: Sequence[Tuple[str, float]], plat: str, default: float = DEFAULT_MARGIN) -> Tuple[float, str]:
    """A platform's re-occupation margin (minutes) from its station's TPR rows: the largest of the rows that apply
    to it, else `default`. (minutes, the row's words or '')."""
    fit = [(m, w) for w, m in rows if (named := _platforms_named(w)) is None or plat in named]
    if not fit:
        return default, ""
    return max(fit)


class Margins:
    """A station's re-occupation rows, for each of its platforms (the macros are given the same: stpmacro.data_lines).
    The TPRs may give them under a part of the station (Quillby (Western)): that part's rows are for its own
    platforms, so a row for all platforms, or one naming none, is for those the part lists, and a row naming a platform
    is for it unless another part lists it. The station's own rows are for every platform; the largest that applies is
    used (margin_for). A station with no entry of its own and no parts keeps the entry station_of finds."""

    def __init__(self, tpr_name: str, table: Optional[Dict[str, StationLengths]] = None) -> None:
        from rstools.trackmap import lengths as TL
        table = TL.stored() if table is None else table
        self.parts = TL.parts_at(tpr_name, table)
        found = TL.station_of(tpr_name, table)
        self.own = found if found and not any(found is p for p in self.parts) else None
        self.entries = ([self.own] if self.own else []) + self.parts
        self.any = any(st.reoccupy for st in self.entries)

    def unread(self, plats: Optional[Collection[str]] = None) -> List[str]:
        """The TPR headings kept by an app that did not read these rows yet, so their TPR needs adding again; with
        `plats`, not a part of the station that lists only other platforms."""
        return sorted(st.name for st in self.entries if not st.margins_read and (
            plats is None or st is self.own or not st.platforms or any(p in st.platforms for p in plats)))

    def rows(self, plat: str) -> List[Tuple[str, float]]:
        """The rows that may apply to a platform, for margin_for."""
        out = list(self.own.reoccupy) if self.own else []
        holders = [p for p in self.parts if plat in p.platforms]
        for part in self.parts:
            if any(part is h for h in holders):
                out += part.reoccupy
            elif not holders:
                out += [(w, m) for w, m in part.reoccupy if plat in (_platforms_named(w) or ())]
        return out


def unread_margins(names: Sequence[str], used: str, then: str) -> str:
    """What to say where the TPRs were kept without their re-occupation margins."""
    return (f"The TPR figures kept for {naming.join_and(list(names))} were read by an earlier version of the app, "
            f"without re-occupation margins, so {used}. Add the Timetable Planning Rules PDFs they came from again on "
            f"the track map (Maps > Add PDFs...){then}.")


def check_tab(day: int, sm: SheetModel, plat_metres: Dict[str, float], reoccupy: Margins, metres: Dict[str, float],
              fleet_cars: Dict[str, int], default: float = DEFAULT_MARGIN, carried: Sequence[Stay] = ()
              ) -> List[Finding]:
    """One day tab's findings, in time order. `carried`: the day before's trains still there (carried_over); a
    finding about one of them has row 0, as its row is on the day before's tab."""
    found: List[Finding] = []
    by_plat: Dict[str, List[Stay]] = {}
    for s in [*stays(sm, metres, fleet_cars), *carried]:
        by_plat.setdefault(s.base, []).append(s)

    def add(kind: str, s: Stay, other: Optional[Stay], at: int, detail: str) -> None:
        found.append(Finding(day, s.plat, at, kind, s.train, other.train if other else "", detail,
                             0 if s.carried else s.block.start_row))
    for base, group in by_plat.items():
        group.sort(key=lambda s: (s.arrive, s.leave))
        for i, a in enumerate(group):
            for b in group[i + 1:]:
                if b.arrive >= a.leave or b.leave <= a.arrive:
                    continue                         # (b arrives once a has gone, or is gone as a arrives)
                dividing = bool(a.in_id) and a.in_id == b.in_id
                if a.front == b.front and not dividing:
                    add(CLASH, b, a, b.arrive, f"In platform {base} while {a.train} is there ({hhmm(a.arrive)} to "
                        f"{hhmm(a.leave) if not a.to_end else 'the end of the day'}), not shown sharing it.")
                    continue
                if a.front == b.front:
                    continue                         # (a train dividing in one part: its portions leave in turn)
                back, front = (b, a) if a.front else (a, b)
                if front.arrive < back.leave < front.leave and not back.to_end:
                    add(PAST, back, front, back.leave, f"Leaves platform {back.plat} at {hhmm(back.leave)} while "
                        f"{front.train} stands in front of it in {front.plat} until "
                        f"{hhmm(front.leave) if not front.to_end else 'the end of the day'}.")
                if not back.from_start and front.arrive < back.arrive < front.leave:
                    add(ARRIVES_PAST, back, front, back.arrive, f"Arrives in platform {back.plat} at "
                        f"{hhmm(back.arrive)} past {front.train}, already in {front.plat}.")
        long = plat_metres.get(base)
        if long:
            for b in group:
                there = [s for s in group if s.arrive <= b.arrive < s.leave or s is b]
                total = sum(s.metres for s in there)
                if len(there) > 1 and total > long + 0.5:
                    others = [s.train for s in there if s is not b]
                    add(LONG, b, None, b.arrive, f"With {', '.join(others)} the trains in platform {base} are "
                        f"{total:.0f} m long; the platform is {long:.0f} m.")
        margin, words = margin_for(reoccupy.rows(base), base, default)
        for b in group:
            if b.from_start:
                continue
            before = [a for a in group if a is not b and not a.to_end and a.leave <= b.arrive
                      and not (a.in_id and a.in_id == b.in_id)]
            if not before:
                continue
            a = max(before, key=lambda s: s.leave)
            gap = b.arrive - a.leave
            if gap < margin:
                src = "the TPR's re-occupation margin" if words else "the default re-occupation margin"
                add(MARGIN, b, a, b.arrive, f"Arrives in platform {base} {plural(gap, 'minute')} after {a.train} "
                    f"leaves; {src} is {_minutes_text(margin)}.")
    found.sort(key=lambda f: (f.time, f.plat, f.kind))
    return found


def _minutes_text(m: float) -> str:
    whole = int(m)
    return (f"{whole}½ minutes" if m - whole >= 0.5 else plural(whole, "minute"))


def _platforms_text(ps: Set[str]) -> str:
    return ("platform " if len(ps) == 1 else "platforms ") + naming.join_and(sorted(ps, key=lambda p: p.rjust(3)))


def _from_tprs(there: Set[str], headings: Dict[str, str]) -> List[str]:
    """Which of the platforms trains use have the TPRs' lengths, and the headings the TPRs give them under."""
    held = there & set(headings)
    if not held:
        return []
    under = naming.join_and(sorted({headings[p] for p in held}))
    return [f"The lengths of {_platforms_text(held)} are the TPRs' (under {under})."]


def _from_appendix(name: str, there: Set[str], plat_metres: Dict[str, float]) -> List[str]:
    """Give the platforms trains use (`there`) that the TPRs have no length for the Sectional Appendix's, where the
    planner has added one (put in `plat_metres`), and say where they came from and which still have none."""
    from rstools.network import platformlengths
    none = there - set(plat_metres)
    if not none:
        return []
    held = platformlengths.held_for(TPR_NAMES.get(name, name))
    found = {p: held.metres[p] for p in none if p in held.metres}
    plat_metres.update(found)
    said = []
    if found:
        said.append(f"The lengths of {_platforms_text(set(found))} are the Sectional Appendix's "
                    f"({naming.join_and(held.books)}), measured ramp to ramp, as the TPRs kept give none.")
    if none - set(found):
        said.append(f"No length is held for {_platforms_text(none - set(found))}, so trains there were not checked "
                    "against one.")
        if held.unread:
            said.append(f"Add {naming.join_and(held.unread)} again on the track map (Maps > Add Sectional Appendix "
                        "PDFs...) to have the platform lengths read from it.")
    return said


def default_stem(path: str) -> str:
    """The name the checked copy is saved under when none is typed (the window's hint too)."""
    return f"{os.path.splitext(os.path.basename(path))[0] if path else '[workings name]'} (platform checks)"


def run(path: str, out_dir: str = "", name: str = "", log: Log = lambda _m: None,
        margin: Optional[float] = None) -> Checked:
    """Check a platform workings file and save a marked copy with a Platform Checks sheet. `margin`: minutes used
    where the TPRs give no re-occupation margin (blank: DEFAULT_MARGIN)."""
    from openpyxl.styles import PatternFill

    from rstools import made
    from rstools.fsutil import save_output
    from rstools.statspack.fleet import FleetTable
    from rstools.timetable.xlstyle import add_sheet, hover_note
    from rstools.trackmap import lengths as TL
    from rstools.xlsave import save_workbook

    from .loader import LoadError, load_any
    if not path or not os.path.isfile(path):
        raise WorkingsError(no_file(path))
    log(f"Reading {os.path.basename(path)}")
    try:
        wb = load_any(path)
    except (LoadError, OSError) as exc:
        raise WorkingsError(sentence(exc))
    try:
        model = parse_workbook(wb)
    except Exception as exc:                   # an unexpected layout: a message, not a traceback
        from .model import logged
        raise WorkingsError(f"{os.path.basename(path)} could not be read as platform workings."
                            + logged(f"Reading {path} failed", exc))
    tabs = day_tabs(model)
    if not tabs:
        raise WorkingsError("No platform workings day tabs (MO, TO, WO, ThO, FO, SO, SuO) were found in "
                            f"{os.path.basename(path)}.")
    first = next(iter(tabs.values()))
    lay = station_layout(str(wb[first.title]["A1"].value or ""))
    log(f"Station: {lay.name}")
    notes: List[str] = []
    unchecked: List[str] = []
    tpr_name = TPR_NAMES.get(lay.name, lay.name)
    plat_metres, headings = TL.platforms_at(tpr_name)      # (the macros are given the same: stpmacro.data_lines)
    reoccupy = Margins(tpr_name)
    fleet = FleetTable.load().rows
    metres = {r.cls: float(r.length) for r in fleet if r.length}
    fleet_cars = {r.cls: int(r.cars) for r in fleet if r.cars}
    there = {s.base for sm in tabs.values() for s in stays(sm, metres, fleet_cars)}
    lengths_said = _from_tprs(there, headings) + _from_appendix(lay.name, there, plat_metres)
    notes += [f"Note: {said}" for said in lengths_said if plat_metres or not said.startswith("No length")]
    if not plat_metres:
        notes.append(f"Note: no platform lengths are kept for {lay.name}, so lengths were not checked. Add the "
                     "route's Timetable Planning Rules on the track map (Maps > Add PDFs...).")
        unchecked.append(f"Train lengths were not checked: no platform lengths are kept for {lay.name}.")
    default = DEFAULT_MARGIN if margin is None else margin
    unread = reoccupy.unread(there)
    if unread:
        unchecked.append(unread_margins(unread, f"{_minutes_text(default)} was used there",
                                        ", then run this check again"))
        notes.append(f"Note: {unchecked[-1]}")
    elif not reoccupy.any:
        notes.append(f"Note: the TPRs kept give no platform re-occupation margin for {lay.name}, so "
                     f"{_minutes_text(default)} was used.")
    findings: List[Finding] = []
    if not there:
        unchecked.insert(0, "Nothing was checked: no train on the day tabs has a platform and times.")
    for day, sm in sorted(tabs.items()):
        before = tabs.get((day - 1) % 7)
        still = carried_over(stays(before, metres, fleet_cars)) if before is not None and before is not sm else []
        findings += check_tab(day, sm, plat_metres, reoccupy, metres, fleet_cars, default, still)
    for n in notes:
        log(n)
    by_cell: Dict[Tuple[str, int], List[Finding]] = {}
    for f in findings:
        if f.row:                                  # (0: a train of the day before's tab, listed only)
            by_cell.setdefault((tabs[f.day].title, f.row), []).append(f)
    for (title, row), got in by_cell.items():
        sm = next(s for s in tabs.values() if s.title == title)
        cell = wb[title].cell(row, sm.cols["plat"])
        cell.fill = PatternFill("solid", fgColor=FILLS[got[0].kind])
        cell.comment = hover_note("\n".join(f"{f.kind}: {f.detail}" for f in got))
    rows = [[DAY_NAMES[f.day], f.plat, hhmm(f.time), f.kind, f.train, f.other, f.detail] for f in findings]
    add_sheet(wb, "Platform Checks", ["Day", "Platform", "Time", "Check", "Train", "Other train", "Details"],
              rows or [["None identified", "", "", "", "", "", ""]], [12, 10, 8, 20, 10, 12, 90],
              fills={i: FILLS[f.kind] for i, f in enumerate(findings)},
              heading=f"{lay.name} platform workings {DASH} platform checks",
              note="Clashes, trains leaving or arriving past another, trains too long for the platform and arrivals "
                   "inside the platform re-occupation margin. Each train is marked on its platform cell, with a "
                   "note saying why." + "".join(f" {said}" for said in lengths_said))
    made.to_note(wb.worksheets[-1])
    folder = output_folder(out_dir)
    stem = unique_stem(folder, naming.clip(naming.output_stem(name) or default_stem(path)))
    out = os.path.join(folder, stem + ".xlsx")
    save_output(lambda: save_workbook(wb, out, trim="data", fit=False), out, WorkingsError)
    counts = {k: sum(1 for f in findings if f.kind == k) for k in KINDS}
    parts = [plural(n, *COUNTED[k]) for k, n in counts.items() if n]
    summary = (f"Checked {plural(len(tabs), 'day tab')} of the {lay.name} workings: "
               + (", ".join(parts) if parts else "nothing found") + ".")
    log(f"Saved: {out}")
    return Checked(out, summary, findings, notes, unchecked)
