"""One run of the associations check, for the window, Side by side and the command line: the base tracker and a
timetable's Attune XML and VPT in, the next tracker out (see rstools.associations.check)."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Tuple

from rstools import made
from rstools.clock import clock
from rstools.days import dmy
from rstools.naming import plural

from . import check, tracker
from .find import AssociationsError, find
from .names import default_stem  # (named here too, as before)

Log = Callable[[str], None]
Progress = Callable[[float, str], None]


@dataclass
class Result:
    path: str
    summary: str
    changes: List[check.Change] = field(default_factory=list)
    entries: List[check.Entry] = field(default_factory=list)
    rsid: List[check.Issue] = field(default_factory=list)
    dwells: List[Tuple[check.Entry, int]] = field(default_factory=list)
    cross_check: List[str] = field(default_factory=list)
    tracker_issues: List[str] = field(default_factory=list)
    look: str = ""                          # that there was nothing to check ('' : there was)

    @property
    def issues(self) -> int:
        """How many things it found to look at."""
        return len(self.rsid) + len(self.dwells) + len(self.cross_check) + len(self.tracker_issues)


def analyse(base: str, xml: str, vpt: str, log: Log = lambda _m: None, progress: Progress = lambda _f, _m: None):
    """Everything the run finds, without writing: (tracker, entries, changes, matched, rsid issues, dwells, found)."""
    from rstools.timetable import vpt as vpt_mod
    from rstools.timetable.prints import PrintError
    for p in (base, xml, vpt):
        if not p or not os.path.isfile(p):
            from rstools.fsutil import no_file
            raise AssociationsError(no_file(p))
    progress(0.05, "Reading the base tracker...")
    try:
        trk = tracker.read(base)
    except tracker.TrackerError as exc:
        raise AssociationsError(str(exc))
    log(f"Read the base tracker {os.path.basename(base)}: {plural(sum(b.live for b in trk.assocs), 'association')}")
    progress(0.25, "Reading the Attune XML...")
    got = find(xml, log)
    progress(0.5, "Reading the VPT...")
    try:
        hdrs = vpt_mod.headers(vpt)
        vdates = vpt_mod.dates(vpt)
    except PrintError as exc:
        raise AssociationsError(str(exc))
    if got.dates[0] and vdates[0] and not (got.dates[0] <= vdates[1] and vdates[0] <= got.dates[1]):
        raise AssociationsError(f"The XML ({_span(got.dates)}) and the VPT ({_span(vdates)}) are from "
                                "different timetables. Export both from the same plan.")
    log(f"Read {plural(len(hdrs), 'train')} from {os.path.basename(vpt)}")
    progress(0.65, "Checking the associations...")
    ents = check.entries(got.assocs, hdrs)
    changes, matched = check.compare(ents, trk)
    rsid = check.rsid_issues(ents, hdrs, matched, trk.station_digits)
    dwells = [(e, n) for e in ents if (n := check.dwell_needed(e))]
    return trk, ents, changes, matched, rsid, dwells, got


def _span(dates: Tuple[str, str]) -> str:
    """'13/12/2026 to 15/05/2027' for a plan's first and last dates."""
    return f"{dmy(dates[0])} to {dmy(dates[1])}"


