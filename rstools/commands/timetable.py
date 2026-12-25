"""The Timing Tools commands: timetable, section4, associations, changes-sheet, timetable-work and
timetable-set."""

import argparse
import os
import sys

from rstools.run_texts import warned
from rstools.commands.base import _fail, _local_out, _operators, _parser
from rstools.naming import plural

RETIRED_REFERENCES = ("--base-prints", "--base-list")     # timetable --reference, up to 5.0.47


def timetable_cli(argv):
    ap = _parser(prog="TrainPlanningTools timetable", description="Timing Tools")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--gtr", help="GTR timetable check workbook (compared with --nr)")
    g.add_argument("--prints", nargs="+", help="original train prints (PDF or Word) or Attune VPT exports "
                                               "(compared with --vs)")
    g.add_argument("--lists", help="original Attune train list export (compared with --vs)")
    g.add_argument("--reference", nargs="+", metavar="FILE",
                   help="Attune Single Train Report prints, or one Attune train list, as the reference for the "
                        "timetable in --check")
    for old in RETIRED_REFERENCES:            # (their names up to 5.0.47: they still work and say so)
        g.add_argument(old, nargs="+", help=argparse.SUPPRESS)
    g.add_argument("--tpr", nargs="+", help="original Timetable Planning Rules PDFs (compared with --vs-tpr)")
    g.add_argument("--tpr-check", metavar="XML", help="check an Attune XML against the Timetable Planning Rules "
                                                      "(headways, and BPLAN's running times) in --tpr-pdf")
    ap.add_argument("--check", help="timetable workbook (GTR or Network Rail layout) to check")
    ap.add_argument("--nr", help="Network Rail timetable workbook (the reference)")
    ap.add_argument("--vs", nargs="+", help="updated train prints or train list")
    ap.add_argument("--s4", nargs="+", default=[], help="original Section 4 PDFs, compared with --vs-s4")
    ap.add_argument("--vs-s4", nargs="+", default=[], help="updated Section 4 PDFs, compared with --s4")
    ap.add_argument("--vs-tpr", nargs="+", default=[], help="updated TPR PDFs, compared with --tpr")
    ap.add_argument("--tpr-pdf", nargs="+", default=[], help="route TPR PDFs for --tpr-check")
    ap.add_argument("--station-checks", action="store_true",
                    help="with --tpr-check: turnarounds below the TPRs' minimum, platforms re-occupied sooner than "
                         "their margin and trains longer than their platform as well")
    ap.add_argument("--highlight-pdfs", action="store_true",
                    help="with --s4 / --vs-s4 or --tpr / --vs-tpr: also save the PDFs with the changes highlighted")
    ap.add_argument("--passenger-only", action="store_true",
                    help="train prints: leave out passing times and calls without a public time (for prints where "
                         "one side does not show the intermediate timing points)")
    ap.add_argument("--name", default="", help="output name (default chosen from the inputs)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--format", choices=["xlsx", "pdf", "docx"], default="xlsx", help="output format")
    argv = list(argv)
    flags = {x.split("=", 1)[0] for x in argv if x.startswith("--")}      # '--s4 A.pdf' or '--s4=A.pdf'
    if "--s4" in flags and "--vs-s4" in flags and not flags & {"--gtr", "--prints", "--lists", "--reference", "--tpr",
                                                               *RETIRED_REFERENCES}:
        argv.append("--s4-compare")               # --s4 OLD --vs-s4 NEW: the Section 4 comparison
    g.add_argument("--s4-compare", action="store_true", help=argparse.SUPPRESS)
    a = _local_out(ap, ap.parse_args(argv))
    if a.vs_s4 and not a.s4_compare:
        ap.error("--vs-s4 needs --s4 (the original Section 4 PDFs) and no other comparison")
    if a.vs_tpr and not a.tpr:
        ap.error("--vs-tpr is used with --tpr")
    if a.s4 and not a.s4_compare:
        ap.error("--s4 is used with --vs-s4 (the Section 4 check of an XML is the section4 command)")
    if a.highlight_pdfs and not (a.s4_compare or a.tpr):
        ap.error("--highlight-pdfs is used with --s4 / --vs-s4 or --tpr / --vs-tpr")
    if a.passenger_only and not a.prints:
        ap.error("--passenger-only is used with --prints")
    for old in RETIRED_REFERENCES:
        given = getattr(a, old[2:].replace("-", "_"))
        if given:
            a.reference = given
            print(f"Note: {old} is now --reference. The old name still works for now.", file=sys.stderr)
    if a.check and not a.reference:
        ap.error("--check is used with --reference")
    if a.nr and not a.gtr:
        ap.error("--nr is used with --gtr")
    if a.vs and not (a.prints or a.lists):
        ap.error("--vs is used with --prints or --lists")
    if a.tpr_pdf and not a.tpr_check:
        ap.error("--tpr-pdf is used with --tpr-check")
    if a.tpr_check and not a.tpr_pdf:
        ap.error("--tpr-check needs the route TPR PDFs after --tpr-pdf")
    if a.station_checks and not a.tpr_check:
        ap.error("--station-checks is used with --tpr-check")
    if a.tpr_check:
        mode, first, second = "tprcheck", [a.tpr_check], a.tpr_pdf
    elif a.s4_compare:
        mode, first, second = "s4docs", a.s4, a.vs_s4
    elif a.tpr:
        mode, first, second = "tprs", a.tpr, a.vs_tpr
    elif a.gtr:
        mode, first, second = "timetables", [a.gtr], [a.nr] if a.nr else []
    elif a.reference:
        mode, first, second = "print_tt", a.reference, [a.check] if a.check else []
    else:
        mode, first, second = ("prints", a.prints, a.vs or []) if a.prints else ("lists", [a.lists], a.vs or [])
    if not second:
        ap.error("--nr is needed with --gtr, --vs with --prints / --lists, --check with "
                 "--reference, and --vs-tpr with --tpr")
    if mode == "lists" and len(second) > 1:      # one train list on each side: a second one was dropped silently
        ap.error("--lists compares one train list with one other: give a single file after --vs")
    from rstools.fsutil import output_folder
    from rstools.timetable.engine import run
    try:
        res = run(mode, first, second, output_folder(a.out), a.name, a.format, log=print,
                  passenger_only=a.passenger_only, highlight_pdfs=a.highlight_pdfs,
                  station_checks=a.station_checks)
    except Exception as exc:                 # the readers' and engine's own messages; anything else is logged
        _fail(exc)
    for line in res.lines + ([res.summary] if res.summary else []):
        print(line)
    print("Saved:", res.path)


