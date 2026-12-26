"""The CWN commands: comparing two CWNs (no command name), reorder, cwn-split, cwn-build, cwn-periods and
other-trains."""

import os
import sys

from rstools.commands import COMMANDS
from rstools.commands.base import _colour, _fail, _local_out, _parser
from rstools.naming import plural


def cli(argv):
    ap = _parser(
        description="Compare two Carriage Working Notices. Other commands: " + ", ".join(COMMANDS)
        + " (e.g. TrainPlanningTools statspack --help).")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--original", help="original CWN")
    g.add_argument("--previous", help="previously generated comparison CWN (adds a new round)")
    g.add_argument("--original-folder", help="folder of original CWNs (batch: compared with --updated as a folder)")
    ap.add_argument("--updated", required=True, help="updated CWN (or, with --original-folder, folder of updated CWNs)")
    ap.add_argument("--acwn", action="store_true", help="output amended trains only")
    ap.add_argument("--colour", default=None, help="highlight colour: a name (Yellow, \"Light green\", Orange...) "
                                                   "or hex RRGGBB, e.g. FFFF00")
    ap.add_argument("--name", default="", help="output name (default: today's date)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--no-report", action="store_true", help="make no change report")
    ap.add_argument("--keep-links", action="store_true",
                    help="keep the headcode hyperlinks between tabs (output opens more slowly)")
    ap.add_argument("--highlight-only", action="store_true",
                    help="highlight new and changed items only: no previous values, notes or cancelled trains")
    ap.add_argument("--only-changed", action="store_true",
                    help="mark only the words that changed, in bold in a darker shade of the highlight colour, in "
                         "place of filling the whole cell")
    ap.add_argument("--report-format", choices=["xlsx", "pdf", "docx"], default=None,
                    help="change report as Excel (default), PDF or Word")
    ap.add_argument("--exact-text", action="store_true",
                    help="report differences in spacing / punctuation in destinations and notes")
    ap.add_argument("--count-diagrams", action="store_true",
                    help="a change to a unit's diagram number is a change too (19 and 19A are the same diagram)")
    ap.add_argument("--exclude", default="", help="comma-separated categories to strip, e.g. PLATFORM,STOCK")
    ap.add_argument("--days", default="", help="check and output only trains running on these days, separated "
                    "by commas, e.g. MO,FO")
    a = _local_out(ap, ap.parse_args(argv))
    a.colour = _colour(ap, a.colour)
    if a.acwn and a.highlight_only:
        ap.error("--acwn and --highlight-only cannot be used together (an ACWN has only the changed trains)")
    if a.no_report and a.report_format:
        ap.error("--report-format chooses how the change report is saved: leave it out with --no-report")
    a.report_format = a.report_format or "xlsx"
    if a.original_folder:
        extra = [f for f, v in (("--name", a.name), ("--days", a.days)) if v]
        if extra:
            ap.error(f"{', '.join(extra)} cannot be used with --original-folder: each pair is named after its CWNs "
                     "and every day is compared")
        from cwn_compare.batch import BatchError, check_folders
        try:
            check_folders(a.original_folder, a.updated)
        except BatchError as exc:
            ap.error(str(exc))
    from cwn_compare.options import Options
    o = Options()
    unknown = [k for k in filter(None, (x.strip().upper() for x in a.exclude.split(","))) if k not in o.categories]
    if unknown:
        ap.error(f"--exclude: unknown categor{'y' if len(unknown) == 1 else 'ies'} {', '.join(unknown)} "
                 f"(choose from {', '.join(o.categories)})")
    o.mode = "cumulative" if a.previous else "batch" if a.original_folder else "compare"
    o.original = a.previous or a.original or a.original_folder
    o.updated = a.updated
    o.output_type = "acwn" if a.acwn else "highlight" if a.highlight_only else "full"
    o.only_changed = a.only_changed
    if a.colour:
        o.colour = a.colour
    elif a.previous:
        o.colour = "92D050"
    o.output_name = a.name
    o.output_dir = a.out
    o.make_report = not a.no_report
    o.keep_links = a.keep_links
    o.ignore_spacing = not a.exact_text
    o.count_diagrams = a.count_diagrams
    o.report_format = a.report_format
    if a.days:
        from cwn_compare.days import parse_day_list
        try:
            o.days = sorted(parse_day_list(a.days))
        except ValueError as exc:
            ap.error(str(exc))
    for k in o.categories:
        if a.highlight_only:
            o.categories[k]["show_old"] = False
    for k in filter(None, (x.strip().upper() for x in a.exclude.split(","))):
        if k in o.categories:
            o.categories[k] = {"cwn": False, "show_old": False, "report": False}
    if o.mode == "batch":
        from cwn_compare.batch import pair_files, run_batch
        pairs, left, right = pair_files(o.original, o.updated)
        for x in left + right:
            print("Not paired:", x)
        if not pairs:
            print("Error: no CWNs could be paired between the two folders.")
            sys.exit(1)
        bad = []

        def done(n, total, orig, upd, res, err):
            print(f"[{n}/{total}] {os.path.basename(upd)}: "
                  + (f"{plural(res['changes'], 'change')}. Saved: {res['cwn']}" if res else f"Error: {err}"))
            if not res:
                bad.append(upd)
        try:
            run_batch(pairs, o, done)
        except Exception as exc:              # e.g. the output folder could not be made
            _fail(exc)
        sys.exit(1 if bad else 0)
    from cwn_compare.engine import run
    try:
        run(o, log=print)                    # it logs the changes found and where the CWN and report were saved
    except Exception as exc:                 # the CWN reader's and engine's own messages; anything else is logged
        _fail(exc)


