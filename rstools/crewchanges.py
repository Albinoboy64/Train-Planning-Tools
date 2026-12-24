"""Timetable changes for crew (stage 9 of the plan to 5.0): the change between two whole timetables from the crew
side, as a workbook a planner passes to the crew diagrammers (`crew-changes` on the command line).

The checks are the date splits report's crew tabs (rstools.berthing.splitcrew), run between the old timetable's
main part and the new one's (splitcrew.TwoParts) in place of between parts of one timetable: the trains retimed at
relief points, the depots and turns each change touches, connections and breaks a retime cuts, sign-on and sign-off
moved, trains sent where a depot's turns do not go, and trains given a unit type a depot's turns do not use. The
crew prints are the ones read under Settings > Crew rules (the old timetable's turns: a new timetable's prints exist
only once its crew work is done). By depot first, so each depot's diagrammer finds their part."""
from __future__ import annotations

import os
import re
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Callable, Dict, List, Sequence, Set

from rstools.plainerror import sentence
from rstools.naming import plural

Log = Callable[[str], None]
Progress = Callable[[float, str], None]


class CrewChangesError(Exception):
    """A plain-words reason the crew changes could not be made."""


@dataclass
class Done:
    path: str
    summary: str
    warnings: List[str] = field(default_factory=list)


def default_name(old: str, new: str) -> str:
    from rstools.fsutil import safe_stem
    a, b = (os.path.splitext(os.path.basename(p))[0] for p in (old, new))
    return safe_stem(f"Crew changes – {a} to {b}")


DEPOT_HEAD = ["Depot", "Turns that work a changed train", "Changed trains worked", "Rules that may break",
              "Trains sent somewhere new", "Trains on a new unit type"]


def depot_rows(turns: Sequence[list], rules: Sequence[list], routes: Sequence[list],
               classes: Sequence[list]) -> List[list]:
    """One row a depot: how many of its turns and trains each check found (the tabs' rows counted)."""
    turned: Dict[str, Set[str]] = defaultdict(set)
    trains: Dict[str, Set[str]] = defaultdict(set)
    for r in turns:                                    # Part, Train, Days, What changed, Turns, Depots
        for t in re.split(r", (?![^(]*\))", str(r[4])):    # (not the comma in 'PRD 3 SX (DVR, prep)')
            depot = t.split(" ")[0]
            turned[depot].add(t)
            trains[depot].add(f"{r[1]} {r[2]}")
    ruled: Dict[str, int] = defaultdict(int)
    for r in rules:                                    # Part, Turn, Train, Days, What may break
        ruled[str(r[1]).split(" ")[0]] += 1
    sent: Dict[str, int] = defaultdict(int)
    for r in routes:                                   # Part, Train, Days, New places, Depots
        for d in str(r[4]).split(", "):
            sent[d] += 1
    typed: Dict[str, int] = defaultdict(int)
    for r in classes:                                  # Part, Train, Days, New type, Was, Depots
        for d in str(r[5]).split(", "):
            typed[d] += 1
    depots = sorted(set(turned) | set(ruled) | set(sent) | set(typed))
    return [[d, len(turned[d]) or None, len(trains[d]) or None, ruled[d] or None, sent[d] or None, typed[d] or None]
            for d in depots if d]