def section4_cli(argv):
    """`section4`: the Section 4 possession check of an Attune XML."""
    ap = _parser(prog="TrainPlanningTools section4",
                                 description="Section 4 check: every train in a Section 4 possession window, with "
                                             "the clashes, the trains the remarks exempt and those not checked")
    ap.add_argument("--xml", required=True, help="the Attune XML to check")
    ap.add_argument("--pdf", nargs="+", default=[], metavar="PDF",
                    help="Network Rail Section 4 PDFs (default: the Section 4 rule set in use)")
    ap.add_argument("--vpt", metavar="VPT", help="a VPT of the same plan, whose running lines settle clashes "
                                                 "where only some lines are blocked")
    ap.add_argument("--other-vpt", nargs="+", default=[], metavar="FILE",
                    help="other operators' VPTs (preferred) or Attune Single Train Report (F3) prints "
                         "(.pdf / .docx), whose trains are checked too")
    ap.add_argument("--name", default="", help="output name (default chosen from the XML)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--format", choices=["xlsx", "pdf", "docx"], default="xlsx", help="output format")
    a = _local_out(ap, ap.parse_args(argv))
    _check_s4_files(ap, a.xml, a.pdf, a.vpt, a.other_vpt)
    _run_section4(a)


OTHER_PRINTS = (".pdf", ".docx", ".docm")      # an other operator's F3 print (an Attune VPT is the other kind)


def _other_ok(path: str) -> bool:
    """An other operator's file for the Section 4 check: an Attune VPT export, or a train print (PDF / Word) -
    whether it is an Attune Single Train Report is checked when it is read."""
    from rstools.timetable.vpt import is_vpt
    return os.path.isfile(path) and (is_vpt(path) or path.lower().endswith(OTHER_PRINTS))