def reorder_cli(argv):
    ap = _parser(prog="TrainPlanningTools reorder",
                                 description="Save a copy of a multi-day CWN with each train's day variants in "
                                             "order (MO first ... FO, then SO, Su). Nothing else is changed.")
    ap.add_argument("cwn", help="the multi-day CWN")
    ap.add_argument("--by-time", action="store_true", help="order by departure time first, then by day")
    ap.add_argument("--merge", action="store_true",
                    help="merge a train's variants that are the same apart from their days (e.g. MO + FO = MFO)")
    ap.add_argument("--merge-diagrams", action="store_true",
                    help="with --merge: also when only the diagram numbers differ (each shown with its days)")
    ap.add_argument("--merge-berths", action="store_true",
                    help="with --merge: also when they berth for the same next working (berth day codes combined)")
    ap.add_argument("--merge-berth-diagrams", action="store_true",
                    help="with --merge-berths: also when that next working's diagram number differs")
    ap.add_argument("--name", default="", help="output name")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    a = _local_out(ap, ap.parse_args(argv))
    from cwn_compare.loader import LoadError
    from cwn_compare.reorder import MergeRules, ReorderError, reorder_cwn
    try:
        _reorder_flags(a)                                  # checked before the CWN is read
    except ReorderError as exc:
        ap.error(str(exc))
    try:
        res = reorder_cwn(a.cwn, a.out, a.name, a.by_time, log=print, merge=a.merge,
                          rules=MergeRules(a.merge_diagrams, a.merge_berths, a.merge_berths and a.merge_berth_diagrams))
    except (ReorderError, LoadError) as exc:          # a damaged or non-CWN file: its reader's own message
        _fail(exc)
    if res["trains"]:                                 # (none: the run's log already said so)
        from cwn_compare.stock_jobs import reorder_text
        from cwn_compare.stock_jobs import apart_text
        from rstools.run_texts import on_command_line
        print(reorder_text(res["trains"], res["tabs"], res.get("merged", 0), bool(a.merge))
              + (on_command_line(apart_text(res.get("apart_timings", []), res.get("apart_diagrams", [])))
                 if a.merge else ""))


