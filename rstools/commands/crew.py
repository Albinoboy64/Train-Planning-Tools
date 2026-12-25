"""The crew commands: crew-changes, crew-reliefs, crew-cancellations, crew-check and crew-rules."""

import os
import sys

from rstools.commands.base import _date_span, _fail, _local_out, _operators, _parser


def crew_changes_cli(argv):
    ap = _parser(prog="TrainPlanningTools crew-changes",
                 description="Save a workbook of the changes between two timetables from the crew side, by depot: the "
                             "turns each changed train touches, connections and breaks a retime cuts, sign-on and "
                             "sign-off moved, trains sent where a depot's turns do not go or given a unit type they "
                             "do not use. The turns are the crew prints read under Settings > Crew rules, or --prints")
    ap.add_argument("--old", nargs="+", required=True, help="the earlier timetable's Attune XML (and its STP XMLs)")
    ap.add_argument("--new", nargs="+", required=True, help="the new timetable's Attune XML (and its STP XMLs)")
    ap.add_argument("--prints", nargs="+", default=[], help="TRENT crew prints (Word) of the earlier timetable, "
                                                            "read for this run only")
    ap.add_argument("--put-away", action="store_true", help="also list the crew turns that detach, berth, dispose of "
                    "or immobilise a changed train")
    ap.add_argument("--operators", default="", help="only these operators' diagrams, e.g. SNGX,TLGN (SNGX, TLGN, "
                    "Other; default: all)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    ops = _operators(ap, a.operators)
    for paths, ext, what in ((a.old + a.new, ".xml", "an Attune XML"), (a.prints, ".docx", "a crew print")):
        for path in paths:
            if not path.lower().endswith(ext):
                ap.error(f"{os.path.basename(path)} is not {what} ({ext})")
            if not os.path.isfile(path):
                ap.error(f"this file could not be found: {path}")
    from rstools import crewchanges
    try:
        res = crewchanges.run(a.old, a.new, a.out, a.name, ops, log=print, prints=a.prints, put_away=a.put_away)
    except crewchanges.CrewChangesError as exc:
        _fail(exc)
    print(res.summary)
    print(f"Saved {res.path}")


def crew_reliefs_cli(argv):
    from rstools import crewstands
    ap = _parser(prog="TrainPlanningTools crew-reliefs",
                 description="Save a workbook of where units stand long enough for a crew change at the relief "
                             "points the crew prints give (read under Settings > Crew rules), by station and hour, "
                             "with the walk between the platforms and to the signing-on point (the compendium's "
                             "walking times, else estimated from the map), or how the crew travels there")
    ap.add_argument("--xml", nargs="+", required=True, help="the timetable's Attune XML (and its STP XMLs)")
    ap.add_argument("--days", default="SX", help="the days of the week as a days-run code, e.g. SX, SO, SuO "
                    "(default SX)")
    ap.add_argument("--least", type=int, default=crewstands.LEAST // 60,
                    help=f"the least stand counted, in minutes (default {crewstands.LEAST // 60})")
    ap.add_argument("--operators", default="", help="only these operators' diagrams, e.g. SNGX,TLGN")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    from rstools.days import days_of_code
    weekdays = tuple(sorted(days_of_code(a.days)))
    if not weekdays:
        ap.error("--days: give a days-run code, e.g. SX, SO or SuO")
    if not 1 <= a.least <= 240:
        ap.error("--least: give minutes from 1 to 240")
    for path in a.xml:
        if not path.lower().endswith(".xml"):
            ap.error(f"{os.path.basename(path)} is not an Attune XML (.xml)")
        if not os.path.isfile(path):
            ap.error(f"this file could not be found: {path}")
    try:
        res = crewstands.run(a.xml, a.out, a.name, weekdays, _operators(ap, a.operators), a.least * 60, log=print)
    except crewstands.CrewStandsError as exc:
        _fail(exc)
    print(res.summary)
    print(f"Saved {res.path}")


def crew_cancellations_cli(argv):
    ap = _parser(prog="TrainPlanningTools crew-cancellations",
                 description="Save a workbook of GTR's trains TRUST cancelled for a crew reason (driver, conductor, "
                             "rostering, diagram), from the running record kept while Live trains was on, traced to "
                             "the turns and depots of the crew prints read under Settings > Crew rules, by turn, "
                             "depot, day and hour")
    ap.add_argument("--dates", required=True, help="first and last date, YYYY-MM-DD:YYYY-MM-DD")
    ap.add_argument("--days", default="", help="the days of the week as a days-run code, e.g. SX, SO, SuO "
                    "(default: every day)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    from rstools import crewcancels
    from rstools.days import days_of_code
    dates = _date_span(ap, a.dates, "--dates")
    if dates[0] > dates[1]:
        ap.error("--dates: the dates are the wrong way round: put the earlier date first")
    weekdays = tuple(sorted(days_of_code(a.days))) if a.days else tuple(range(7))
    if not weekdays:
        ap.error("--days: give a days-run code, e.g. SX, SO or SuO")
    try:
        res = crewcancels.run(dates, a.out, a.name, weekdays, log=print)
    except crewcancels.CrewCancelsError as exc:
        _fail(exc)
    print(res.summary)
    print(f"Saved {res.path}")


def crew_check_cli(argv):
    ap = _parser(prog="TrainPlanningTools crew-check",
                 description="Check a timetable's TRENT crew prints against its Attune XML, on the dates both cover, "
                             "and save a workbook of the trains no driver's turn works, and of the trains in the "
                             "prints that are not in the XML or are timed differently there")
    ap.add_argument("--xml", required=True, help="the timetable's LTP Attune XML")
    ap.add_argument("--prints", nargs="+", required=True, help="its TRENT crew prints (Word); trains without a turn "
                    "are looked for only when the drivers' prints are among them")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    for paths, exts, what in (([a.xml], (".xml",), "an Attune XML"), (a.prints, (".docx", ".docm"), "a crew print")):
        for path in paths:
            if not path.lower().endswith(exts):
                ap.error(f"{os.path.basename(path)} is not {what} ({' / '.join(exts)})")
            if not os.path.isfile(path):
                ap.error(f"this file could not be found: {path}")
    from rstools import crewcheck
    try:
        res = crewcheck.run(a.xml, a.prints, a.out, a.name, log=print)
    except crewcheck.CrewCheckError as exc:
        _fail(exc)
    print(res.summary)
    print(f"Saved {res.path}")


def _list_name(name: str) -> str:
    """A rule list's name without what explains it: up to its first colon or bracket ('Taxi times in minutes', not
    'Taxi times in minutes (day 06')."""
    from rstools.crew import compendium
    return compendium.LISTS[name][1].split(": ")[0].split(" (")[0]


def crew_rules_cli(argv):
    ap = _parser(prog="TrainPlanningTools crew-rules",
                 description="Read crew diagram compendiums (Word) into the crew rules lists kept in the data folder "
                             "on this PC (as Settings > Crew rules does), work out the relief points from crew "
                             "prints, or list what is kept")
    ap.add_argument("compendiums", nargs="*", help="the compendium's Word files (the compendium, its taxi times, the "
                                                   "walking times); a compendium only in PDF gives its walking times")
    ap.add_argument("--prints", nargs="+", default=[], help="TRENT crew prints saved as Word: work out the "
                                                            "relief points from them")
    ap.add_argument("--xml", nargs="+", default=[], help="with --prints: the Attune XMLs whose places the relief "
                                                         "points are linked to")
    a = ap.parse_args(argv)
    if a.xml and not a.prints:
        ap.error("--xml goes with --prints")
    for p in a.compendiums + a.prints + a.xml:
        if not os.path.isfile(p):
            ap.error(f"this file could not be found: {p}")
    from rstools.crew import compendium
    if a.prints:
        from rstools.crew import reliefs
        from rstools.crew.prints import PrintError
        try:
            rows, work, turns, said = reliefs.read_prints(a.prints, a.xml, print)
        except (OSError, ValueError, PrintError) as exc:
            print(f"Error: {exc}")
            sys.exit(1)
        from rstools.naming import agree, plural
        worked = len(reliefs.only_worked(work))
        print(f"{said}. The relief points list has "
              f"{plural(len(reliefs.keep('relief_points', rows)), 'row')}; {plural(worked, 'train')} worked "
              f"{agree(worked, 'is', 'are')} kept for the date splits report.")
        reliefs.keep("crew_work", work)
        reliefs.keep("crew_turns", turns)
    if a.compendiums:
        kept, errors = compendium.add(a.compendiums)
        for e in errors:
            print(f"Error: {e}")
        for name, n in kept.items():
            print(f"{_list_name(name)}: {n}")
        if errors and not kept:
            sys.exit(1)
    if a.compendiums or a.prints:
        return
    for name, rows in compendium.load(warn=print).items():
        print(f"{_list_name(name)}: {len(rows) if rows else 'not read'}")
