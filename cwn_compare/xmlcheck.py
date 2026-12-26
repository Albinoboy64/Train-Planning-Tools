"""A CWN checked against the Attune XML it should agree with (features plan phase 7; `cwn-check` on the command line):
the CWN is made again from the XML (periods.XmlWeeks, fromxml), with the CWN's own place names, tabs and route lines,
and the two are compared (compare.compare_models), day by day.

The rules, so that a difference listed is one in the plan and not one in how the CWN was made:

- Only the days both have, and only those the XML gives most trains their units on: without them every unit would
  differ.
- The part of a date-split XML is the one the CWN's cover or its trains say, as combining periods finds it.
- What the XML does not hold is left out: the AM column, the letters TRENT adds to diagram numbers, the DAYS codes (days
  are compared one by one), the '(via ...)' of FROM and DESTINATION, and the notes other than what a unit needs (CET
  REQUIRED...). Without a VPT, LOC too: reversals are not known.
- A train only the XML has is left out, and counted, when it has no unit diagram or its units are of a type the CWN
  has none of: another operator's.
- The names, tabs and route lines are learned from the CWN itself, so none of them can be a difference."""
from __future__ import annotations

import datetime
import os
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field, replace
from typing import Any, Callable, Dict, Iterable, List, Optional, Set, Tuple

from .compare import DIAGRAM, Change, compare_models, match_blocks, tab_order
from .fromxml import AT_DEPOTS, REQUIRED, VIA
from .model import Block, CWNModel

Log = Callable[[str], None]
Progress = Callable[[float, str], None]
TITLE = "CWN checked against the Attune XML"
BERTHS = " (berths)"
NEEDS = frozenset(f"{a} REQUIRED".casefold() for a in REQUIRED)
AT_BERTHS = frozenset(f"{a} REQUIRED".casefold() for a in AT_DEPOTS)      # (under a train TRENT mostly leaves them out)
# the kinds of difference, in the order they are counted
NOT_IN_XML, NOT_IN_CWN, NOT_HERE_XML, NOT_HERE_CWN = ("Train not in the XML", "Train not in the CWN",
                                                      "Not at this location in the XML",
                                                      "Not at this location in the CWN")
KIND = {"TIME": "Time", "PLATFORM": "Platform", "LOCATION": "Destination, origin or stop", "STOCK": "Unit type",
        DIAGRAM: "Unit diagram", "FORMATION": "Inward working", "BERTHING": "Berth or next working",
        "NOTES": "CET, wash and other needs"}
NO_UNITS = "No unit diagram in the XML"
TIMES = ("time", "dep", "inwards")
# what is still compared of a train whose units the XML does not give, and what of that comes from its units
RUN_KINDS, OF_UNITS = ("TIME", "PLATFORM", "LOCATION"), ("dep", "from", "inwards", "loc")
KINDS = (NOT_IN_XML, NOT_IN_CWN, NOT_HERE_XML, NOT_HERE_CWN, *KIND.values(), NO_UNITS)


def _bare(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(VIA.pattern, "", text or "", flags=re.I)).strip()


def _comparable(b: Block, loc: bool) -> Block:
    """A block with only what the XML can be held against. A time past midnight is the same with TRENT's '+1' or
    without: the XML gives a train that starts then to the next day."""
    def tidy(d: Dict[str, str]) -> Dict[str, str]:
        left = {k: v for k, v in d.items() if k not in ("am", "days") and (loc or k != "loc")}
        left |= {k: _bare(left[k]) for k in ("dest", "from") if k in left}
        return left

    def same_day(d: Dict[str, str]) -> Dict[str, str]:
        return d | {k: d[k].removesuffix("+1") for k in TIMES if k in d}
    notes = [n for n in b.notes if n[1] in NEEDS and (b.is_berth or n[1] not in AT_BERTHS)]
    units = [replace(u, am="", frm=_bare(u.frm), portion=_bare(u.portion), dep=u.dep.removesuffix("+1"),
                     inwards=u.inwards.removesuffix("+1"), raw=tidy(u.raw)) for u in b.units]
    return replace(b, main=same_day(tidy(b.main)), raw=tidy(b.raw), units=units, notes=notes)