def _check_s4_files(ap, xml: str, pdfs, vpt, others):
    """The Section 4 check's files, checked before any is read: each must exist, the Section 4 documents must be
    PDFs, --vpt a VPT export and --other-vpt VPTs or F3 prints. A problem is a usage error (exit code 2)."""
    missing = [p for p in [xml, *pdfs, *([vpt] if vpt else []), *others] if not os.path.isfile(p)]
    if missing:
        ap.error("these files could not be found: " + ", ".join(missing))
    not_pdf = [p for p in pdfs if not p.lower().endswith(".pdf")]
    if not_pdf:
        ap.error("--pdf takes Section 4 PDF files: " + ", ".join(not_pdf))
    from rstools.timetable.vpt import is_vpt
    bad = [p for p in ([vpt] if vpt else []) if not is_vpt(p)] + [p for p in others if not _other_ok(p)]
    if bad:
        ap.error("these are not Attune VPT exports (.vpt) or F3 prints (.pdf / .docx / .docm): " + ", ".join(bad))


def _section4_cli(a):
    """Run the Section 4 check and print its summary. Its files have been checked already; the check's own errors
    (Section4Error, TimetableRunError) are raised for the command to report (_run_section4)."""
    from rstools.fsutil import output_folder
    from rstools.timetable.section4 import run_check
    path, res, st, _start = run_check(a.xml, a.pdf, output_folder(a.out), a.name, a.format, log=print,
                                      vpt=a.vpt or "", others=a.other_vpt)
    for w in st.warnings + res.warnings:
        print(warned(w))
    print(f"{plural(res.trains, 'train')} in a possession window; {plural(len(res.clashes), 'clash')}, "
          f"{len(res.exempt):,} lifted by the remarks, {plural(len(res.skipped), 'train')} not checked"
          + (f"; {res.by_line:,} settled by the VPT's running lines" if res.by_line else ""))
    print("Saved:", path)


def _run_section4(a):
    """The Section 4 check from a command: a failure ends the run with an Error: line and exit code 1."""
    try:
        _section4_cli(a)
    except Exception as exc:                 # the check's own messages; anything else is logged
        _fail(exc)


def associations_cli(argv):
    ap = _parser(prog="TrainPlanningTools associations",
                 description="Check a timetable's en-route passenger attaches and detaches against the associations "
                             "tracker: what is new, removed or changed in TPS, the RSIDs of those trains, and the "
                             "dwells their splits need. Saves the next tracker, with every issue flagged on it")
    ap.add_argument("--base", required=True, help="the associations tracker to compare with (.xlsx: the SX, SO and "
                                                  "Sun tabs and the SN RSID Plan, or the last run's output)")
    ap.add_argument("--xml", required=True, help="the new timetable's Attune XML, with its unit diagrams")
    ap.add_argument("--vpt", required=True, help="the same plan's Attune VPT export (the RSIDs)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    for flag, path, ends in (("--base", a.base, (".xlsx", ".xlsm")), ("--xml", a.xml, (".xml",)),
                             ("--vpt", a.vpt, (".vpt",))):
        if not os.path.isfile(path):
            ap.error(f"{flag}: this file could not be found: {path}")
        if not path.lower().endswith(ends):
            ap.error(f"{flag} takes {' or '.join(ends)} files, not {os.path.basename(path)}")
    from rstools.associations.engine import run
    from rstools.associations.find import AssociationsError
    try:
        res = run(a.base, a.xml, a.vpt, a.out, a.name, log=print)
    except AssociationsError as exc:
        _fail(exc)
    print(res.summary)


