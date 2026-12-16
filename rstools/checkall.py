"""Check everything for a timetable set (stage 11 of the plan to 5.0): one run of every check its files allow, each
saving its own report as it would on its own, and one checklist workbook with a line for each check: done, failed
or not run (with what it needs), what it found and the file it saved. A check that fails is noted and the others
go on."""
from __future__ import annotations

import datetime as _dt
import os
from dataclasses import dataclass
from typing import Callable, List, Optional, Sequence, Tuple

from rstools.naming import plural
from rstools.ttset import TimetableSet

Log = Callable[[str], None]
Progress = Callable[[float, str], None]

DONE, FAILED, NOT_RUN = "Done", "Failed", "Not run"


@dataclass
class Outcome:
    check: str
    state: str                              # DONE, FAILED or NOT_RUN
    found: str                              # what it found, why it failed, or what it needs
    path: str = ""                          # the report it saved


@dataclass
class Checked:
    folder: str                             # where every report and the checklist went
    checklist: str
    outcomes: List[Outcome]

    def summary(self) -> str:
        done = sum(o.state == DONE for o in self.outcomes)
        failed = sum(o.state == FAILED for o in self.outcomes)
        skipped = sum(o.state == NOT_RUN for o in self.outcomes)
        said = [(n, what) for n, what in ((done, "done"), (failed, "failed"), (skipped, "not run for want of files"))
                if n]
        if not said:
            return "No checks."
        words = [f"{plural(n, 'check') if not k else f'{n:,}'} {what}" for k, (n, what) in enumerate(said)]
        return ", ".join(words) + "."


Runner = Callable[[TimetableSet, Optional[TimetableSet], str, Log], Tuple[str, str]]


def _date_splits(s: TimetableSet, _e, folder: str, log: Log) -> Tuple[str, str]:
    from rstools.berthing.splitcheck import check
    from rstools.datesplit import load_names
    r = check(s.xmls + s.stp_xmls, folder, names=load_names(), log=log)
    return r.chart, r.summary


def _merges(s: TimetableSet, _e, folder: str, log: Log) -> Tuple[str, str]:
    from rstools.statspack import merges
    paths, words = [], []
    for xml in s.xmls:
        path, summary = merges.run(xml, folder, log=log, vpt=s.vpts[0] if len(s.vpts) == 1 else "")
        paths.append(path)
        words.append(summary if len(s.xmls) == 1 else f"{os.path.basename(xml)}: {summary}")
    return "; ".join(paths), " ".join(words)


def _section4(s: TimetableSet, _e, folder: str, log: Log) -> Tuple[str, str]:
    from rstools.timetable import section4
    from rstools.timetable.s4remarks import CHECK
    paths, words = [], []
    for xml in s.xmls:
        path, result, _statement, _start = section4.run_check(
            xml, s.section4, folder, log=log, vpt=s.vpts[0] if len(s.vpts) == 1 else "")
        paths.append(path)
        hand = sum(1 for c in result.clashes if c.outcome == CHECK)
        text = (f"{plural(len(result.clashes), 'clash')}" + (f", {hand:,} to check by hand" if hand else "")
                if result.clashes else "No clashes") + "."
        words.append(text if len(s.xmls) == 1 else f"{os.path.basename(xml)}: {text}")
    return "; ".join(paths), " ".join(words)


def _associations(s: TimetableSet, _e, folder: str, log: Log) -> Tuple[str, str]:
    from rstools.associations.engine import run
    r = run(s.trackers[0], s.xmls[0], s.vpts[0], folder, log=log)
    return r.path, r.summary


def _change_summary(s: TimetableSet, e: Optional[TimetableSet], folder: str, log: Log) -> Tuple[str, str]:
    from rstools import changesummary
    assert e is not None
    r = changesummary.run(e.xmls, s.xmls, folder, section4=(e.section4, s.section4), loadings=s.loadings, log=log)
    return r.path, r.summary


def _crew_changes(s: TimetableSet, e: Optional[TimetableSet], folder: str, log: Log) -> Tuple[str, str]:
    from rstools import crewchanges
    assert e is not None
    r = crewchanges.run(e.xmls, s.xmls, folder, log=log, prints=s.crew_prints)
    return r.path, r.summary