def _on_day(model: CWNModel, day: int, cover: Set[int], loc: bool) -> CWNModel:
    from .days import filter_model
    got = filter_model(model, [day], cover)
    for sm in got.sheets.values():
        sm.blocks = [_comparable(b, loc) for b in sm.blocks]
    return got


def _has_unit(b: Block) -> bool:
    return any(u.unit for u in b.units)


def _types(b: Block) -> Set[str]:
    """The classes of a train's units ('377' of '377/4' or '(377/4')."""
    return {m.group() for u in b.units if (m := re.search(r"\d{3}", u.unit))}


def days_with_units(cwn: CWNModel, made: CWNModel, cover: Set[int]) -> Tuple[Set[int], Set[int]]:
    """(the days the XML gives most of the CWN's trains their units on, those it has trains on but not their units)."""
    from .days import block_days
    has: Dict[int, Set[str]] = defaultdict(set)
    runs: Dict[int, Set[str]] = defaultdict(set)
    for sm in made.sheets.values():
        for b in sm.blocks:
            for d in block_days(b.days, cover):
                runs[d].add(b.base_id)
                if _has_unit(b):
                    has[d].add(b.base_id)
    want: Dict[int, Set[str]] = defaultdict(set)
    for sm in cwn.sheets.values():
        for b in sm.blocks:
            if _has_unit(b):
                for d in block_days(b.days, cover):
                    want[d].add(b.base_id)
    good = {d for d in runs if 2 * len(want[d] & has[d]) >= max(1, len(want[d] & runs[d]))}
    return good, set(runs) - good


class CwnCheckError(Exception):
    """A plain-words reason the check could not be made."""


@dataclass
class Entry:
    """One train at one location: as the CWN has it, as the XML would, and the differences, on the days alike."""
    tab: str                        # the location tab's name
    key: str
    cols: List[str]                 # the tab's columns that are compared
    xml: Optional[Block]
    cwn: Optional[Block]
    changes: List[Change]
    days: Set[int]
    no_units: bool = False          # the XML has no unit diagram for it, so its units were not compared


@dataclass
class Compared:
    entries: List[Entry] = field(default_factory=list)
    others: Set[str] = field(default_factory=set)       # another operator's trains, or with no units, left out


def compare(cwn: CWNModel, made: CWNModel, days: Iterable[int], cover: Set[int], built: Set[int], loc: bool = True,
            progress: Callable[[float], None] = lambda f: None) -> Compared:
    """The CWN (which covers `cover`) train by train against the one made from the XML (`built`), on each of `days`;
    days alike are one entry. `loc`: whether S, C and P are compared."""
    out = Compared()
    types = {t for sm in cwn.sheets.values() for b in sm.blocks for t in _types(b)}
    found: Dict[Tuple[Any, ...], Entry] = {}
    days = sorted(days)
    for n, day in enumerate(days):
        progress(n / len(days))
        a, b = _on_day(made, day, built, loc), _on_day(cwn, day, cover, loc)
        by: Dict[Tuple[str, str, bool], List[Change]] = defaultdict(list)
        for c in compare_models(a, b, loose=True, cover_old={day}, cover_new={day}, diagrams=True):
            by[(c.sheet, c.block_key, c.kind == "remove_block")].append(c)
        for key in [*b.sheets, *(k for k in a.sheets if k not in b.sheets)]:
            sa, sb = a.sheets.get(key), b.sheets.get(key)
            pairs, gone, new = match_blocks(sa.blocks if sa else [], sb.blocks if sb else [], {day}, {day})
            sheet = sb or sa
            assert sheet is not None                    # (the tab of one or the other)
            cols = [f for f in sheet.cols if f not in ("am", "days") and (loc or f != "loc")]
            for o, w in [*((o, w) for o, w, _mode in pairs), *((o, None) for o in gone), *((None, w) for w in new)]:
                blk = w or o
                assert blk is not None
                changes = by.get((key, blk.key, w is None), [])
                if w is None and o is not None and changes[0].category == "CANCELLED" and (
                        not _has_unit(o) or (_types(o) and not _types(o) & types)):
                    out.others.add(o.base_id.upper())
                    continue
                bare = bool(o and w and _has_unit(w) and not _has_unit(o))
                if bare:
                    changes = [c for c in changes if c.category in RUN_KINDS and c.field not in OF_UNITS]
                same = (key, _look(o), _look(w), tuple((c.category, c.field, c.old, c.new) for c in changes))
                entry = found.setdefault(same, Entry(sheet.title.strip(), f"{key}|{blk.key}|{day}", cols, o, w, changes,
                                                     set(), bare))
                entry.days.add(day)
    out.entries = sorted(found.values(), key=lambda e: (tab_order(e.tab), _minutes(e), _id(e)))
    return out