def _reorder_flags(a):
    """The --merge-* flags checked up front: each one that only refines another needs it, so a flag that would be
    ignored is an error instead. Raises ReorderError (reported by the caller); nothing here ends the process."""
    from cwn_compare.reorder import ReorderError
    if a.merge_berth_diagrams and not a.merge_berths:
        raise ReorderError("--merge-berth-diagrams goes with --merge-berths (and --merge): add them, or leave it out.")
    if (a.merge_diagrams or a.merge_berths) and not a.merge:
        raise ReorderError("--merge-diagrams and --merge-berths go with --merge: add --merge, or leave them out.")


def _own_tabs_flags(ap, only: str = ""):
    """The choices of a CWN's own tabs split by date (cwn-periods --layout own, and cwn-split). `only`: what the help
    says first where they go with that layout alone."""
    from cwn_compare.options import PRESET_COLOURS
    ap.add_argument("--colour", default="", help=only + "the colour changed diagrams are highlighted in: a name ("
                                                 + ", ".join(PRESET_COLOURS) + ") or RRGGBB (default yellow)")
    ap.add_argument("--short-weeks", action="store_true",
                    help=only + "show short weeks (a week or less) and small splits (two weeks or less with 1 "
                         "diagram in 20 or fewer changed) as parts of their own; by default short weeks are "
                         "left out and small splits taken into the part beside them")
    ap.add_argument("--each-split", action="store_true",
                    help=only + "save a copy of the CWN for each part of the date splits the run shows")
    ap.add_argument("--calendar", action="store_true",
                    help=only + "a Calendar tab at the end of each copy, every date in its part's colour")
    ap.add_argument("--only-changed", action="store_true",
                    help=only + "mark only the words that changed in each diagram cell, in bold in a darker shade "
                                "of the colour, in place of filling the whole cell")


def cwn_split_cli(argv):
    """A CWN split by date, by the command's name before 5.0.50: cwn-periods --layout own does it."""
    ap = _parser(prog="TrainPlanningTools cwn-split",
                 description="Now cwn-periods CWN.xlsx --xml PLAN.xml --layout own. This name still works for now: a "
                             "copy of a CWN where each location tab that changes part way through the timetable (a "
                             "date split in the Attune XML's diagrams) has a tab for each part beside it")
    ap.add_argument("cwn", help="the CWN")
    ap.add_argument("--xml", nargs="+", required=True, help="the Attune XML the CWN was made from (and the STP XML)")
    _own_tabs_flags(ap)
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    print("Note: cwn-split is now part of cwn-periods: cwn-periods CWN.xlsx --xml PLAN.xml [--stp STP.xml] --layout "
          "own. This name still works for now.", file=sys.stderr)
    _own_tabs(ap, a, a.cwn, a.xml)


def _own_tabs(ap, a, cwn, xmls):
    """A CWN's own tabs split by the date splits of `xmls`, with the choices of _own_tabs_flags."""
    colour = _colour(ap, a.colour, "FFFF00")
    for path in [cwn, *xmls]:
        if not os.path.isfile(path):
            ap.error(f"this file could not be found: {path}")
    from cwn_compare.datesplit import SplitError, split_cwn
    from rstools.datesplit import load_names
    try:
        res = split_cwn(cwn, xmls, a.out, a.name, colour, load_names(), log=print, short_weeks=a.short_weeks,
                        separate=a.each_split, calendar=a.calendar, only_changed=a.only_changed)
    except SplitError as exc:
        _fail(exc)
    print(res["summary"])
    for w in res["warnings"]:
        print("Warning:", w)
    for n in res.get("notes", []):
        print("Note:", n)


def cwn_check_cli(argv):
    ap = _parser(prog="TrainPlanningTools cwn-check",
                 description="Check a CWN against the Attune XML: the CWN is made again from the XML and the "
                             "differences are listed, less what the XML does not hold")
    ap.add_argument("cwn", help="the CWN (.xlsx) from TRENT")
    ap.add_argument("xml", help="the Attune XML of the same timetable, with its unit diagrams")
    ap.add_argument("--vpt", default="", help="the timetable's VPT: with it, S, C and P are compared as well")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    for path in (a.cwn, a.xml, a.vpt):
        if path and not os.path.isfile(path):
            ap.error(f"this file could not be found: {path}")
    from cwn_compare.xmlcheck import CwnCheckError, run
    try:
        _path, text, _res = run(a.cwn, a.xml, a.vpt, a.out, a.name, log=print)
    except CwnCheckError as exc:
        _fail(exc)
    print(text)