def changes_sheet_cli(argv):
    from rstools.trackmap.operators import ORDER
    ap = _parser(prog="TrainPlanningTools changes-sheet",
                 description="Make a changes sheet, once called the TOVR sheet (SX, Sat and Sun tabs: TID, days, "
                             "time, from, to and the alteration in the planners' words) from Attune's changes report "
                             "printed to PDF. A train split by its days is one row, and so is a day merge (a train "
                             "cancelled and another extended over its days)")
    ap.add_argument("--report", required=True, help="Attune's changes report, printed to PDF")
    ap.add_argument("--vpt", default="", help="the same plan's Attune VPT export (optional): more detail, and every "
                                              "train in it checked for an entry")
    ap.add_argument("--xml", default="", help="the same plan's Attune XML (optional): each train's operator, from "
                                              "the units that work it, for --operators")
    ap.add_argument("--operators", default="", help="with --xml, the operators to show, separated by commas: "
                                                    + ", ".join(ORDER) + " (default: every one)")
    ap.add_argument("--operator-column", action="store_true", help="with --xml, an Operator column after Other "
                                                                   "information (on a tracker, in its own Operator "
                                                                   "column if it has one)")
    ap.add_argument("--previous", nargs="+", default=[], help="the plan Network Rail already have (optional: one or "
                                                              "more of its Attune XML, VPT, train prints or CIF): "
                                                              "trains changed back to it are listed")
    ap.add_argument("--trains", default="", help="a list of the trains meant to change (optional: .xlsx, .xlsm, "
                                                 ".csv, .txt or a .vpt of them): each checked for a row on the sheet "
                                                 "and, with --xml or --vpt, for a place in Attune")
    ap.add_argument("--tracker", default="", help="a tracker (.xlsx) to add the changes to (optional): saved as a "
                                                  "copy with the rows added; nothing on it is changed or removed")
    ap.add_argument("--other", default="", help="your own words for every row's Other information (optional), "
                                                "e.g. the bid's name")
    ap.add_argument("--merge-hours", action="store_true", help="put trains with the same change at a standard "
                                                               "interval (three or more) on one row")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    ops = [w.strip() for w in a.operators.split(",") if w.strip()]
    unknown = [w for w in ops if w.casefold() not in {o.casefold() for o in ORDER}]
    if unknown:
        ap.error(f"--operators: not a GTR operator: {', '.join(unknown)} (choose from {', '.join(ORDER)})")
    if ops and not a.xml:
        ap.error("--operators needs --xml (the plan's Attune XML tells each train's operator)")
    if a.operator_column and not a.xml:
        ap.error("--operator-column needs --xml (the plan's Attune XML tells each train's operator)")
    if a.previous and not (a.vpt or a.xml):
        ap.error("--previous needs --vpt or --xml (the plan now, to compare with the previous one)")
    for flag, path, ends in (("--report", a.report, (".pdf",)), ("--vpt", a.vpt, (".vpt",)),
                             ("--xml", a.xml, (".xml",)),
                             ("--trains", a.trains, (".xlsx", ".xlsm", ".csv", ".txt", ".vpt")),
                             ("--tracker", a.tracker, (".xlsx",)),
                             *(("--previous", p, (".xml", ".vpt", ".pdf", ".docx", ".docm", ".cif", ".mca"))
                               for p in a.previous)):
        if not path:
            continue
        if not os.path.isfile(path):
            ap.error(f"{flag}: this file could not be found: {path}")
        if not path.lower().endswith(ends):
            ap.error(f"{flag} takes {' or '.join(ends)} files, not {os.path.basename(path)}")
    from rstools.timetable.tovr import TovrError, run
    chosen = [o for o in ORDER if o.casefold() in {w.casefold() for w in ops}]
    try:
        res = run(a.report, a.vpt, a.out, a.name, log=print, tracker=a.tracker, merge=a.merge_hours,
                  other=a.other, xml=a.xml, operators=chosen, trains=a.trains, previous=a.previous,
                  operator_column=a.operator_column)
    except TovrError as exc:
        _fail(exc)
    print(res.summary)


def schedule_check_cli(argv):
    ap = _parser(prog="TrainPlanningTools schedule-check",
                 description="Check an Attune XML against Network Rail's own timetable (its SCHEDULE file) on one "
                             "date, and save a workbook of the trains only one of them has and the times, "
                             "platforms, stops and routes that differ")
    ap.add_argument("--xml", nargs="+", required=True, help="the timetable's LTP Attune XML, with any STP XMLs of it")
    ap.add_argument("--schedule", default="", help="Network Rail's SCHEDULE file (.json.gz; default: the one Live "
                                                   "trains keeps on this PC)")
    ap.add_argument("--date", default="", help="the date to compare, e.g. 2027-01-13 (default: the first Wednesday "
                                               "both cover; none before the SCHEDULE file's own date)")
    ap.add_argument("--stp", action="store_true", help="include short-term (STP) changes and cancellations on both "
                                                       "sides (default: the long-term timetables)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    for paths, exts, what in ((a.xml, (".xml",), "an Attune XML"),
                              ([a.schedule] if a.schedule else [], (".gz", ".json"), "a SCHEDULE file")):
        for path in paths:
            if not path.lower().endswith(exts):
                ap.error(f"{os.path.basename(path)} is not {what} ({' / '.join(exts)})")
            if not os.path.isfile(path):
                ap.error(f"this file could not be found: {path}")
    day = None
    if a.date:
        from rstools.statspack.period import PeriodError, parse_date
        try:
            day = parse_date(a.date, "date")
        except PeriodError as exc:
            ap.error(f"--date: {exc}")
    from rstools import schedulecheck
    try:
        res = schedulecheck.run(a.xml, a.out, a.schedule, day, a.stp, a.name, log=print)
    except schedulecheck.ScheduleCheckError as exc:
        _fail(exc)
    print(res.summary)
    print(f"Saved {res.path}")