def run(old_paths: Sequence[str], new_paths: Sequence[str], out_dir: str, name: str = "",
        operators: Sequence[str] = (), log: Log = lambda m: None, progress: Progress = lambda f, m: None,
        where=None, prints: Sequence[str] = (), put_away: bool = False) -> Done:
    """Compare two timetables' main parts from the crew side and save the workbook in `out_dir` (a new file, never
    over another). The crew turns: `prints` (TRENT crew prints, Word) read for this run only, else those read under
    Settings > Crew rules (`where`: that folder, default the data folder's). `put_away`: list the turns that detach,
    berth, dispose of or immobilise a changed train too."""
    from rstools import changesummary as CS
    from rstools.berthing import splitcrew as SC
    from rstools.fsutil import clean_cell, output_folder, unique_stem
    from rstools.splitcause import names_for
    from rstools.timetable.xlstyle import add_sheet, new_workbook, save
    if prints:
        from rstools.crew import reliefs
        from rstools.crew.prints import PrintError
        try:
            rows, work, _turns, said = reliefs.read_prints(list(prints), list(old_paths), log)
        except (OSError, ValueError, PrintError) as exc:
            raise CrewChangesError(sentence(exc)) from None
        log(f"Note: {said}.")
        crew = SC.Crew({str(r["TIPLOC"]) for r in rows if r["TIPLOC"]}, work)
    else:
        crew = SC.load_crew(where)
    crew.put_away = put_away
    if not crew.read:
        raise CrewChangesError("No crew prints have been read: read them under Settings > Crew rules > Read crew "
                               "prints... first, or give them for this run." if not prints else
                               "The crew prints given have no trains worked in them.")
    warnings: List[str] = []

    def note(m: str) -> None:
        if m.startswith("Warning:"):
            warnings.append(m)
        log(m)
    progress(0.02, "Reading the earlier timetable...")
    try:
        old = CS.side(old_paths, operators, note)
        progress(0.2, "Reading the new timetable...")
        new = CS.side(new_paths, operators, note)
    except CS.SummaryError as exc:
        raise CrewChangesError(str(exc)) from None
    if not old.main.shown().weekdays() & new.main.shown().weekdays():
        raise CrewChangesError("The two timetables' main parts share no day of the week, so they cannot be "
                               "compared.")
    parts = SC.TwoParts(old.xmls, old.main, new.xmls, new.main, names_for(list(old.xmls) + list(new.xmls)))
    progress(0.4, "Comparing the trains...")
    turns = SC.turn_rows(parts, crew)
    progress(0.6, "Checking the crew turns...")
    rules = SC.rule_rows(parts, crew)
    routes = SC.route_rows(parts, crew)
    classes = SC.class_rows(parts, crew)
    splits = SC.splits_rows(parts, crew)
    ends = SC.ends_rows(parts)
    progress(0.85, "Writing the workbook...")
    wb = new_workbook()

    def sheet(title, heads, rows, widths, heading, text):
        add_sheet(wb, title, heads, [[clean_cell(c) for c in r[1:]] for r in rows], widths, heading=heading,
                  note=text)
    depots = depot_rows(turns, rules, routes, classes)
    add_sheet(wb, "By Depot", DEPOT_HEAD, depots, [10, 18, 16, 14, 16, 16],
              heading=f"Crew changes: {os.path.basename(old_paths[0])} to {os.path.basename(new_paths[0])}",
              note="Each depot whose turns work a train that changes between the two timetables' main parts, with "
                   "how many rows each tab lists for it. The turns are those in the crew prints read under "
                   "Settings > Crew rules.")
    sheet("Crew Turns", ["Train", "Days", "What changed", "Turns that work it", "Depots"], turns, [9, 14, 28, 70, 20],
          "The crew turns each change touches",
          "Each train that changes, with the turns that work it in the crew prints (by headcode, days and time). "
          + SC.marks_note(crew) +
          " Added trains are left out: no turn works them yet.")
    sheet("Crew Rules", ["Turn", "Train", "Days", "What may break"], rules, [30, 9, 14, 90],
          "Crew rules after the change",
          f"Turns that work a retimed train, where the new times cut a connection below "
          f"{SC.SHORT_CONNECTION // 60} minutes or a break below its length, leave a train where it no longer calls, "
          "or move the sign-on or sign-off. Diagram length and break windows are not checked.")
    sheet("Route Knowledge", ["Train", "Days", "New places", "Depots that may not sign them"], routes,
          [9, 14, 60, 30], "Route knowledge",
          "Trains the new timetable sends somewhere new, with the depots whose turns work them and that work no "
          "other train through those places in the earlier timetable, so may not sign the route.")
    sheet("Unit Types", ["Train", "Days", "New unit type", "Was", "Depots that may not know it"], classes,
          [9, 14, 14, 14, 30], "Unit types",
          "Trains given a unit type the depots whose turns work them use on no train in the earlier timetable.")
    sheet("What Splits", ["Trains retimed at relief points", "Formation changes", "Unit type changes",
                          "Next-day workings changed (diagrams)", "Activities changed (diagrams)",
                          "Trains retimed at relief points (headcodes)"], splits, [16, 12, 12, 18, 16, 70],
          "What changes for the crew diagrams",
          "The trains whose times change at a relief point (from the crew prints), trains with another formation "
          "or unit type, and diagrams whose next-day working or activities (CET, wash, fuel...) change.")
    sheet("Unit Starts and Finishes", ["Diagram", "Operator", "Days", "What changes"], ends, [10, 10, 14, 100],
          "Unit starts and finishes",
          "Diagrams whose first departure (prep), last arrival (dispose) or stabling place changes.")
    trains = {r[1] for r in turns}
    text = (f"{plural(len(trains), 'changed train')} worked by {plural(len(depots), 'depot')}"
            if trains else "No train the crew prints' turns work changes")
    found = [plural(len(rules), "turn rule") + " that may break" if rules else "",
             plural(len(routes), "train") + " sent somewhere new" if routes else "",
             plural(len(classes), "train") + " on a new unit type" if classes else ""]
    text += ("; " + ", ".join(f for f in found if f) if any(found) else "") + "."
    from rstools import summarysheet
    summarysheet.add(wb, "What was compared", [
        f"Earlier timetable: {', '.join(os.path.basename(p) for p in old_paths)} (its main part, {old.main.dates()}).",
        f"New timetable: {', '.join(os.path.basename(p) for p in new_paths)} (its main part, {new.main.dates()}).",
        "Operators: " + (", ".join(operators) + "." if operators else "all."),
        ("Crew turns: from the crew prints given for this run: "
         + ", ".join(os.path.basename(p) for p in prints) + "." if prints else
         "Crew turns: from the crew prints read under Settings > Crew rules."),
        "Found: " + text] + [w.removeprefix("Warning: ") for w in warnings])
    folder = output_folder(out_dir)
    stem = unique_stem(folder, name or default_name(old_paths[0], new_paths[0]), (".xlsx",))
    path = os.path.join(folder, stem + ".xlsx")
    save(wb, path, "By Depot")
    progress(1.0, "Done")
    return Done(path, text, warnings)