def run(base: str, xml: str, vpt: str, out_dir: str = "", name: str = "", log: Log = lambda _m: None,
        progress: Progress = lambda _f, _m: None) -> Result:
    """Check a timetable's associations, RSIDs and split dwells against the base tracker and save the next
    tracker (the base's layout, with what changed and every issue flagged, and the lists at the front)."""
    from rstools import naming
    from rstools.fsutil import output_folder, save_output, unique_stem
    trk, ents, changes, matched, rsid, dwells, got = analyse(base, xml, vpt, log, progress)
    timetable = _span(got.dates) if got.dates[0] else os.path.basename(xml)
    rows = _rows(trk, ents, changes, matched, rsid, dwells, timetable)
    tabs = _lists(changes, rsid, dwells, got.cross_check, trk.issues, trk)
    folder = output_folder(out_dir)
    stem = unique_stem(folder, naming.clip(naming.output_stem(name) or default_stem(xml)))
    out = os.path.join(folder, stem + ".xlsx")
    counts = {k: sum(c.kind == k for c in changes) for k in ("New", "Removed", "Changed", "Renumbered", "Back",
                                                              "Timing")}
    found = naming.nonzero([(counts["New"], "new"), (counts["Removed"], "removed"), (counts["Changed"], "changed"),
                            (counts["Renumbered"], "renumbered"), (counts["Back"], "back from the Removed tab"),
                            (counts["Timing"], "with timing changes only")], "no changes")
    notes = naming.nonzero([(len(rsid), lambda n: "RSID issue" + "s" * (n != 1)),
                            (len(dwells), lambda n: "short dwell" + "s" * (n != 1)),
                            (len(got.cross_check), lambda n: "cross-check note" + "s" * (n != 1)),
                            (len(trk.issues), lambda n: "tracker issue" + "s" * (n != 1))])
    summary = (f"{plural(len({(e.a.kind, e.a.tiploc, e.a.through, e.a.portion) for e in ents}), 'association')} in "
               f"the timetable: {found}" + (f"; {notes}" if notes else "") + ".")      # zeros left out (C15)
    if trk.has_checks:
        fresh = sum(bool(o.new_items()) for o in rows if not o.archived)
        listed = sum(1 for _t, h, body in tabs if h and h[-1] == tracker.NEW_HEAD for line in body if line[-1])
        summary += (f" New since the base: notes on {plural(fresh, 'tracker row')} and {plural(listed, 'list row')}"
                    " (in bold red).")
    about = [f"Base tracker: {os.path.basename(base)}.",
             f"Timetable: {os.path.basename(xml)} ({timetable}) and its VPT {os.path.basename(vpt)}.",
             "Found: " + summary, made.line()]
    progress(0.85, "Saving the tracker...")
    save_output(lambda: tracker.write(base, rows, [(tracker.SUMMARY, [tracker.SUMMARY_HEAD], [[a] for a in about])]
                                      + tabs, out), out, AssociationsError)
    log(f"Saved: {out}")
    look = "" if ents else "Nothing was checked: the timetable has no associations."
    if look:
        log("Warning: " + look)
    return Result(out, summary, changes, ents, rsid, dwells, got.cross_check, trk.issues, look)


