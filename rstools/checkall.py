"""Check everything for a timetable set (stage 11 of the plan to 5.0): one run of every check its files allow, each
saving its own report as it would on its own (the next-day workings, berthing rules and missing activities share the
next-day list's workbook, which has a sheet of each), and one checklist workbook with a line for each check: done,
nothing checked, failed or not run (with what it needs), what it found and the file it saved. A check that fails is
noted and the others go on; a run that is stopped still writes the checklist of what was done."""
from __future__ import annotations

import datetime as _dt
import os
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Sequence, Tuple

from rstools.naming import plural
from rstools.ttset import TimetableSet

Log = Callable[[str], None]
Progress = Callable[[float, str], None]

DONE, FAILED, NOT_RUN = "Done", "Failed", "Not run"
NOTHING = "Nothing checked"                 # it ran, and there was nothing for it to check


@dataclass
class Outcome:
    check: str
    state: str                              # DONE, NOTHING, FAILED or NOT_RUN
    found: str                              # what it found, why it failed, or what it needs
    path: str = ""                          # the report it saved
    look: str = ""                          # what in it needs looking at ('' : nothing)
    stopped: bool = False                   # not run, or not finished, because the run was stopped

    def line(self) -> str:
        """The log's line for it (the window and the command line alike); a check that failed, or that checked
        nothing, is a Warning:."""
        warn = "Warning: " if self.state in (FAILED, NOTHING) else ""
        return f"{warn}{self.check}: {self.state.lower()}. {self.found}"


@dataclass
class Checked:
    folder: str                             # where every report and the checklist went
    checklist: str
    outcomes: List[Outcome]

    def summary(self) -> str:
        done = sum(o.state == DONE for o in self.outcomes)
        nothing = sum(o.state == NOTHING for o in self.outcomes)
        failed = sum(o.state == FAILED for o in self.outcomes)
        stopped = sum(o.stopped for o in self.outcomes)
        skipped = sum(o.state == NOT_RUN and not o.stopped for o in self.outcomes)
        said = [(n, what) for n, what in ((done, "done"), (nothing, "with nothing to check"), (failed, "failed"),
                                          (stopped, "stopped"), (skipped, "not run for want of files")) if n]
        if not said:
            return "No checks."
        words = [f"{plural(n, 'check') if not k else f'{n:,}'} {what}" for k, (n, what) in enumerate(said)]
        return ", ".join(words) + "."


    @property
    def failed(self) -> bool:
        return any(o.state == FAILED for o in self.outcomes)

    @property
    def stopped(self) -> bool:
        return any(o.stopped for o in self.outcomes)

    def look(self) -> List[str]:
        """What needs looking at, a line for each check: those that failed first, then those that checked nothing,
        those with something to check and those not run."""
        order = (FAILED, NOTHING, DONE, NOT_RUN)
        said = [(order.index(o.state), f"{o.check}: " + (o.look if o.state == DONE else
                                                         (f"{o.state.lower()}. " if o.state != NOTHING else "")
                                                         + o.found.partition("\n")[0]))
                for o in self.outcomes if o.state != DONE or o.look]
        return [text for _n, text in sorted(said, key=lambda x: x[0])]


class Found(NamedTuple):
    """What one check gives: the report(s) it saved, what it found, what in that needs looking at, and whether there
    was nothing for it to check."""
    path: str
    text: str
    look: str = ""
    nothing: bool = False


Runner = Callable[[TimetableSet, Optional[TimetableSet], str, Log], Tuple]


@dataclass(frozen=True)
class Check:
    key: str                                # as the command line and the set's left_out name it
    name: str
    needs: Tuple[str, ...]                  # the set's file kinds it needs (ttset.FILES keys)
    uses: Tuple[str, ...] = ()              # ... and those it uses when given
    earlier: bool = False                   # it needs an earlier timetable set


