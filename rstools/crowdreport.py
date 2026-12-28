"""The crowding and performance check's outputs (rstools.crowding): a Word report of the worst trains, the reasons
the evidence suggests and the fixes checked against the plan, and a workbook of the full list."""
from __future__ import annotations

import os
import statistics
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from rstools.crowding import (CROWDED, MEASURE_NAMES, SOURCE_WORDS, WORST, Checked, Fix, Query, Report,
                              formation_key, clock, run_check)
from rstools.naming import plural
from rstools.days import weekdays_text

TITLE = "Crowding and performance check"
TOP = 10


def default_name(xmls: Sequence[str]) -> str:
    from rstools.fsutil import safe_stem
    stem = os.path.splitext(os.path.basename(xmls[0]))[0] if xmls else "timetable"
    return safe_stem(f"Crowding and performance – {stem}")


def _num(v: Optional[float], places: int = 1):
    return "" if v is None else round(v, places)


def _days(c: Checked) -> str:
    return weekdays_text(c.train.weekdays)


def _train_cells(c: Checked, name: Callable[[str], str]) -> list:
    t = c.train
    return [t.headcode, t.part, _days(c), clock(t.dep), name(t.origin), name(t.dest)]


TRAIN_HEAD = ["Train", "Part", "Days", "Departs", "From", "To"]
WORST_HEAD = TRAIN_HEAD + ["Capacity used (%)", "Days full", "Standing (min)", "Average min late",
                           "No arrival recorded", "Score"]
ALL_HEAD = TRAIN_HEAD + ["Formation", "Seats", "Capacity (seats + standing)", "Days counted", "Average load",
                         "Busiest at", "Capacity used (%)", "Days full", "Standing (min)", "Days short-formed",
                         "DfT critical load", "DfT passengers over capacity", "Days planned", "Days recorded",
                         "No arrival recorded", "Average min late", "Minutes lost on the way", "Delay reasons",
                         "Crowding rank (%)", "Delays rank (%)", "No arrival rank (%)", "Score"]


def worst_row(c: Checked, name) -> list:
    f = c.fig
    return _train_cells(c, name) + [_num(f.used), f.days_full if f.days_counted else "", _num(f.standing_minutes),
                                    _num(f.average_late), f.no_arrival if f.days_recorded else "", _num(c.score)]


def _all_row(c: Checked, name) -> list:
    f, t = c.fig, c.train
    where = name(t.stops[f.busiest_stop].loc) if f.days_counted and 0 <= f.busiest_stop < len(t.stops) else ""
    reasons = "; ".join(f"{r} ({n})" for r, n in f.reasons)
    return _train_cells(c, name) + [
        formation_key(c.classes), c.cap.seats or "", c.cap.total or "", f.days_counted,
        _num(f.average_load, 0), where, _num(f.used), f.days_full if f.days_counted else "",
        _num(f.standing_minutes), f.short_days if f.days_counted else "", _num(f.critical_load, 0),
        _num(f.pixc, 0), f.days_planned or "", f.days_recorded if f.days_planned else "",
        f.no_arrival if f.days_recorded else "", _num(f.average_late), _num(f.minutes_lost), reasons] + [
        "" if c.ranks.get(k) is None else round(100 * (c.ranks[k] or 0), 1) for k in MEASURE_NAMES] + [_num(c.score)]


def dft_rows(rep: Report) -> List[list]:
    """The DfT measure by city and peak: trains, their critical load, passengers in excess of capacity (PiXC), as a
    share of the load, and how many trains were over capacity."""
    by: Dict[Tuple[str, str], List[Checked]] = defaultdict(list)
    for c in rep.found:
        if c.fig.pixc is not None:
            by[(c.fig.pixc_city, c.fig.pixc_peak)].append(c)
    rows = []
    for (city, peak), cs in sorted(by.items(), key=lambda x: (x[0][0], x[0][1] != "Morning")):
        load = sum(c.fig.critical_load or 0 for c in cs)
        over = sum(c.fig.pixc or 0 for c in cs)
        rows.append([rep.names(_tiploc_of(rep, city)), peak, len(cs), round(load), round(over),
                     round(100 * over / load, 1) if load else "", sum(1 for c in cs if (c.fig.pixc or 0) > 0)])
    return rows