def _rows(trk: tracker.Tracker, ents: List[check.Entry], changes: List[check.Change], matched,
          rsid: List[check.Issue], dwells, timetable: str) -> List[tracker.OutRow]:
    flags: Dict[int, List[str]] = {}
    style: Dict[int, str] = {}
    for c in changes:
        if c.entry is not None:
            text = c.text
            if c.kind == "Timing":              # a new start time is shown in the time column ('Time was ...')
                text = "; ".join(t for t in c.text.split("; ") if " starts " not in t)
                if not text:
                    continue
            flags.setdefault(id(c.entry), []).append(c.kind + (f": {text}" if text else ""))
            if c.kind in ("New", "Back"):
                style[id(c.entry)] = "new"
            elif c.kind in ("Changed", "Renumbered") and style.get(id(c.entry)) != "new":
                style[id(c.entry)] = "changed"
    bad: Dict[int, List[str]] = {}
    for i in rsid:
        if i.entry is not None:
            bad.setdefault(id(i.entry), []).append(f"RSID: {i.text.split(': ', 1)[-1]}")
    need = {id(e): n for e, n in dwells}
    used_rows = set()

    def was(r: Optional[tracker.Row]) -> Optional[str]:
        # the base row's check, to show which notes are new; a hand-made base has none to compare with
        return (r.check if r is not None else "") if trk.has_checks else None
    out: List[tracker.OutRow] = []
    for e in ents:
        a, b = e.a, matched.get(id(e))
        rs = (e.ph.rsid if e.ph else "") or (e.th.rsid if e.th else "") or (b.part.digits if b else "")
        f = list(flags.get(id(e), [])) + bad.get(id(e), [])
        if id(e) in need:
            f.append(f"Short dwell: {a.portion[:4]} needs a {need[id(e)] / 60:g} min dwell at {e.loc} (TPS "
                     "gives 1)")
        extra = check.extra_of(e, timetable)
        main = tracker.OutRow(e.tab, rs, "1", a.through[:4], "X", _start(e.th, b.main.time if b and b.main else ""),
                              e.th.origin_crs if e.th else (b.main.frm if b and b.main else ""),
                              e.th.dest_crs if e.th else (b.main.to if b and b.main else ""), e.loc, e.days_text,
                              "MAIN", b.main.note if b and b.main else "", True, [], style.get(id(e), ""),
                              id(e) in bad, False, extra)
        part = tracker.OutRow(e.tab, rs, "2", a.portion[:4], a.through[:4], _start(e.ph, b.part.time if b else ""),
                              e.ph.origin_crs if e.ph else (b.part.frm if b else ""),
                              e.ph.dest_crs if e.ph else (b.part.to if b else ""), e.loc, e.days_text, a.kind,
                              b.part.note if b else "", True, f, style.get(id(e), ""), id(e) in bad, id(e) in need,
                              extra)
        if b is not None:
            used_rows.update({id(b.part), id(b.main)})
            through_row, portion_row = check.start_rows(e, b)
            main.time_was = _was(through_row.time if through_row else "", main.time)
            part.time_was = _was(portion_row.time if portion_row else "", part.time)
        main.was_check, part.was_check = was(b.main if b else None), was(b.part if b else None)
        key = _order(trk, e.loc, rs, a.through_time)
        main.order, part.order = key + (0,), key + (1,)
        out += [main, part]
    # A removed association goes straight to the end of the Removed tab (listed on Changes), after the rows already
    # there, which keep their order: the tab builds up the list of every association removed. It leaves the tab
    # only if it comes back into a timetable (Back).
    removed: List[tracker.OutRow] = []
    for c in changes:
        if c.kind == "Removed" and c.base is not None:
            b = c.base
            for r in (b.main, b.part):
                if r is None:
                    continue
                used_rows.add(id(r))
                o = _old(r, False, [f"Removed: not in the {timetable} timetable"] if r is b.part else [], "")
                o.extra["Removed from"] = timetable
                o.archived, o.was_check = True, was(r)
                removed.append(o)
    # live rows the timetable did not account for are kept and flagged
    archive: List[tracker.OutRow] = []
    sheets = sorted(trk.rows.items(), key=lambda kv: kv[0] != tracker.REMOVED)
    for _sheet, rs in sheets:
        for r in rs:
            if id(r) in used_rows:
                continue
            if r.live:
                o = _old(r, True, ["Not found in this timetable"], "")
                o.order = _order(trk, r.loc, r.digits, None, r.time) + (0 if r.kind == "MAIN" else 1,)
                o.was_check = was(r)
                out.append(o)
                continue
            if r.archived:
                said = tracker.split_check(r.check)
            elif r.extra.get("Removed from"):          # greyed on its day tab by 3.42.74 to 3.42.78
                said = [f"Removed: not in the {r.extra['Removed from']} timetable"] if r.kind != "MAIN" else []
            else:
                said = [f"Greyed out on the base tracker ({os.path.splitext(os.path.basename(trk.path))[0]})"] \
                    if r.kind != "MAIN" else []
            o = _old(r, False, said, "")
            o.archived, o.was_check = True, was(r)
            o.order = (len(archive),)
            archive.append(o)
    for o in removed:
        o.order = (len(archive),)
        archive.append(o)
    out.sort(key=lambda o: (check.TABS.index(o.tab) if o.tab in check.TABS else 9, o.order))
    return out + archive


def _was(old: str, new: str) -> str:
    """The base's time when it differs from this run's (as written on the tracker), else ''."""
    return old if old and new and not check._near(old, new, 0) else ""


def _start(h, fallback: str) -> str:
    return clock(h.origin_time, ".") if h is not None else fallback