CHECKS: Tuple[Check, ...] = (
    Check("date-splits", "Date splits", ("xmls",), ("stp_xmls",)),
    Check("merges", "Merge check", ("xmls",), ("vpts",)),
    Check("section4", "Section 4 check", ("xmls", "section4"), ("vpts",)),
    Check("associations", "Associations", ("xmls", "vpts", "trackers")),
    Check("change-summary", "Change summary", ("xmls",), ("stp_xmls", "section4"), earlier=True),
    Check("crew-changes", "Crew changes", ("xmls",), ("stp_xmls",), earlier=True),
    Check("rsids", "RSID check", ("vpts",)),
    Check("next-day", "Next-day workings", ("xmls",), ("stp_xmls", "tprs")),
    Check("berthing-rules", "Berthing rules", ("xmls",), ("stp_xmls", "tprs")),
    Check("activities", "Missing activities", ("xmls",), ("stp_xmls", "tprs")),
    Check("tprs", "TPR check", ("xmls", "tprs")),
    Check("crew-prints", "Crew print check", ("xmls", "crew_prints")),
)
KEYS = tuple(c.key for c in CHECKS)
# left out until ticked for a set (5.0.52, the owner's choice): most trains have no RSID until the December 2027
# timetable, so a list of them would hide the rest
# and the crew prints of a timetable are finished only after the timetable itself: until then the crew print check
# (5.0.53) would list trains whose turns are still to be written
OFF = ("rsids", "crew-prints")


def chosen(s: TimetableSet) -> List[str]:
    """The checks Check everything runs for the set, in their order: every one but those it leaves out, and those
    off by default only when ticked for it."""
    return [k for k in KEYS if k not in s.left_out and (k not in OFF or k in s.added)]


def choose(s: TimetableSet, keys: Sequence[str]) -> None:
    """The checks `keys` chosen for the set, and the others left out."""
    s.left_out = [k for k in KEYS if k not in keys]
    s.added = [k for k in OFF if k in keys]


EVERYTHING = "Check everything for this timetable"


def run_words(keys) -> str:
    """The run button's words for the ticked checks `keys` (18 Dec 2026, the owner: with some cleared it must not
    say it checks the whole timetable)."""
    n = len([k for k in KEYS if k in set(keys)])
    if n == len(KEYS):
        return EVERYTHING
    return "Run the ticked check" if n == 1 else "Run the ticked checks" if n == 0 else f"Run the {n} ticked checks"


def run_title(keys) -> str:
    """What a run of the ticked checks `keys` is called in its result ('... finished', '... failed')."""
    return "Check everything" if all(k in set(keys) for k in KEYS) else "Checks"


def needed(keys) -> Tuple[List[str], List[str], bool]:
    """(the file kinds the checks `keys` need, those they use when given, whether they need an earlier set), the
    kinds in ttset.FILES's order."""
    from rstools.ttset import FILES
    picked = [c for c in CHECKS if c.key in set(keys)]
    needs = {k for c in picked for k in c.needs}
    uses = {k for c in picked for k in c.uses} - needs
    return ([k for k, _l in FILES if k in needs], [k for k, _l in FILES if k in uses],
            any(c.earlier for c in picked))


def _warned(warnings: Sequence[str]) -> str:
    return f"{plural(len(warnings), 'warning')}, listed under Details." if warnings else ""


def _date_splits(s: TimetableSet, _e, folder: str, log: Log) -> Found:
    from rstools.berthing.engine import needs_eye
    from rstools.berthing.splitcheck import check
    from rstools.datesplit import load_names
    r = check(s.xmls + s.stp_xmls, folder, names=load_names(), log=log)
    return Found(r.chart, r.summary, "warnings to look at: see its report." if needs_eye(r) else "")


def _merges(s: TimetableSet, _e, folder: str, log: Log) -> Found:
    from rstools.statspack import merges
    paths, words = [], []
    for xml in s.xmls:
        path, summary = merges.run(xml, folder, log=log, vpt=s.vpts[0] if len(s.vpts) == 1 else "")
        paths.append(path)
        words.append(summary if len(s.xmls) == 1 else f"{os.path.basename(xml)}: {summary}")
    return Found("; ".join(paths), " ".join(words))


def _section4(s: TimetableSet, _e, folder: str, log: Log) -> Found:
    from rstools.timetable import section4
    from rstools.timetable.s4remarks import CHECK
    paths, words, clashes, warned, nothing = [], [], 0, 0, 0
    for xml in s.xmls:
        path, result, _statement, _start = section4.run_check(
            xml, s.section4, folder, log=log, vpt=s.vpts[0] if len(s.vpts) == 1 else "")
        paths.append(path)
        hand = sum(1 for c in result.clashes if c.outcome == CHECK)
        text = (f"{plural(len(result.clashes), 'clash')}" + (f", {hand:,} to check by hand" if hand else "")
                if result.clashes else "No clashes") + "."
        text = result.nothing() or text
        nothing += bool(result.nothing())
        clashes += len(result.clashes)
        warned += len(result.look)
        words.append(text if len(s.xmls) == 1 else f"{os.path.basename(xml)}: {text}")
    look = (f"{plural(clashes, 'clash')} to look at." if clashes else
            words[0] if nothing else
            "parts were not checked: see 'Not Checked' in its report." if warned else "")
    return Found("; ".join(paths), " ".join(words), look, nothing == len(s.xmls))