def timetable_work_cli(argv):
    ap = _parser(prog="TrainPlanningTools timetable-work",
                 description="Save a workbook of how much work each timetable change was: for timetables in date "
                             "order, the trains, unit diagrams and crew turns changed from one to the next (split "
                             "versions counted as changes), each change's share of the timetable and its work against "
                             "the change before")
    ap.add_argument("xml", nargs="+", help="the timetables' Attune XMLs (LTP exports, any order), with any STP XMLs")
    ap.add_argument("--prints", nargs="+", default=[], help="TRENT crew prints (Word), each put with the "
                                                            "timetable its turns' dates fall in")
    ap.add_argument("--periods", nargs="+", default=[], help="schemes or periods whose STP work to count, each "
                    "\"NAME: DD/MM/YYYY-DD/MM/YYYY\"")
    ap.add_argument("--weights", default="", help="weights for one overall figure, e.g. trains=1,diagrams=4,crew=3 "
                                                  "(default: none, each area on its own)")
    ap.add_argument("--rework", action="store_true", help="also set each proof of a timetable against the one before: "
                    "XMLs with the same dates are its proofs, in the order they were exported")
    ap.add_argument("--cut-off", nargs="+", default=[], metavar="DD/MM/YYYY", help="also count the changes made after "
                    "this date, from the last proof exported on or before it (one for each timetable)")
    ap.add_argument("--operators", default="", help="only these operators' diagrams, e.g. SNGX,TLGN (SNGX, TLGN, "
                    "Other; default: all)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    ops = _operators(ap, a.operators)
    for paths, exts, what in ((a.xml, (".xml",), "an Attune XML"), (a.prints, (".docx", ".docm"), "a crew print")):
        for path in paths:
            if not path.lower().endswith(exts):
                ap.error(f"{os.path.basename(path)} is not {what} ({exts[0]})")
            if not os.path.isfile(path):
                ap.error(f"this file could not be found: {path}")
    from rstools import workload
    try:
        workload.parse_weights(a.weights)
        workload.parse_periods(a.periods)
        cutoffs = "; ".join(a.cut_off)
        workload.parse_cutoffs(cutoffs)
    except workload.WorkError as exc:
        ap.error(str(exc))
    try:
        res = workload.run(a.xml, a.out, a.name, a.prints, a.periods, a.weights, ops, log=print,
                           rework=a.rework, cutoffs=cutoffs)
    except workload.WorkError as exc:
        _fail(exc)
    print(res.summary)
    print(f"Saved {res.path}")


TT_SET_OPTIONS = (("xmls", "--xml"), ("stp_xmls", "--stp-xml"), ("vpts", "--vpt"), ("trent", "--trent"),
                  ("crew_prints", "--crew-prints"), ("compendiums", "--compendiums"), ("cwns", "--cwn"),
                  ("loadings", "--loadings"), ("section4", "--section4"), ("tprs", "--tpr"),
                  ("trackers", "--tracker"), ("workings", "--platform-workings"),
                  ("charts", "--berthing-chart"), ("changes", "--changes-report"))


def timetable_set_cli(argv):
    ap = _parser(prog="TrainPlanningTools timetable-set",
                 description="Timetable sets: a period's files chosen once, and its date split parts worked out "
                             "once (kept in the data folder's timetable_sets.json)")
    sub = ap.add_subparsers(dest="action", required=True)
    sub.add_parser("list", help="the sets, with their date split parts")
    save = sub.add_parser("save", help="make a set, or change the files of one (the files given replace that kind's)")
    save.add_argument("name", help="the set's name, e.g. 'May 27 Proof 1'")
    from rstools import ttset
    labels = dict(ttset.FILES)
    for key, flag in TT_SET_OPTIONS:
        save.add_argument(flag, nargs="+", default=None, help=labels[key])
    save.add_argument("--earlier", default=None, help="the set it is compared with ('' for none)")
    save.add_argument("--rename", default="", help="a new name for the set")
    from rstools import checkall
    save.add_argument("--checks", nargs="+", default=None, choices=checkall.KEYS, metavar="CHECK",
                      help="the checks Check everything runs for the set (default: all): " + ", ".join(checkall.KEYS))
    show = sub.add_parser("show", help="a set's files and date split parts")
    show.add_argument("name")
    gone = sub.add_parser("remove", help="forget a set (its files are left as they are)")
    gone.add_argument("name")
    every = sub.add_parser("check", help="check everything for the set: every check its files allow, and a "
                                         "checklist, in a new folder")
    every.add_argument("name")
    every.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    every.add_argument("--checks", nargs="+", default=None, choices=checkall.KEYS, metavar="CHECK",
                       help="these checks this time (default: those chosen for the set)")
    a = ap.parse_args(argv)
    if a.action == "check" and a.out:
        a = _local_out(every, a)
    sets, parts = ttset.load()

    def parts_line(tset) -> str:
        if not tset.xmls and not tset.stp_xmls:
            return "Date split parts: none (no Attune XML)."
        got = ttset.parts_for(tset, parts.get(tset.name))
        parts[tset.name] = got
        from rstools.datesplit import load_names
        text = ttset.parts_text(got, load_names())
        return ("Date split parts: " if text[0].isdecimal() else "") + text[0].upper() + text[1:] + "."

    try:
        if a.action == "list":
            for t in sets:
                n = sum(len(t.files(k)) for k, _l in ttset.FILES)
                held = plural(n, "file") if n else "no files"
                print(f"{t.name}: {held}" + (f", compared with {t.earlier}" if t.earlier else "")
                      + (f"; {ttset.parts_text(parts[t.name])}" if t.name in parts else ""))
            if not sets:
                print("No timetable sets yet: make one with timetable-set save NAME --xml ...")
            return
        said = ""
        if a.action == "check":
            tset = ttset.find(sets, a.name)
            done = checkall.run(tset, ttset.find(sets, tset.earlier) if tset.earlier else None, a.out, log=print,
                                keys=a.checks)
            for o in done.outcomes:
                print(o.line())
            print(done.summary())
            print("Saved:", done.checklist)
            ttset.record_check(tset.name, done.summary(), done.checklist)
            return
        if a.action == "remove":
            sets = ttset.remove(sets, a.name)
            said = f"Removed the timetable set {a.name}: its files are left as they are."
        elif a.action == "save":
            try:
                old = ttset.find(sets, a.name)
            except ttset.SetError:
                old = None
            new = ttset.TimetableSet(a.rename or a.name)
            for key, flag in TT_SET_OPTIONS:
                given = getattr(a, flag.lstrip("-").replace("-", "_"))
                files = [os.path.abspath(p) for p in given] if given is not None else (
                    old.files(key) if old else [])
                for p in files:
                    if given is not None and not os.path.isfile(p):
                        ap.error(f"this file could not be found: {p}")
                setattr(new, key, files)
            new.earlier = a.earlier if a.earlier is not None else (old.earlier if old else "")
            if new.earlier:
                new.earlier = ttset.find(sets, new.earlier).name
            if a.checks is not None:
                checkall.choose(new, a.checks)
            elif old:
                new.left_out, new.added = list(old.left_out), list(old.added)
            sets = ttset.put(sets, new, was=old.name if old else "")
            if old is not None and old.name != new.name:
                parts.pop(old.name, None)
            said = ("Saved" if old else "Made") + f" the timetable set {new.name}.\n{parts_line(new)}"
        else:
            tset = ttset.find(sets, a.name)
            for key, label in ttset.FILES:
                for p in tset.files(key):
                    print(f"{label}: {p}" + ("" if os.path.isfile(p) else " (not found)"))
            if tset.earlier:
                print(f"Compared with: {tset.earlier}")
            names = dict((c.key, c.name) for c in checkall.CHECKS)
            print("Checks: " + (", ".join(names[k] for k in checkall.chosen(tset)) or "none"))
            print(parts_line(tset))
        if not ttset.save(sets, parts):
            raise OSError(f"The timetable sets could not be saved in {ttset.store_path()}.")
        if said:                        # (only once it is so)
            print(said)
    except ttset.SetError as exc:
        _fail(exc)