def _tiploc_of(rep: Report, crs: str) -> str:
    for p in rep.parts:
        for t in p.trains:
            for s in t.stops:
                if s.crs == crs:
                    return s.loc
    return crs


DFT_HEAD = ["City station", "Peak", "Trains", "Critical load", "Passengers over capacity",
            "Over capacity (% of load)", "Trains over capacity"]
FIX_HEAD = ["Fix", "Kind", "For", "People relieved", "Checked", "Crew turns touched", "Compendium rules",
            "Not checked"]
HELD_HEAD = ["Fix", "Kind", "For", "People relieved", "Why not proposed"]


def _fix_row(f: Fix) -> list:
    return [f.what, f.kind, f.train.train.headcode, round(f.relieved), "; ".join(f.checked),
            ", ".join(f.crew) or "None found", "; ".join(f.rules) or "None checked", f.not_checked]


def _held_row(f: Fix) -> list:
    return [f.what, f.kind, f.train.train.headcode, round(f.relieved), "; ".join(f.problems)]


def _rule_counts(rep: Report) -> Tuple[int, int, int, int]:
    forms = rep.rules.formations.values()
    plats = rep.rules.platforms.values()
    return (sum(1 for v in forms if v[1]), len(forms), sum(1 for v in plats if v[1]), len(plats))


def how_to_read() -> List[str]:
    return [
        "Crowding is measured at each train's busiest point, from GTR's counts on the dates it ran in each part "
        "of the timetable. Capacity used is the average load there as a share of the planned formation's seats and "
        "standing room (the fleet list's figures). A day is full when GTR's count reached the capacity of the "
        "formation counted (GTR caps its counts there). Standing is the minutes the train ran with more people than "
        "seats, between the stops counted.",
        "Delays come from real running: the average minutes late at the destination and the minutes lost along the "
        "way. A run with no arrival recorded (cancelled, or not recorded) stays out of the averages and is counted "
        "on its own.",
        "Each train is ranked on crowding, delays and runs with no arrival recorded, from 0% (the best) to 100% "
        "(the worst). The score is the average of its ranks: the worst trains together come first.",
        "The Department for Transport's crowding measure is given where it applies: trains arriving at a city "
        "centre station from 07:00 to 09:59, or leaving one from 16:00 to 18:59, at the critical load point, "
        "standard class only, with standing room counted only within 20 minutes of it. It is the Department's "
        "method applied to GTR's counts, not its published figures.",
        "Suspected reasons are evidence, not proof: each says what the counts, the plan or the running show.",
        "Fixes are proposed only where the unit formations and platform lengths you confirmed allow them. Each "
        "lists what was checked and what was not; the people relieved are an estimate of how many fewer would "
        "stand at the train's busiest point on an average day. Fixes waiting on a rule you have not confirmed are "
        "listed apart, with the reason.",
    ]


def _rows(rows: List[list], width: int) -> List[list]:
    """The rows, else one saying None identified."""
    return rows or [["None identified"] + [""] * (width - 1)]