def _associations(s: TimetableSet, _e, folder: str, log: Log) -> Found:
    from rstools.associations.engine import run
    r = run(s.trackers[0], s.xmls[0], s.vpts[0], folder, log=log)
    return Found(r.path, r.summary, r.look or (f"{plural(r.issues, 'issue')} to look at." if r.issues else ""),
                 bool(r.look))


def _change_summary(s: TimetableSet, e: Optional[TimetableSet], folder: str, log: Log) -> Found:
    from rstools import changesummary
    assert e is not None
    # (the loadings are evidence for the changes: how busy the trains were before them)
    r = changesummary.run(e.xmls + e.stp_xmls, s.xmls + s.stp_xmls, folder, section4=(e.section4, s.section4),
                          loadings=e.loadings, log=log)
    return Found(r.path, r.summary, _warned(r.warnings))


def _crew_changes(s: TimetableSet, e: Optional[TimetableSet], folder: str, log: Log) -> Found:
    from rstools import crewchanges
    assert e is not None
    # (the earlier timetable's turns: a new timetable's prints exist only once its crew work is planned)
    r = crewchanges.run(e.xmls + e.stp_xmls, s.xmls + s.stp_xmls, folder, log=log, prints=e.crew_prints)
    return Found(r.path, r.summary, _warned(r.warnings))


def _rsids(s: TimetableSet, e: Optional[TimetableSet], folder: str, log: Log) -> Found:
    from rstools import rsid
    before = e.vpts[0] if e is not None and len(e.vpts) == 1 and len(s.vpts) == 1 else ""
    paths, words, issues, nothing = [], [], 0, 0
    for vpt in s.vpts:
        r = rsid.run(vpt, before, folder, log=log)
        none = next((w for w in r.warnings if w.startswith(rsid.NOTHING)), "").removeprefix("Warning: ")
        paths.append(r.path)
        words.append((none or r.summary) if len(s.vpts) == 1 else f"{os.path.basename(vpt)}: {none or r.summary}")
        issues += len(r.issues)
        nothing += bool(none)
    look = f"{plural(issues, 'issue')} to look at." if issues else words[0] if nothing else ""
    return Found("; ".join(paths), " ".join(words), look, nothing == len(s.vpts))


class _NextDay:
    """The next-day list and the two checks its workbook holds as sheets of their own (the berthing rules and the
    activities missing): one list made for whichever of the three are ticked, a checklist line for each."""

    def __init__(self) -> None:
        self.made: Dict[str, Any] = {}              # the folder -> the list made there
        self.failed: Dict[str, Exception] = {}      # ... or why it could not be (said for each of the three)

    def _list(self, s: TimetableSet, folder: str, log: Log) -> Any:
        from rstools.berthing import engine
        from rstools.datesplit import load_names
        if folder in self.failed:
            raise self.failed[folder]
        if folder not in self.made:
            try:
                r = engine.next_day_list(s.xmls + s.stp_xmls, folder, split_dates=True, split_names=load_names(),
                                         log=log, rule_files=s.tprs)
            except Exception as exc:
                self.failed[folder] = exc
                raise
            for line in engine.log_lines(r):
                log(line)
            self.made[folder] = r
        return self.made[folder]

    def workings(self, s: TimetableSet, _e, folder: str, log: Log) -> Found:
        from rstools.berthing.engine import to_look_at
        r = self._list(s, folder, log)
        if r.look:
            return Found(r.chart, r.look[0], r.look[0], True)
        others = [w for w in to_look_at(r) if w not in (r.activities, r.rules)]
        return Found(r.chart, r.summary, "warnings to look at: see its report." if r.check or others else "")

    def rules(self, s: TimetableSet, _e, folder: str, log: Log) -> Found:
        r = self._list(s, folder, log)
        if r.look:                          # (no unit ends a diagram at a berth: none to check)
            return Found(r.chart, r.look[0], r.look[0], True)
        return Found(r.chart, r.rules or "No unit breaks a berthing rule.", r.rules)

    def activities(self, s: TimetableSet, _e, folder: str, log: Log) -> Found:
        r = self._list(s, folder, log)
        return Found(r.chart, r.activities or "No missing activities.", r.activities)