def _look(b: Optional[Block]) -> Optional[Tuple[Any, ...]]:
    return None if b is None else (b.base_id, *b.raw.values(), *(v for u in b.units for v in u.raw.values()),
                                   *(t for _r, t, _d in b.notes), *(d for _r, _k, d in b.nw))


def _minutes(e: Entry) -> int:
    blk = e.cwn or e.xml
    return blk.sort_time if blk is not None and blk.sort_time is not None else 9999


def _id(e: Entry) -> str:
    """The train's ID, for the order of trains at the same time (its rows then stay in the CWN's order)."""
    blk = e.cwn or e.xml
    return blk.base_id.upper() if blk is not None else ""


@dataclass
class Difference:
    tab: str
    train: str
    at: str                     # the train's time there
    days: Set[int]
    what: str                   # its kind (KINDS)
    field: str                  # the column ('' for the whole train)
    cwn: str
    xml: str


def _where(b: Block) -> str:
    return " ".join(x for x in (b.raw.get("time") or b.raw.get("inwards"), b.raw.get("dest")) if x)


def differences(entries: Iterable[Entry]) -> List[Difference]:
    """Each entry's differences, one a row."""
    from .model import FIELD_LABELS
    out: List[Difference] = []
    for e in entries:
        blk = e.cwn or e.xml
        assert blk is not None
        at = blk.raw.get("time") or blk.raw.get("inwards") or ""
        train = (blk.raw.get("in_id") if blk.is_berth else blk.raw.get("id")) or blk.base_id
        start = (e.tab, train.upper() + (BERTHS if blk.is_berth else ""), at, e.days)
        if e.xml is None:
            out.append(Difference(*start, NOT_IN_XML if e.changes[0].category == "NEW" else NOT_HERE_XML, "",
                                  _where(blk), ""))
        elif e.cwn is None:
            out.append(Difference(*start, NOT_IN_CWN if e.changes[0].category == "CANCELLED" else NOT_HERE_CWN, "",
                                  "", _where(blk)))
        else:
            if e.no_units:
                units = ", ".join(u.raw.get("unit", "") for u in e.cwn.units)
                out.append(Difference(*start, NO_UNITS, FIELD_LABELS["unit"], units, ""))
            out += [Difference(*start, KIND[c.category], FIELD_LABELS.get(c.field, c.field), c.new, c.old)
                    for c in e.changes]
    return out


# --------------------------------------------------------------------------- #
# A run
# --------------------------------------------------------------------------- #
@dataclass
class Check:
    entries: List[Entry]
    found: List[Difference]
    trains: int                     # the CWN's trains compared
    notes: List[str]                # what was compared and what was not
    warnings: List[str]