def doc_sections(rep: Report):
    from rstools.docexport import Section
    from rstools.days import weekdays_text
    q = rep.query
    name = rep.names
    counted = sum(1 for c in rep.found if c.fig.days_counted)
    fc, ft, pc, pt = _rule_counts(rep)
    checked = [
        f"Timetable: {', '.join(os.path.basename(x) for x in q.xmls)} "
        f"({plural(len(rep.parts), 'part')}: {'; '.join(p.label for p in rep.parts)}).",
        f"Days: {weekdays_text(q.weekdays)}. {plural(len(rep.found), 'train')} checked"
        + (f"; operators {', '.join(q.operators)} only." if q.operators else "."),
        f"Loads: {', '.join(os.path.basename(x) for x in q.loadings)}, counts from {rep.loads_span}; "
        f"{plural(counted, 'train')} counted.",
        (f"Real running: {SOURCE_WORDS[q.source]}, {rep.running_span}." if q.source != "none"
         else "Real running: not read."),
        f"Rules confirmed: {fc} of {plural(ft, 'unit formation')} and {pc} of {plural(pt, 'platform length')} "
        "(the lists unit_formations and platform_lengths in the data folder's crowding_rules folder: put Yes under "
        "Confirmed for each row that is right).",
    ]
    if any(rep.drafted):
        checked.append(f"Added to the lists for you to confirm: {plural(rep.drafted[0], 'unit formation')} and "
                       f"{plural(rep.drafted[1], 'platform length')}.")
    worst = [c for c in rep.found if c.score is not None][:WORST]
    secs = [Section("What was checked", [], [], paras=checked),
            Section("How to read this report", [], [], paras=how_to_read()),
            Section("The worst trains", WORST_HEAD, _rows([worst_row(c, name) for c in worst], len(WORST_HEAD)),
                    note=f"The {plural(len(worst), 'train')} with the highest scores, the worst first.")]
    for title, key in (("Most crowded", lambda c: c.fig.used), ("Most delayed", lambda c: c.fig.average_late),
                       ("Most runs with no arrival recorded",
                        lambda c: (c.fig.no_arrival / c.fig.days_recorded) if c.fig.days_recorded else None)):
        have = sorted((c for c in rep.found if key(c) is not None and (key(c) or 0) > 0),
                      key=lambda c: (-(key(c) or 0), c.train.dep))[:TOP]
        secs.append(Section(title, WORST_HEAD, _rows([worst_row(c, name) for c in have], len(WORST_HEAD))))
    secs.append(Section("The Department for Transport's crowding measure", DFT_HEAD,
                        _rows(dft_rows(rep), len(DFT_HEAD)),
                        note="Passengers over capacity: standard class at the critical load point, above the standard "
                             "seats and (within 20 minutes of it) the standing room."))
    reasons = [[c.train.headcode, c.train.part, "\n".join(c.evidence)] for c in worst if c.evidence]
    secs.append(Section("Suspected reasons", ["Train", "Part", "Evidence"], _rows(reasons, 3)))
    proposed = [f for f in rep.fixes if f.proposed]
    held = [f for f in rep.fixes if not f.proposed]
    secs.append(Section("Proposed fixes", FIX_HEAD, _rows([_fix_row(f) for f in proposed], len(FIX_HEAD)),
                        note=f"For the trains {CROWDED:.0f}% full or more, ranked by people relieved."))
    secs.append(Section("Fixes waiting on a rule or a check", HELD_HEAD,
                        _rows([_held_row(f) for f in held], len(HELD_HEAD))))
    if rep.notes:
        secs.append(Section("Notes", [], [], paras=list(rep.notes)))
    return secs