def _tprs(s: TimetableSet, _e, folder: str, log: Log) -> Found:
    from rstools.timetable.engine import run
    paths, words, looks, found, nothing = [], [], [], 0, 0
    for xml in s.xmls:
        r = run("tprcheck", [xml], s.tprs, folder, log=log)
        paths.append(r.path)
        none = "" if r.summary else r.look[0]
        words.append((none or r.summary) if len(s.xmls) == 1 else f"{os.path.basename(xml)}: {none or r.summary}")
        looks += r.look
        found += r.differences
        nothing += bool(none)
    look = f"{plural(found, 'issue')} to look at." if found else looks[0] if looks else ""
    return Found("; ".join(paths), " ".join(words), look, nothing == len(s.xmls))


def _crew_prints(s: TimetableSet, _e, folder: str, log: Log) -> Found:
    from rstools import crewcheck
    paths, words, found = [], [], 0
    for xml in s.xmls:
        r = crewcheck.run(xml, s.crew_prints, folder, log=log)
        paths.append(r.path)
        words.append(r.summary if len(s.xmls) == 1 else f"{os.path.basename(xml)}: {r.summary}")
        found += r.result.count
    return Found("; ".join(paths), " ".join(words), f"{plural(found, 'item')} to look at." if found else "")


def _crew_read() -> bool:
    """Crew prints read under Settings > Crew rules (the crew changes' turns when the set has none)."""
    from rstools.berthing import splitcrew
    try:
        return bool(splitcrew.load_crew(None).read)
    except (OSError, ValueError):
        return False


def _lacking(c: Check, s: TimetableSet, before: Optional[TimetableSet]) -> List[str]:
    """What check `c` has not got yet from the set and `before`, its earlier timetable's set."""
    from rstools.ttset import FILES
    label = dict(FILES)
    out = [label[k] for k in c.needs if not s.files(k)]
    if c.earlier and before is None:
        out.append("an earlier timetable set")
    elif c.earlier and before is not None and not before.xmls:
        out.append(f"{before.name}'s Attune XML")
    if c.key == "crew-changes" and not (before is not None and before.crew_prints) and not _crew_read():
        out.append("its crew prints" if before is None else f"{before.name}'s crew prints")
    return out


def needs_text(s: TimetableSet, before: Optional[TimetableSet] = None) -> str:
    """Which of the set's chosen checks can run with the files it has, and what each of the others is waiting for
    (`before`: its earlier timetable's set), in words (the Timetables page's Checks card). Check by check: one list
    of every file read as if all of them were needed (UXW-4)."""
    keys = chosen(s)
    if not keys:
        return "Tick at least one check."
    ready, waiting = [], []
    for c, (name, needs, runner) in zip([c for c in CHECKS if c.key in keys], steps(s, before)):
        if runner is not None:
            ready.append(name)
        else:                              # (none missing: a check that takes one XML has two)
            waiting.append(f"{name} ({', '.join(_lacking(c, s, before)) or needs})")
    if not waiting:
        return "Every ticked check has the files it needs."
    return ((f"Can run now: {', '.join(ready)}." if ready else "None of the ticked checks can run yet.")
            + f"\nLeft out until their files are chosen: {'; '.join(waiting)}.")


def steps(s: TimetableSet, earlier: Optional[TimetableSet], keys=None) -> List[Tuple[str, str, Optional[Runner]]]:
    """(check, what it needs when it cannot run, its runner or None) in the order they run: the checks `keys`
    (None: those chosen for the set)."""
    xml = bool(s.xmls)
    before = earlier is not None and bool(earlier.xmls)
    one = len(s.xmls) == 1 and len(s.vpts) == 1
    want = set(chosen(s) if keys is None else keys)
    nextday = _NextDay()
    every = [
        ("Date splits", "an Attune XML", _date_splits if xml else None),
        ("Merge check", "an Attune XML", _merges if xml else None),
        ("Section 4 check", "an Attune XML and the Section 4 PDFs", _section4 if xml and s.section4 else None),
        ("Associations", "one Attune XML, its VPT and the associations tracker",
         _associations if one and s.trackers else None),
        ("Change summary", "an Attune XML here and in the earlier timetable set",
         _change_summary if xml and before else None),
        ("Crew changes", "an earlier timetable set with an Attune XML and crew prints (in that set, or read "
                         "under Settings > Crew rules)",
         _crew_changes if xml and before and earlier is not None
         and (earlier.crew_prints or ("crew-changes" in want and _crew_read())) else None),
        ("RSID check", "a VPT", _rsids if s.vpts else None),
        ("Next-day workings", "an Attune XML", nextday.workings if xml else None),
        ("Berthing rules", "an Attune XML", nextday.rules if xml else None),
        ("Missing activities", "an Attune XML", nextday.activities if xml else None),
        ("TPR check", "an Attune XML and the route TPRs", _tprs if xml and s.tprs else None),
        ("Crew print check", "an Attune XML and its crew prints", _crew_prints if xml and s.crew_prints else None),
    ]
    return [step for c, step in zip(CHECKS, every) if c.key in want]