def survey(cwn_path: str, xml_path: str, vpt_path: str = "", log: Log = lambda m: None,
           progress: Progress = lambda f, m: None) -> Check:
    """Check the CWN against the Attune XML (`vpt_path`: its VPT, for where trains reverse)."""
    from rstools.berthing.engine import shown_parts
    from rstools.datesplit import Span
    from rstools.days import weekdays_text
    from rstools.fsutil import no_file
    from rstools.naming import agree, plural

    from .meta import is_comparison_output
    from .periods import PartNotKnown, PeriodsError, XmlWeeks, cover_dates, monday_in, read_period, read_plan
    for p in (cwn_path, xml_path, vpt_path):
        if p and not os.path.isfile(p):
            raise CwnCheckError(no_file(p))
    if is_comparison_output(cwn_path, quiet=True):
        raise CwnCheckError(f"'{os.path.basename(cwn_path)}' is a comparison CWN made by this app. "
                            "Choose the CWN itself.")
    progress(0.05, "Reading the CWN...")
    log(f"Reading {os.path.basename(cwn_path)}")
    try:
        base = read_period(cwn_path, formats=False)
        if any(sm.footer for sm in base.model.sheets.values()):
            raise CwnCheckError("These are platform workings: choose a CWN.")
        progress(0.2, "Reading the timetable...")
        log(f"Reading {os.path.basename(xml_path)}")
        xml, acts = read_plan(xml_path, vpt_path)
        try:
            whole = Span(datetime.date.fromisoformat(xml.start), datetime.date.fromisoformat(xml.end))
        except ValueError:
            raise CwnCheckError("The Attune XML does not give the dates it runs from and to, so the CWN cannot be "
                                "checked against it. Export it from Attune again.") from None
        spans, _hidden = shown_parts([xml])
        weeks = XmlWeeks(base, xml_path, xml, acts, spans if len(spans) > 1 else [whole], log, progress)
        part = weeks.part(lambda m: None) if len(spans) > 1 else whole
        made = weeks.week(part).model
    except PartNotKnown:
        raise CwnCheckError("It cannot be told which part of the Attune XML the CWN is for, from its cover or its "
                            f"trains ({' or '.join(s.dates() for s in spans)}). Put the dates of its part on its "
                            "cover, on the row under its name, and check it again.") from None
    except PeriodsError as exc:
        raise CwnCheckError(str(exc)) from exc
    good, without = days_with_units(base.model, made, base.cover)
    if not good:
        raise CwnCheckError("The Attune XML has no trains on the CWN's days." if not without else
                         f"The Attune XML has no unit diagrams for most trains on the CWN's days "
                         f"({weekdays_text(base.cover)}), so its units cannot be checked. Export the XML with its unit "
                         "diagrams.")
    progress(0.65, "Comparing the CWN with the XML...")
    got = compare(base.model, made, good, base.cover, base.cover, bool(vpt_path),
                  lambda f: progress(0.65 + 0.25 * f, "Comparing the CWN with the XML..."))
    warnings: List[str] = []
    dates = cover_dates(base)
    if dates is not None and (dates.end < whole.start or dates.start > whole.end):
        warnings.append(f"The CWN's cover says {dates.dates()}, outside the XML's dates ({whole.dates()}): check they "
                        "are for the same timetable.")
    if without:
        warnings.append(f"Not checked on {weekdays_text(without)}: the XML has no unit diagrams for most trains then.")
    if missing := set(base.cover) - good - without:
        warnings.append(f"Not checked on {weekdays_text(missing)}: the XML has no trains then.")
    trains = len({e.cwn.base_id.upper() for e in got.entries if e.cwn is not None})
    monday = monday_in(part)
    notes = [f"Compared on {weekdays_text(good)}, with the week of {monday:%d/%m/%Y} of the XML"
             + (f" (its part {part.dates()})." if len(spans) > 1 else "."), *NOT_COMPARED]
    if not vpt_path:
        notes.append("LOC (S, C or P) was not compared: without a VPT, where trains reverse is not known.")
    if got.others:
        notes.append(f"{plural(len(got.others), 'train')} only the XML has {agree(len(got.others), "was", "were")} "
                     "left out, with no unit diagram or with units of a type the CWN has none of (another operator's).")
    return Check(got.entries, differences(got.entries), trains, notes, warnings)


NOT_COMPARED = (
    "The AM column, the letters TRENT adds to some diagram numbers (19A) and the route in brackets, (via ...), were "
    "not compared: the XML does not hold them.",
    "Of the notes, only CET, WASH and FUEL REQUIRED were compared, and ATTACH and DETACH REQUIRED at berths. Notes "
    "typed in TRENT were not.",
    "Days are compared one by one, so a train the CWN has on two rows and the XML on one is not a difference.",
    "A change made in the XML after the CWN was printed shows here as a difference: use the XML of the same proof.")