def write_workbook(path: str, rep: Report) -> str:
    from rstools.docexport import Section
    from rstools.fsutil import clean_cell
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    name = rep.names
    rules_f = [[k, "Yes" if a else "No", src, "Yes" if c else ""] for k, (a, c, src) in
               sorted(rep.rules.formations.items())]
    rules_p = [[name(_tiploc_of(rep, crs)), crs, plat, m, src, "Yes" if c else ""] for (crs, plat), (m, c, src) in
               sorted(rep.rules.platforms.items())]
    reasons = [[c.train.headcode, c.train.part, "\n".join(c.evidence)] for c in rep.found if c.evidence]
    secs = [("All Trains", Section("Every train checked, the worst first", ALL_HEAD,
                                   [_all_row(c, name) for c in rep.found]), [8, 18, 10, 8, 20, 20]),
            ("Suspected Reasons", Section("Suspected reasons (evidence, not proof)", ["Train", "Part", "Evidence"],
                                          reasons), [8, 18, 100]),
            ("Fixes", Section("Fixes, the proposed first, by people relieved",
                              FIX_HEAD + ["Why not proposed"],
                              [_fix_row(f) + ["; ".join(f.problems)] for f in rep.fixes]), [50, 18, 8, 10, 50, 20,
                                                                                            30, 40, 40]),
            ("DfT Crowding", Section("The Department for Transport's crowding measure", DFT_HEAD, dft_rows(rep)),
             [20, 10]),
            ("Unit Formations", Section("Unit formations (from the crowding_rules folder)",
                                        ["Formation", "Allowed", "Source", "Confirmed"], rules_f), [24, 10, 20]),
            ("Platform Lengths", Section("Platform lengths (from the crowding_rules folder)",
                                         ["Station", "CRS", "Platform", "Usable metres", "Source", "Confirmed"],
                                         rules_p), [24, 8, 10, 14, 12]),
            ("Notes", Section("Notes", ["Note"], [[p] for p in doc_sections(rep)[0].paras + how_to_read()
                                                  + list(rep.notes)]), [120])]
    wb = new_workbook()
    for title, sec, widths in secs:
        cols = widths + [12] * (len(sec.headers) - len(widths))
        add_sheet(wb, title, sec.headers, [[clean_cell(c) for c in r] for r in _rows(sec.rows, len(sec.headers))],
                  cols,
                  heading=sec.title, note=sec.note)
    from rstools import summarysheet
    summarysheet.add(wb, "What was checked", doc_sections(rep)[0].paras)
    save(wb, path, secs[0][1].title, [s for _t, s, _w in secs])
    return path


@dataclass
class Done:
    path: str                   # the Word report
    workbook: str
    report: Report
    summary: str
    look: List[str] = field(default_factory=list)       # what needs looking at first (nothing checked or counted)


def look(rep: Report) -> List[str]:
    """What needs looking at first in the check's result: no trains, or none of them counted."""
    if not rep.found:
        return ["Nothing was checked: the XML has no trains on the days chosen"
                + (f" for {', '.join(rep.query.operators)}." if rep.query.operators else ".")]
    out = []
    if not any(c.counts for c in rep.found):
        out.append("No crowding was measured: the loading files have no counts for these trains.")
    if rep.query.source != "none" and not any(c.fig.days_recorded for c in rep.found):
        out.append("No running was measured: no real running was found for these trains and dates.")
    return out


def run(q: Query, out_dir: str, name: str = "", key: str = "", log=lambda m: None, progress=lambda f, m: None,
        stop: Callable[[], bool] = lambda: False, opener=None, where: Optional[str] = None) -> Done:
    """Check crowding and performance and write the Word report and its workbook (new files, never over others)."""
    from rstools import cancel
    from rstools.docexport import write_docx
    from rstools.fsutil import output_folder, unique_stem
    rep = run_check(q, key, log, progress, stop, opener, where)
    first = look(rep)
    for text in first:
        log("Warning: " + text)
    rep.notes[:0] = first
    progress(0.95, "Writing the report...")
    folder = output_folder(out_dir)
    stem = name or default_name(q.xmls)
    stem = unique_stem(folder, stem, (".docx", ".xlsx"))
    path = os.path.join(folder, stem + ".docx")
    write_docx(path, TITLE, doc_sections(rep))
    with cancel.finishing():                # (the report is saved: a Stop now would leave it without its workbook)
        book = write_workbook(os.path.join(folder, stem + ".xlsx"), rep)
    crowded = sum(1 for c in rep.found if (c.fig.used or 0) >= CROWDED)
    proposed = sum(1 for f in rep.fixes if f.proposed)
    used = [c.fig.used for c in rep.found if c.fig.used is not None]
    held = len(rep.fixes) - proposed
    fixes = ([f"{plural(proposed, 'fix', 'fixes')} proposed"] if proposed or not held else []) + (
        [(f"{held:,}" if proposed else plural(held, "fix", "fixes")) + " waiting on a rule or a check"] if held else [])
    summary = (f"{plural(len(rep.found), 'train')} checked; {crowded or 'none'} {'are' if crowded > 1 else 'is'} "
               f"{CROWDED:.0f}% full or more at the busiest point"
               + (f" (median {statistics.median(used):.0f}%)" if used else "")
               + "; " + ", ".join(fixes) + ".")
    return Done(path, book, rep, summary, first)