def cannot_run(s: TimetableSet, earlier: Optional[TimetableSet], keys=None) -> str:
    """Why nothing can be checked: none of the chosen checks has its files ('' when at least one has)."""
    todo = steps(s, earlier, keys)
    if any(runner is not None for _n, _w, runner in todo):
        return ""
    if not todo:
        return "Tick at least one check."
    if not any(s.files(k) for c in CHECKS for k in c.needs):
        return f"{s.name} has no files yet, so there is nothing to check. Add its Attune XML first."
    return (f"None of the checks chosen for {s.name} has the files it needs.\n"
            + "\n".join(f"{n}: needs {w}." for n, w, _r in todo))


def run(s: TimetableSet, earlier: Optional[TimetableSet], out_dir: str = "", log: Log = lambda m: None,
        progress: Progress = lambda f, m: None, stop: Callable[[], bool] = lambda: False,
        today: Optional[_dt.date] = None, keys=None) -> Checked:
    """Run every chosen check (`keys`, None: those chosen for the set) the set allows into a new folder in `out_dir`
    ('May 27 Proof 1 – checks 16-12-2026'), then write the checklist there. A check that fails is noted in the
    checklist; Stop ends the run, and the checklist lists what was done and what was not (nothing, and no folder,
    when nothing had been done). SetError, and no folder, when no chosen check has its files."""
    from rstools import cancel, errorlog
    from rstools.errors import own_words
    from rstools.fsutil import output_folder, safe_stem, unique_stem
    from rstools.ttset import SetError
    problem = cannot_run(s, earlier, keys)
    if problem:
        raise SetError(problem)
    base = output_folder(out_dir)
    day = (today or _dt.date.today()).strftime("%d-%m-%Y")
    folder = os.path.join(base, unique_stem(base, safe_stem(f"{s.name} – checks {day}"), ("",)))
    os.makedirs(folder, exist_ok=True)
    todo = steps(s, earlier, keys)
    out: List[Outcome] = []
    ended = False
    for i, (name, needs, runner) in enumerate(todo):
        if runner is None:
            out.append(Outcome(name, NOT_RUN, f"Needs {needs}."))
            continue
        if ended or stop():
            ended = True
            out.append(Outcome(name, NOT_RUN, "Stopped before it ran.", stopped=True))
            continue
        try:
            with cancel.held():                # (a Stop ends the check: the checklist is still written)
                progress(i / len(todo), f"{name}...")
                log(f"{name}...")
                got = Found(*runner(s, earlier, folder, log))
            out.append(Outcome(name, NOTHING if got.nothing else DONE, got.text, got.path, got.look))
        except cancel.Cancelled:
            ended = True
            out.append(Outcome(name, NOT_RUN, "Stopped before it finished.", stopped=True))
        except Exception as exc:              # one check's fault is noted and the others still run
            text = str(exc) if isinstance(exc, own_words()) else errorlog.describe(exc)
            out.append(Outcome(name, FAILED, text))
    if ended and not os.listdir(folder):       # (stopped before anything was saved: nothing is left behind)
        os.rmdir(folder)
        cancel.check()
        raise cancel.Cancelled()
    with cancel.finishing():                   # (the checklist of what was done is written whatever happens now)
        progress(0.97, "Writing the checklist...")
        checklist = write_checklist(folder, s, earlier, out)
        progress(1.0, "Done")
    return Checked(folder, checklist, out)


def write_checklist(folder: str, s: TimetableSet, earlier: Optional[TimetableSet], out: Sequence[Outcome]) -> str:
    from rstools import summarysheet
    from rstools.fsutil import clean_cell
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    wb = new_workbook()
    fills = {i: {DONE: "ok", NOTHING: "review", FAILED: "bad", NOT_RUN: "review"}[o.state]
             for i, o in enumerate(out)}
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