def cwn_build_cli(argv):
    ap = _parser(prog="TrainPlanningTools cwn-build",
                 description="Create a CWN from the Attune XML: a tab for each location with every train that "
                             "starts, calls or passes there, its units, inward working and berths, in TRENT's layout")
    ap.add_argument("xml", help="the Attune XML (its unit diagrams give the units)")
    ap.add_argument("--vpt", default="", help="the timetable's VPT: its activities show where a train reverses, "
                                              "attaches or detaches")
    ap.add_argument("--learn-from", default="", metavar="CWN",
                    help="an earlier CWN made in TRENT: its place names, tabs, route lines, AM column and the "
                         "letters after its diagram numbers are used")
    ap.add_argument("--days", default="SX", choices=("SX", "SO", "SU", "sx", "so", "su"),
                    help="the days the CWN is for (default SX)")
    ap.add_argument("--week", default="", help="the Monday of the week to make it for, YYYY-MM-DD (default the "
                                               "XML's first)")
    ap.add_argument("--title", default="", help="the timetable's name on the cover, e.g. \"SX May 27 Proof 1\"")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    if a.week:                                   # (checked before the XML is read)
        import datetime
        try:
            monday = datetime.date.fromisoformat(a.week)
        except ValueError:
            ap.error(f"--week '{a.week}' is not a date: type it as yyyy-mm-dd, e.g. 2027-05-17")
        if monday.weekday() != 0:
            ap.error(f"--week must be a Monday: {monday:%d/%m/%Y} is a {monday:%A}")
    for path in (a.xml, a.vpt, a.learn_from):
        if path and not os.path.isfile(path):
            ap.error(f"this file could not be found: {path}")
    from cwn_compare.fromxml import BuildError, create_cwn
    try:
        res = create_cwn(a.xml, a.vpt, a.learn_from, a.days, a.week, a.out, a.name, a.title, log=print)
    except BuildError as exc:
        _fail(exc)
    print(res["summary"])
    for w in res["warnings"]:
        print("Warning:", w)


def _refuse(ap, a, why, names):
    """Ends the command with an error on the first of the options `names` that was given."""
    for name in names:
        if getattr(a, name):
            ap.error(f"--{name.replace('_', '-')} {why}")