def _order(trk: tracker.Tracker, loc: str, digits: str, at: Optional[int], time: str = "") -> Tuple:
    """Rows in the tracker's order: by station (the RSID plan's order), then RSID, then time."""
    stations = list(trk.station_digits)
    where = stations.index(loc) if loc in stations else len(stations)
    t = (at // 60) if at is not None else (check._mins(time) or 0)
    return (where, digits or "9999", t)


def _old(r: tracker.Row, live: bool, flags: List[str], style: str) -> tracker.OutRow:
    return tracker.OutRow(r.tab, r.digits, r.portion.lstrip("0") or r.portion, r.hc, r.partner, r.time, r.frm,
                          r.to, r.loc, r.days, r.kind, r.note, live, flags, style, False, False, dict(r.extra))


# what makes a list row the same as one on the base (by title): the Short dwells' times may move a minute, and
# the tracker issues' row numbers move with every row added or removed above them
SAME = {"Short dwells": lambda r: r[:5] + r[7:],
        "Tracker issues": lambda r: tuple(re.sub(r"\brows? \d+", "row", c) for c in r)}


def _mark_new(title: str, header: List[str], body: List[List[str]], trk: tracker.Tracker):
    """A list with a 'New since the base' column, 'New' on each row the base's list of that name did not have."""
    def key(r) -> Tuple[str, ...]:
        cells = tuple(str(c) if c not in (None, "") else "" for c in r)
        while cells and not cells[-1]:
            cells = cells[:-1]
        return SAME.get(title, lambda x: x)(cells)
    old = {key(r) for r in trk.lists.get(title, [])}
    return title, header + [tracker.NEW_HEAD], [line + ["New" if key(line) not in old else ""] for line in body]


def _lists(changes: List[check.Change], rsid: List[check.Issue], dwells, cross: List[str], issues: List[str],
           trk: Optional[tracker.Tracker] = None):
    """The lists put at the front of the workbook: (title, header, rows). On a base the tool wrote, each list
    but the Changes (all of which are new) marks the rows that are new since the base."""
    def assoc_cells(c: check.Change):
        if c.entry is not None:
            e = c.entry
            return [e.a.kind, e.loc, e.a.through[:4], e.a.portion[:4], e.days_text, clock(e.a.through_time),
                    clock(e.a.portion_time)]
        b = c.base
        assert b is not None
        return [b.kind, b.loc, b.through, b.portion, b.part.days, "", ""]
    todo = {"New": "Create in TPS", "Removed": "Delete in TPS", "Back": "Create in TPS (back from the Removed tab)",
            "Changed": "Amend in TPS", "Renumbered": "Amend in TPS (new headcodes)", "Timing": "Information only"}
    ch = [[c.kind, todo[c.kind], c.tab] + assoc_cells(c)
          + [c.text or ("Moved to the Removed tab" if c.kind == "Removed" else "")] for c in changes]
    rs = [[i.tab, i.kind, i.text] for i in rsid]
    dw = [[e.tab, e.loc, e.a.portion[:4], e.a.through[:4], e.days_text, clock(e.a.through_time),
           clock(e.a.portion_time), f"{n / 60:g}"] for e, n in dwells]
    tabs = [("Changes", ["Change", "In TPS", "Tab", "Kind", "Station", "Through", "Portion", "Days",
                         "Through time there", "Portion time there", "What"], ch),
            ("RSID issues", ["Tab", "Issue", "What"], rs),
            ("Short dwells", ["Tab", "Station", "Portion", "Through", "Days", "Through departs", "Portion departs",
                              "Dwell needed (min)"], dw),
            ("Cross-check", ["Attune marks (ATTTT / DETTT) against the joins and splits found"], [[c] for c in cross]),
            ("Tracker issues", ["Rows of the base tracker that do not fit"], [[i] for i in issues])]
    if trk is None or not trk.has_checks:
        return tabs
    return tabs[:1] + [_mark_new(t, h, b, trk) for t, h, b in tabs[1:]]