def _crew_read() -> bool:
    """Crew prints read under Settings > Crew rules (the crew changes' turns when the set has none)."""
    from rstools.berthing import splitcrew
    try:
        return bool(splitcrew.load_crew(None).read)
    except (OSError, ValueError):
        return False


def steps(s: TimetableSet, earlier: Optional[TimetableSet]) -> List[Tuple[str, str, Optional[Runner]]]:
    """(check, what it needs when it cannot run, its runner or None) in the order they run."""
    xml = bool(s.xmls)
    before = earlier is not None and bool(earlier.xmls)
    one = len(s.xmls) == 1 and len(s.vpts) == 1
    return [
        ("Date splits", "an Attune XML", _date_splits if xml else None),
        ("Merge check", "an Attune XML", _merges if xml else None),
        ("Section 4 check", "an Attune XML and the Section 4 PDFs", _section4 if xml and s.section4 else None),
        ("Associations", "one Attune XML, its VPT and the associations tracker",
         _associations if one and s.trackers else None),
        ("Change summary", "an Attune XML here and in the earlier timetable set",
         _change_summary if xml and before else None),
        ("Crew changes", "an earlier timetable set with an Attune XML, and crew prints (in the set or read under "
                         "Settings > Crew rules)",
         _crew_changes if xml and before and (s.crew_prints or _crew_read()) else None),
    ]


def run(s: TimetableSet, earlier: Optional[TimetableSet], out_dir: str = "", log: Log = lambda m: None,
        progress: Progress = lambda f, m: None, stop: Callable[[], bool] = lambda: False,
        today: Optional[_dt.date] = None) -> Checked:
    """Run every check the set allows into a new folder in `out_dir` ('May 27 Proof 1 – checks 16-12-2026'), then
    write the checklist there. A check that fails is noted in the checklist; Stop ends the run before the next
    check, and the checklist lists what was done."""
    from rstools import errorlog
    from rstools.errors import own_words
    from rstools.fsutil import output_folder, safe_stem, unique_stem
    base = output_folder(out_dir)
    day = (today or _dt.date.today()).strftime("%d-%m-%Y")
    folder = os.path.join(base, unique_stem(base, safe_stem(f"{s.name} – checks {day}"), ("",)))
    os.makedirs(folder, exist_ok=True)
    todo = steps(s, earlier)
    out: List[Outcome] = []
    for i, (name, needs, runner) in enumerate(todo):
        if runner is None:
            out.append(Outcome(name, NOT_RUN, f"Needs {needs}."))
            continue
        if stop():
            out.append(Outcome(name, NOT_RUN, "Stopped before it ran."))
            continue
        progress(i / len(todo), f"{name}...")
        log(f"{name}...")
        try:
            path, found = runner(s, earlier, folder, log)
            out.append(Outcome(name, DONE, found, path))
        except Exception as exc:              # one check's fault is noted and the others still run
            text = str(exc) if isinstance(exc, own_words()) else errorlog.describe(exc)
            log(f"Warning: {name} failed: {text}")
            out.append(Outcome(name, FAILED, text))
    progress(0.97, "Writing the checklist...")
    checklist = write_checklist(folder, s, earlier, out)
    progress(1.0, "Done")
    return Checked(folder, checklist, out)


def write_checklist(folder: str, s: TimetableSet, earlier: Optional[TimetableSet], out: Sequence[Outcome]) -> str:
    from rstools import summarysheet
    from rstools.fsutil import clean_cell
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    wb = new_workbook()
    fills = {i: {DONE: "ok", FAILED: "bad", NOT_RUN: "review"}[o.state] for i, o in enumerate(out)}
    add_sheet(wb, "Checklist", ["Check", "Result", "What it found", "Report"],
              [[o.check, o.state, clean_cell(o.found), os.path.basename(o.path) if o.path else ""] for o in out],
              [20, 10, 80, 50], fills=fills, heading=f"Checks of {s.name}",
              note="Each report is in the same folder as this checklist.")
    from rstools.ttset import FILES
    about = [f"Timetable set: {s.name}" + (f", compared with {earlier.name}." if earlier else ".")]
    about += [f"{label}: {', '.join(os.path.basename(p) for p in s.files(key))}." for key, label in FILES
              if s.files(key)]
    about.append("Found: " + Checked(folder, "", list(out)).summary())
    summarysheet.add(wb, "What was checked", about)
    path = os.path.join(folder, "Checklist.xlsx")
    save(wb, path, "Checklist")
    return path