def cwn_periods_cli(argv):
    ap = _parser(prog="TrainPlanningTools cwn-periods",
                 description="Combine the CWNs of timetable periods: the first period's CWN with each later one's "
                             "changes, added trains and trains that no longer run, compared day by day")
    ap.add_argument("base", help="the first period's CWN (its cover gives the period's name and dates)")
    ap.add_argument("later", nargs="*", help="the CWN of each later period, in date order")
    ap.add_argument("--xml", default="", help="the Attune XML: its date-split parts after the first CWN's week are "
                                             "built from it and laid onto that CWN (in place of later CWNs)")
    ap.add_argument("--vpt", default="", help="with --xml: the timetable's VPT, for reversals, attaching and "
                                             "detaching in the weeks built from the XML")
    ap.add_argument("--all-changes", action="store_true",
                    help="also mark trains that change only where the CWN does not show (from the XML's parts, or "
                         "each period's VPT given with --vpts)")
    ap.add_argument("--vpts", nargs="+", default=[], metavar="VPT",
                    help="with --all-changes and later CWNs: each period's VPT, the first period's first")
    ap.add_argument("--layout", default="merged", choices=("merged", "separate", "own"),
                    help="merged: each period's version under the first one's on one tab (default); separate: a "
                         "tab for each period beside each location tab; own: with --xml, the CWN's own tabs split by "
                         "date, each one a date split changes with a copy for each part beside it")
    ap.add_argument("--stp", default="", metavar="XML", help="with --layout own: the STP XML")
    _own_tabs_flags(ap, "with --layout own: ")
    ap.add_argument("--changes-only", action="store_true",
                    help="separate layout: a period's tab lists only the trains it changes or adds")
    ap.add_argument("--whole-row", action="store_true", help="highlight a changed train's whole rows, not only the "
                                                            "cells that changed")
    ap.add_argument("--no-highlight", action="store_true", help="no highlight colours, only the notes")
    ap.add_argument("--short-notes", action="store_true", help="say what changed in a few words, not in full")
    ap.add_argument("--no-diagrams", action="store_true",
                    help="a change to unit diagram numbers alone is not a change")
    ap.add_argument("--in-order", action="store_true",
                    help="put each train's day variants in order and merge the alike ones first (as reorder)")
    ap.add_argument("--names", nargs="+", default=[], metavar="NAME",
                    help="the periods' names, first period first (default: each cover's)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    if not a.later and not a.xml:
        ap.error("give the later periods' CWNs or --xml")
    if a.later and a.xml:
        ap.error("give either the later periods' CWNs or --xml, not both")
    if a.layout == "own":
        _refuse(ap, a, "does not go with --layout own", ("vpt", "all_changes", "vpts", "changes_only", "whole_row",
                                                         "no_highlight", "short_notes", "no_diagrams", "in_order",
                                                         "names"))
        if not a.xml:
            ap.error("--layout own needs --xml: its diagrams give the date splits")
        _own_tabs(ap, a, a.base, [a.xml, *([a.stp] if a.stp else [])])
        return
    _refuse(ap, a, "needs --layout own", ("stp", "colour", "short_weeks", "each_split", "calendar", "only_changed"))
    if a.all_changes and not a.xml and len(a.vpts) != 1 + len(a.later):
        ap.error("--all-changes with later CWNs needs --vpts with a VPT for each period, the first period's first")
    for path in [a.base, *a.later, *([a.xml] if a.xml else []), *([a.vpt] if a.vpt else []), *a.vpts]:
        if not os.path.isfile(path):
            ap.error(f"this file could not be found: {path}")
    if a.changes_only and a.layout != "separate":
        ap.error("--changes-only needs --layout separate")
    from cwn_compare.periods import PeriodsError, combine
    try:
        res = combine(a.base, a.later, a.names, a.layout, a.changes_only, not a.no_highlight, a.whole_row,
                      not a.no_diagrams, not a.short_notes, a.in_order, out_dir=a.out, name=a.name, log=print,
                      xml_path=a.xml, vpt_path=a.vpt, vpts=a.vpts, all_changes=a.all_changes)
    except PeriodsError as exc:
        _fail(exc)
    print(res["summary"])
    for w in [*res["look"], *res["warnings"]]:
        print("Warning:", w)


def other_trains_cli(argv):
    ap = _parser(prog="TrainPlanningTools other-trains",
                                 description="Save a copy of a CWN or platform workings with other operators' trains "
                                             "added in time order (grey italics, the operator code as the stock). "
                                             "The existing rows are not changed.")
    ap.add_argument("--file", required=True, help="the CWN or platform workings (.xlsx)")
    ap.add_argument("--others", nargs="+", required=True, metavar="FILE",
                    help="other operators' files: Attune XML, VPT, Network Rail CIF or Attune F3 print")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    for path in [a.file, *a.others]:
        if not os.path.isfile(path):
            ap.error(f"this file could not be found: {path}")
    from cwn_compare.other_trains import OtherTrainsError, add_other_trains
    try:
        res = add_other_trains(a.file, a.others, a.out, a.name, log=print)
    except OtherTrainsError as exc:
        _fail(exc)
    print(res.summary)
    for w in res.warnings:
        print("Warning:", w)
    print("Saved:", res.chart)