DIFF_HEAD = ["Location", "Train", "Time there", "Days", "Difference", "Column", "The CWN has", "The XML has"]
TRAIN_HEAD = ["Train", "Days", "Differences", "What differs", "Locations"]


def by_train(found: Iterable[Difference]) -> List[List[Any]]:
    """A row for each train with a difference: its days, how many, their kinds and where."""
    from rstools.days import weekdays_text
    from rstools.naming import natural_key
    each: Dict[str, List[Difference]] = defaultdict(list)
    for d in found:
        each[d.train.removesuffix(BERTHS)].append(d)
    rows: List[List[Any]] = []
    for train in sorted(each, key=natural_key):
        mine = each[train]
        kinds = [k for k in KINDS if any(d.what == k for d in mine)]
        rows.append([train, weekdays_text(set().union(*(d.days for d in mine))), len(mine), ", ".join(kinds),
                     ", ".join(dict.fromkeys(d.tab for d in mine))])
    return rows


def summary(res: Check) -> str:
    from rstools.naming import plural
    checked = f"{plural(res.trains, 'train')} checked"
    if not res.found:
        return f"No differences: {checked}."
    trains = len({d.train.removesuffix(BERTHS) for d in res.found})
    return f"{plural(len(res.found), 'difference')} on {plural(trains, 'train')}: {checked}."


def default_stem(cwn_path: str) -> str:
    return f"{os.path.splitext(os.path.basename(cwn_path))[0]} – checked against the XML"


def run(cwn_path: str, xml_path: str, vpt_path: str = "", out_dir: str = "", name: str = "",
        log: Log = lambda m: None, progress: Progress = lambda f, m: None) -> Tuple[str, str, Check]:
    """Check the CWN and save the workbook (a new file, never over another): (its path, the summary, the check)."""
    from rstools import summarysheet
    from rstools.days import weekdays_text
    from rstools.fsutil import clean_cell, output_folder, unique_stem
    from rstools.naming import output_stem
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    res = survey(cwn_path, xml_path, vpt_path, log, progress)
    for w in res.warnings:
        log(f"Warning: {w}")
    progress(0.92, "Writing the workbook...")
    wb = new_workbook()

    def tab(title: str, head: List[str], rows: List[List[Any]], widths: List[float], note: str) -> None:
        body = [[clean_cell(c) for c in r] for r in rows] or [["None identified"] + [""] * (len(head) - 1)]
        add_sheet(wb, title, head, body, widths, heading=title, note=note)
    tab("By Train", TRAIN_HEAD, by_train(res.found), [10, 14, 12, 60, 60],
        "Each train the CWN and the XML differ on. One retiming shows at every location the train is on.")
    tab("Differences", DIFF_HEAD,
        [[d.tab, d.train, d.at, weekdays_text(d.days), d.what, d.field, d.cwn, d.xml] for d in res.found],
        [18, 18, 11, 14, 30, 22, 34, 34], "In the order of the CWN's tabs, then by time.")
    add_sheet(wb, "Notes", ["Note"], [[clean_cell(n)] for n in [*res.warnings, *res.notes]], [120], heading="Notes")
    text = summary(res)
    counts = Counter(d.what for d in res.found)
    summarysheet.add(wb, "What was checked", [
        f"CWN: {os.path.basename(cwn_path)}.",
        f"Timetable: {os.path.basename(xml_path)}" + (f" and {os.path.basename(vpt_path)}." if vpt_path else "."),
        res.notes[0], *res.warnings, f"Found: {text[:1].lower()}{text[1:]}" if not res.found else f"Found: {text}",
        *(f"{k}: {counts[k]:,}" for k in KINDS if counts[k])])
    folder = output_folder(out_dir)
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, unique_stem(folder, output_stem(name) or default_stem(cwn_path), (".xlsx",)) + ".xlsx")
    save(wb, path, TITLE)
    log(f"Saved: {path}")
    progress(1.0, "Done")
    return path, text, res
