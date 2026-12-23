"""Train Planning Tools: the entry point.

Double-click (or run with no arguments) to open the desktop app.
Command-line use (TrainPlanningTools-cli is the console exe, TrainPlanningTools-cli.exe):
    TrainPlanningTools-cli --original OLD.xlsx --updated NEW.xlsx [--acwn] [--name NAME] [--out DIR]
    TrainPlanningTools-cli --previous PREVIOUS_OUTPUT.xlsx --updated NEW.xlsx --colour 92D050
    TrainPlanningTools-cli --original OLD.xlsx --updated NEW.xlsx --days FO   (Friday trains only)
    TrainPlanningTools-cli --original-folder OLD_FOLDER --updated NEW_FOLDER    (every pair of CWNs)
    TrainPlanningTools-cli stationbook --xml PLAN.xml --station "London Kings Cross" [--platforms 10-15]
                                       [--sheets SX,SO,Su] [--book-operator TLGN|SNGX|GTR]
                                       [--merge OTHER_OPERATOR.xml|.vpt|.cif|F3.pdf ...] [--other-operators XC,SE]
    TrainPlanningTools-cli reorder CWN.xlsx [--by-time] [--merge ...] [--name NAME] [--out DIR]  (day variants in order)
    TrainPlanningTools-cli cwn-split CWN.xlsx --xml PLAN.xml [STP.xml] [--colour Yellow]   (a tab for each date split)
    TrainPlanningTools-cli cwn-build PLAN.xml [--vpt PLAN.vpt] [--learn-from EARLIER_CWN.xlsx] [--days SX|SO|SU]
                           [--week YYYY-MM-DD] [--title "SX May 27"] [--name NAME] [--out DIR]  (a CWN from the XML)
    TrainPlanningTools-cli cwn-periods BASE_CWN.xlsx [LATER_CWN.xlsx ... | --xml PLAN.xml [--vpt PLAN.vpt]]
                           [--all-changes [--vpts BASE.vpt LATER.vpt ...]] [--layout merged|separate] [--changes-only]
                           [--whole-row] [--no-highlight] [--short-notes] [--no-diagrams] [--in-order]
                           [--names "SX May 27" ...] [--name NAME] [--out DIR]   (CWNs of timetable periods together)
    TrainPlanningTools-cli date-splits PLAN.xml [STP.xml] [--show-staggers] [--operators SNGX,TLGN]
                           [--tabs trains,crew,...] [--name NAME] [--out DIR]  (date splits, what to check)
    TrainPlanningTools-cli merge-check PLAN.xml [--vpt PLAN.vpt] [--after AFTER.xml] [--any-days]
                           [--operators SNGX,TLGN] [--name NAME] [--out DIR]
                           (weekday versions of diagrams, trains and turns that could merge)
    TrainPlanningTools-cli change-summary --old OLD.xml [OLD_STP.xml] --new NEW.xml [NEW_STP.xml]
                           [--old-tprs ... --new-tprs ...] [--old-s4 ... --new-s4 ...] [--loadings LOADS.xlsx ...]
                           [--reasons-from EARLIER_SUMMARY.docx] [--no-real-running] [--operators SNGX,TLGN]
                           (the changes between two timetables, grouped, as a Word document)
    TrainPlanningTools-cli crew-changes --old OLD.xml [OLD_STP.xml] --new NEW.xml [NEW_STP.xml]
                           [--prints PRINT.docx ...] [--operators SNGX,TLGN]
                           (the changes between two timetables from the crew side, by depot)
    TrainPlanningTools-cli timetable-work OLD.xml NEW.xml [NEWER.xml ...] [STP.xml ...] [--prints PRINT.docx ...]
                           [--periods "NAME: DD/MM/YYYY-DD/MM/YYYY" ...] [--weights trains=1,diagrams=4,crew=3]
                           (how much work each timetable change was, against the change before)
    TrainPlanningTools-cli rsid-check PLAN.vpt|RSIDS.csv [--earlier EARLIER.vpt]
                           (every passenger train's RSID against GTR's RSID rules)
    TrainPlanningTools-cli crew-reliefs --xml PLAN.xml [STP.xml] [--days SX] [--least 5] [--operators SNGX,TLGN]
                           (where units stand long enough for a crew change, with the walks)
    TrainPlanningTools-cli crew-cancellations --dates FIRST:LAST [--days SX]
                           (trains cancelled for a crew reason, by turn and depot)
    TrainPlanningTools-cli change-check --summary SUMMARY.docx --old OLD.xml --new NEW.xml
                           --before FIRST:LAST --after FIRST:LAST [--days SX] [--source both|hsp|live]
                           (whether the changes a change summary gives reasons for worked, as a Word document)
    TrainPlanningTools-cli berthing --xml LTP.xml [STP.xml] --layout CHART.xlsx [--issue "Proof 1"]
    TrainPlanningTools-cli berthing --chart CHART.xlsx --original OLD.xml --updated NEW.xml [--colour "Light green"]
    TrainPlanningTools-cli berthing --compare OLD_CHART.xlsx NEW_CHART.xlsx [--colour Orange]
    TrainPlanningTools-cli berthing --blank [--operator TLGN] [--xml LTP.xml] [--leave-out ...] [--add ...]
    TrainPlanningTools-cli statspack --xml PLAN.xml --trent VehicleLayout29.docx [--days MO,TO]
                                     [--output totals_days|totals|days]
    TrainPlanningTools-cli statspack --trent "LTP_VL29.docx;STP_VL29.docx" --unit-reports washes,depots,captive
    TrainPlanningTools-cli statspack --xml NEW.xml --trent NEW.docx --old-xml OLD.xml --old-trent OLD.docx
    TrainPlanningTools-cli statspack --old-pack OLD.xlsx --new-pack NEW.xlsx
    TrainPlanningTools-cli statspack --xml PLAN.xml --trent VL29.docx --capacity-group 1W --between 07:00-10:00
                                     --at "London Victoria"
    TrainPlanningTools-cli statspack --xml PLAN.xml --trent VL29.docx --capacity-from Brighton
                                     --capacity-to "London Victoria" --no-standing
    TrainPlanningTools-cli timetable --gtr GTR.xlsx --nr NR.xlsx [--format xlsx|pdf|docx]
    TrainPlanningTools-cli timetable --prints OLD.pdf [OLD2.pdf ...] --vs NEW.pdf [NEW2.docx ...] [--passenger-only]
    TrainPlanningTools-cli timetable --prints OLD.vpt --vs NEW.vpt          (Attune VPT exports, or a VPT with prints)
    TrainPlanningTools-cli timetable --lists OLD.xlsx --vs NEW.xlsx
    TrainPlanningTools-cli timetable --base-prints PRINT.pdf [...] --check TIMETABLE.xlsx
    TrainPlanningTools-cli timetable --base-list ATTUNE_LIST.xlsx --check TIMETABLE.xlsx
    TrainPlanningTools-cli timetable --s4-check PLAN.xml [--s4 SECTION4.pdf ...] [--vpt OURS.vpt]
                                     [--other-vpt OTHER.vpt ...]
    TrainPlanningTools-cli section4 --xml PLAN.xml [--pdf SECTION4.pdf ...] [--vpt OURS.vpt]
                                    [--other-vpt OTHER.vpt ...] [--out DIR] [--name NAME] [--format xlsx|pdf|docx]
    TrainPlanningTools-cli timetable --s4 OLD_S4.pdf [...] --vs-s4 NEW_S4.pdf [...] [--highlight-pdfs]
    TrainPlanningTools-cli timetable --tpr OLD_TPR.pdf [...] --vs-tpr NEW_TPR.pdf [...] [--highlight-pdfs]
    TrainPlanningTools-cli timetable --tpr-check PLAN.xml --tpr-pdf TPR.pdf [...]   (headways and BPLAN running times)
    TrainPlanningTools-cli statspack --xml PLAN.xml --trent VL29.docx --mileage-period timetable|month|custom
    TrainPlanningTools-cli statspack --xml NEW.xml [--old-xml OLD.xml] --timetable-summary   (no TRENT print needed)
    TrainPlanningTools-cli workings-berthing --workings WORKINGS.xlsx [--xml PLAN.xml ...] [--others OTHER.cif ...]
    TrainPlanningTools-cli workings-check WORKINGS.xlsx [--margin MINUTES] [--out DIR] [--name NAME]
    TrainPlanningTools-cli other-trains --file CWN_OR_WORKINGS.xlsx --others OTHER.xml|.vpt|.cif [...]
    TrainPlanningTools-cli associations --base TRACKER.xlsx --xml PLAN.xml --vpt PLAN.vpt [--out DIR] [--name NAME]
    TrainPlanningTools-cli changes-sheet --report CHANGES.pdf [--vpt PLAN.vpt] [--tracker TRACKER.xlsx]
                           [--xml PLAN.xml [--operators Southern,Thameslink] [--operator-column]]
                           [--trains LIST.xlsx] [--previous OLD.xml OLD.vpt ...] [--merge-hours] [--other TEXT]
                           (tovr still works as its name)
    TrainPlanningTools-cli running --from BTN --to VIC --times 0700-1000 --dates 2026-11-02:2026-11-27
                           [--days weekday|saturday|sunday] [--operators GX,SN]   (past running, from HSP)
    TrainPlanningTools-cli delays PLAN.xml --trains "1F23, 2H" --dates 2026-11-02:2026-11-27 [--days SX]
                          [--source both|hsp|live] [--late-daily] [--sections] [--compare FIRST:LAST]
    TrainPlanningTools-cli trains-at PLAN.xml [STP.xml ...] --places "Brighton; HHE" --dates FIRST[:LAST] [--days SX]
                           [--compare NEW.xml ...] [--compare-date DATE] [--real both|hsp|live]
                           (the trains at each location on a date or dates)
    TrainPlanningTools-cli crowding --xml PLAN.xml --loadings LOADINGS.xlsx [...] [--days SX]
                           [--source live|hsp|both|none] [--running FIRST:LAST] [--tpr TPR.pdf ...]
                           (the worst trains for crowding and delays, with fixes to consider)
    TrainPlanningTools-cli robustness --check turnarounds|connections|platforms|replay|crew --xml PLAN.xml
                           [--new NEW.xml ...] [--source live|hsp|both] [--running FIRST:LAST] [--tpr TPR.pdf ...]
                           (where the plan is fragile, from real running)
    TrainPlanningTools-cli crew-rules COMPENDIUM.docx [...] | --prints PRINT.docx [...] [--xml PLAN.xml]
                           (read crew diagram compendiums or crew prints into this PC's crew rules)
    TrainPlanningTools-cli stp-macro [--out DIR] [--name NAME] [--check]    (the STP macro workbook; needs Excel)
    TrainPlanningTools-cli timetable-set save NAME [--xml ...] [--vpt ...] [--earlier SET] ...
    TrainPlanningTools-cli timetable-set list | show NAME | remove NAME | check NAME [--checks CHECK ...] [--out DIR]
    TrainPlanningTools-cli live-learn --hours HOURS [--no-record]       (learn Live trains' signalling data)
    TrainPlanningTools-cli live-learn --work-out [--areas TB,XA] [--no-keep]
    TrainPlanningTools-cli selftest ATTUNE_PRINT.pdf     (checks a built exe)
    TrainPlanningTools-cli check-pc [--samples-only] [--no-office] [--xml PLAN.xml] [--vpt PLAN.vpt]
                           [--trent VL29.docx] [--cwn A.xlsx B.xlsx] [--out DIR]   (Help > Check this PC...)
    TrainPlanningTools-cli check-pc --compare WORK_REPORT.txt HOME_REPORT.txt
    TrainPlanningTools-cli exchange send FILE [FILE ...]      (to your other PC, through the file exchange)
    TrainPlanningTools-cli exchange get [--delete] [--out DIR]  (files from your other PC)
    TrainPlanningTools-cli exchange list
The README's "Command line" section lists every option.
"""
import argparse
import os
import sys

from rstools import lazyload

lazyload.switch_on()                   # (the app's own imports load when first used: rstools.lazyload)
from rstools.naming import plural      # noqa: E402

# A windowed (no console) build has no stdout/stderr - avoid crashes on print(). A command shows them in the
# console it was started from instead (main, rstools.console).
_NO_STDOUT, _NO_STDERR = sys.stdout is None, sys.stderr is None
if sys.stdout is None:
    sys.stdout = open(os.devnull, "w")
if sys.stderr is None:
    sys.stderr = open(os.devnull, "w")
# Started by TrainPlanningTools-cli.exe (packaging/cli_launcher.py): what is printed goes to it through pipes, as
# UTF-8 a line at a time with plain line ends, and it writes it to the console or file it was given.
_FROM_CLI = os.environ.get("TPT_CLI_PIPE") == "1"
if _FROM_CLI:
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace", newline="\n", line_buffering=True)  # type: ignore[union-attr]
        except (AttributeError, ValueError):
            pass

# Exit codes: 0 done; 1 the run failed (an Error: line; an error no reader explained also goes in error.log);
# 2 the command was given wrongly (a usage line and 'error: ...' on stderr), refused before any input is read.
# The engines are imported only once the arguments are checked, so --help and a mistake answer at once.


def _parser(**kwargs) -> argparse.ArgumentParser:
    """A command's parser. Options must be spelt in full: an abbreviation could come to mean another option when
    one is added."""
    return argparse.ArgumentParser(allow_abbrev=False, **kwargs)


def _fail(exc: BaseException):
    """End a run that failed: an Error: line and exit code 1. A message written for the user (a reader's or an
    engine's own error, or a file problem) is shown as it is; any other error is saved to error.log and the line
    says where, as the window does."""
    from rstools import errorlog
    from rstools.errors import user_errors
    plain = str(exc) if isinstance(exc, user_errors()) else errorlog.file_problem(exc)
    print("Error:", plain or errorlog.describe(exc))
    sys.exit(1)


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
    ap.add_argument("--exclude", default="", help="comma-separated categories to strip, e.g. PLATFORM,STOCK")
    ap.add_argument("--days", default="", help="check and output only trains running on these days, e.g. MO,FO")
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
                  + (f"{plural(res['changes'], 'change')} -> {res['cwn']}" if res else f"Error: {err}"))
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


def stationbook_cli(argv):
    ap = _parser(prog="TrainPlanningTools stationbook",
                 description="Station Working Book (TRACS-RS layout) from an Attune XML")
    ap.add_argument("--xml", required=True, help="Attune diagram XML (preferred: with every day's unit diagrams) or "
                                                 "a VPT (no stock column)")
    ap.add_argument("--station", required=True, help="station name as in the XML, e.g. 'London Kings Cross'; "
                                                     "several: 'London Kings Cross; Cambridge; London Bridge [10-15]' "
                                                     "(a book each, made on several CPU cores)")
    ap.add_argument("--platforms", default="", help="only these platforms, e.g. 10-15 or 1,2,4A")
    ap.add_argument("--book-operator", default="TLGN", type=str.upper, choices=("TLGN", "SNGX", "GTR"),
                    help="whose trains the book has (by unit diagram depot) and its title: TLGN, SNGX or GTR "
                         "(all GTR trains). Default TLGN")
    ap.add_argument("--title-operator", "--operator", dest="operator", default="",
                    help="title text instead of the book operator's, e.g. GTR(TLGN) (--operator is the older name)")
    ap.add_argument("--timetable", default="", help="for the title, e.g. Dec23 (default: from the XML)")
    ap.add_argument("--services", default="", help="for the title (default: from --book-operator, e.g. "
                                                   "'Thameslink and Great Northern services only')")
    ap.add_argument("--label", default="", help="sheet name before SX / SO / Su (default: station (operator))")
    ap.add_argument("--sheets", default="SX,SO,Su", help="day sheets, any of SX,SO,Su (or MO, TO ... for one day)")
    ap.add_argument("--merge", "--merge-xml", "--others", nargs="+", default=[], metavar="FILE",
                    help="other operators' files whose trains are merged into the book: Attune XML (preferred, "
                         "gives the stock), VPT, Network Rail CIF or Attune Single Train Report (F3) print "
                         "(.pdf / .docx)")
    ap.add_argument("--other-operators", default=None, metavar="OPS",
                    help="only these merged operators, e.g. XC,SE (default: all of them); needs --merge")
    ap.add_argument("--name", default="", help="output name")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--cell-notes", nargs="+", default=[], choices=["units", "trains"], metavar="KIND",
                    help="a note on each train showing its unit diagrams and units (units) and the train each works "
                         "next (trains)")
    a = _local_out(ap, ap.parse_args(argv))
    if a.other_operators is not None and not a.merge:
        ap.error("--other-operators chooses among the merged operators: give their files with --merge")
    from rstools.days import DAY_CODES
    from rstools.stationbook import DAY_GROUPS, SINGLE_DAYS
    known = {k.casefold(): k for k in [*DAY_GROUPS, *SINGLE_DAYS]}       # any case; SuO as Su (rstools.days)
    known.update({code.casefold(): next(k for k, v in SINGLE_DAYS.items() if v == (i,))
                  for i, code in enumerate(DAY_CODES)})
    sheets = [known.get(s.strip().casefold(), s.strip()) for s in a.sheets.split(",") if s.strip()]
    bad = [s for s in sheets if s not in DAY_GROUPS and s not in SINGLE_DAYS]
    if bad or not sheets:                    # refused before the XML is read, not left out silently
        ap.error(f"--sheets: {'unknown ' + ', '.join(bad) if bad else 'none given'} (use any of "
                 f"{', '.join(dict.fromkeys([*DAY_GROUPS, *SINGLE_DAYS]))})")
    others = None if a.other_operators is None else [o.strip() for o in a.other_operators.split(",") if o.strip()]
    from rstools.stationbook import StationBookError, make_book, make_books, parse_platforms, parse_station_list
    try:
        parse_platforms(a.platforms)         # a range too wide is a usage mistake, refused before any read
    except StationBookError as exc:
        ap.error(f"--platforms: {exc}")
    entries = parse_station_list(a.station)
    if len(entries) > 1:
        extra = [f for f, v in (("--name", a.name), ("--label", a.label), ("--platforms", a.platforms)) if v]
        if extra:
            verb = "applies" if len(extra) == 1 else "apply"
            ap.error(f"{' and '.join(extra)} {verb} to one station only. With several stations, give the platforms "
                     "in the list ('London Bridge [10-15]'); each book is named after its station.")
        try:
            results = make_books(a.xml, entries, a.out, a.operator, a.timetable, a.services, sheets, log=print,
                                 merge_xml=a.merge, book_operator=a.book_operator, other_operators=others,
                                 cell_notes=a.cell_notes)
        except StationBookError as exc:
            _fail(exc)
        for station, path, warnings, summary, error in results:
            print(f"{station}: " + (f"Error: {error}" if error else f"{summary} -> {path}"))
            for w in warnings:
                print("  Warning:", w)
        sys.exit(1 if any(r[4] for r in results) else 0)
    station, platforms = entries[0] if entries else (a.station, "")      # 'London Bridge [10-15]', as in a list
    if platforms and a.platforms:
        ap.error("Give the platforms once: in --platforms or in brackets after the station, not both.")
    platforms = a.platforms or platforms
    try:
        parse_platforms(platforms)
    except StationBookError as exc:
        ap.error(f"--station: {exc}")
    try:
        path, warnings, summary = make_book(a.xml, station, a.out, a.name, a.operator, a.timetable, a.services,
                                            a.label, platforms, sheets, log=print, merge_xml=a.merge,
                                            book_operator=a.book_operator, other_operators=others,
                                            cell_notes=a.cell_notes)
    except StationBookError as exc:
        _fail(exc)
    for w in warnings:
        print("Warning:", w)
    print(summary)


def _local_out(ap, a):
    """--out must be a folder on this PC: outputs are never written to a network or shared drive."""
    from rstools.fsutil import NETWORK_REFUSED, is_network_path
    out = getattr(a, "out", "")
    if out and is_network_path(out):
        ap.error(NETWORK_REFUSED)
    if out and not os.path.isdir(out):     # never quietly saved somewhere else (as the window refuses it too)
        ap.error(f"--out: the folder '{out}' does not exist. Create it first, or leave --out out to save to "
                 "Downloads.")
    return a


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
        print(reorder_text(res["trains"], res["tabs"], res.get("merged", 0), bool(a.merge))
              + (apart_text(res.get("apart_timings", []), res.get("apart_diagrams", [])) if a.merge else ""))


def _activity_colours() -> dict:
    """Each kind of missing activity's colour: the app's choice (Activity colours...), else the built-in."""
    from cwn_compare.options import Options
    from rstools.berthing.activities import COLOURS
    kept = Options.load().berth_act_colours
    return {k: kept.get(k) or c for k, c in COLOURS.items()}


def _rule_colours() -> dict:
    """Each kind of broken berthing rule's colour: the app's choice (Berthing rules...), else the built-in."""
    from cwn_compare.options import Options
    from rstools.berthing.rules import RULE_COLOURS
    kept = Options.load().berth_act_colours
    return {k: kept.get(k) or c for k, c in RULE_COLOURS.items()}


def _kept_split_colours() -> dict:
    from rstools.datesplit import load_colours
    return load_colours()


def _colour(ap, text: str, default: str = "") -> str:
    """--colour as RRGGBB: a preset name as in the window (any case) or a hex colour, with or without '#'; `default`
    when it is not given. Anything else is a usage error."""
    from cwn_compare.options import PRESET_COLOURS
    if not text:
        return default
    named = {k.lower(): v for k, v in PRESET_COLOURS.items()}
    colour = named.get(text.strip().lower(), text.strip().lstrip("#"))
    if not (len(colour) == 6 and all(ch in "0123456789abcdefABCDEF" for ch in colour)):
        ap.error(f"--colour: '{text}' is not a colour: use a name ({', '.join(PRESET_COLOURS)}) or RRGGBB")
    return colour


def _reorder_flags(a):
    """The --merge-* flags checked up front: each one that only refines another needs it, so a flag that would be
    ignored is an error instead. Raises ReorderError (reported by the caller); nothing here ends the process."""
    from cwn_compare.reorder import ReorderError
    if a.merge_berth_diagrams and not a.merge_berths:
        raise ReorderError("--merge-berth-diagrams goes with --merge-berths (and --merge): add them, or leave it out.")
    if (a.merge_diagrams or a.merge_berths) and not a.merge:
        raise ReorderError("--merge-diagrams and --merge-berths go with --merge: add --merge, or leave them out.")


STATSPACK_OUTPUTS = ("days", "totals", "totals_days")     # rstools.statspack.engine.OUTPUTS (checked by a test)


def statspack_cli(argv):
    from rstools.days import DAYS

    ap = _parser(prog="TrainPlanningTools statspack", description="Rolling stock stats pack")
    ap.add_argument("--xml", help="Attune diagram XML")
    ap.add_argument("--trent", help="TRENT VehicleLayout29 unit diagram print (.docx; other layouts are refused); "
                                    "several separated by ';' (e.g. the SNGX and TLGN prints, or the LTP print and "
                                    "a week's STP print)")
    ap.add_argument("--old-xml", help="original plan XML (compare two plans)")
    ap.add_argument("--old-trent", help="original plan TRENT print (compare two plans)")
    ap.add_argument("--old-pack", help="original stats pack (compare two packs)")
    ap.add_argument("--new-pack", help="updated stats pack (compare two packs)")
    ap.add_argument("--days", default=",".join(DAYS), help="e.g. MO,TO,WO (default: every day)")
    ap.add_argument("--operators", default="SNGX,TLGN", help="operators whose diagrams count (default: SNGX,TLGN)")
    ap.add_argument("--fleets", default="", help="comma-separated fleets (default: all)")
    ap.add_argument("--output", choices=STATSPACK_OUTPUTS, default="totals_days",
                    help="totals_days: totals + every day (default); totals: totals only; days: a file per day")
    ap.add_argument("--name", default="", help="output name (default: made from the plan)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--no-summary", action="store_true", help="comparisons: leave out the summary of key figures")
    ap.add_argument("--changed-tabs-only", action="store_true", help="comparisons: only tabs with differences")
    ap.add_argument("--changed-rows-only", action="store_true", help="comparisons: only rows that changed")
    ap.add_argument("--only-changed", action="store_true",
                    help="comparisons in Excel: changed figures in bold in a darker shade, in place of a filled cell")
    ap.add_argument("--flag-miles", type=float, default=None,
                    help="comparisons: flag mileage increases over this many miles (0 = off, default 10)")
    ap.add_argument("--format", choices=["xlsx", "pdf", "docx"], default="xlsx",
                    help="save outputs as Excel (default), PDF or Word")
    ap.add_argument("--unit-reports", default="",
                    help="instead of a stats pack: unit reports, any of washes,cets,depots,captive,fuel,allowances,ran "
                         "(allowances: attach, detach and change-ends times; ran: the diagrams run, with --consists)")
    ap.add_argument("--per-day", action="store_true",
                    help="unit and capacity reports: each day on its own (default: whole week); same as "
                         "--unit-period days")
    ap.add_argument("--unit-period", choices=["week", "days", "timetable"], default="",
                    help="unit reports: follow units through the week (default), show each day separately, or "
                         "give only the fleet totals for the entire timetable")
    ap.add_argument("--possible", choices=["every", "over", "off"], default="",
                    help="unit reports: note where a WASH, CET or FUEL could be added, for every unit (default), "
                         "only units over a limit, or not at all")
    ap.add_argument("--wash-carry", action="store_true",
                    help="unit reports, whole week: take the week as repeating, so the days without a wash at its "
                         "end run on into its start")
    ap.add_argument("--depot-acts", action="store_true",
                    help="unit reports: take a unit ending its day at a major depot as washed, CET'd and fuelled")
    ap.add_argument("--capacity-group", "--seats-group", dest="seats_group", default="",
                    help="capacity report for a service group, e.g. 1F")
    ap.add_argument("--capacity-corridor", "--seats-corridor", dest="seats_corridor", default="",
                    help="capacity report for this corridor (name as in the list)")
    ap.add_argument("--loadings", nargs="+", default=[], metavar="FILE",
                    help="capacity report: GTR's passenger loading files (from the Rail Data Marketplace): each "
                         "train's counted load is added, with a Busiest Trains tab")
    ap.add_argument("--consists", nargs="+", default=[], metavar="FILE",
                    help="capacity report: days of the PTAC archive (Passenger Train Allocation and Consist, from the "
                         "Rail Data Marketplace): the formations each train ran, with a Short-formed Trains tab")
    ap.add_argument("--no-seating", action="store_true", help="capacity report: leave out seats")
    ap.add_argument("--no-standing", action="store_true", help="capacity report: leave out standing room")
    ap.add_argument("--corridor-direction", choices=["forward", "reverse", "both"], default="both",
                    help="corridor: forward (first to last station in the list), reverse, or both (default)")
    ap.add_argument("--capacity-from", "--seats-from", dest="seats_from", default="",
                    help="capacity report from this station (with --capacity-to)")
    ap.add_argument("--capacity-to", "--seats-to", dest="seats_to", default="",
                    help="capacity report to this station (with --capacity-from)")
    ap.add_argument("--between", default="", help="capacity report: only trains between two times, e.g. 07:00-10:00")
    ap.add_argument("--at", default="", help="capacity report: the station for --between, e.g. 'London Victoria'")
    ap.add_argument("--direction", choices=["arriving", "departing", "both"], default=None,
                    help="capacity report: count trains arriving at / departing from --at (default arriving)")
    ap.add_argument("--mileage-period", choices=["timetable", "month", "rail_period", "custom"], default="",
                    help="instead of a stats pack: the mileage tabs added up over the whole timetable, one month "
                         "(--month), one rail period (--rail-period) or from --period-from to --period-to; each "
                         "date counts its own diagrams, STP "
                         "ones only on the dates they are valid for")
    ap.add_argument("--month", default="", help="with --mileage-period month: e.g. 'January 2027' or 2027-01")
    ap.add_argument("--rail-period", default="", metavar="PERIOD",
                    help="with --mileage-period rail_period: e.g. '2026-27 P09'")
    ap.add_argument("--period-from", default="", metavar="DATE",
                    help="with --mileage-period custom: the first date (DD/MM/YYYY or YYYY-MM-DD)")
    ap.add_argument("--period-to", default="", metavar="DATE",
                    help="with --mileage-period custom: the last date (DD/MM/YYYY or YYYY-MM-DD)")
    ap.add_argument("--timetable-summary", action="store_true",
                    help="instead of a stats pack: a summary of --xml's passenger service groups (trains per hour, "
                         "peak extras, diagrams, stock); with --old-xml, what changed between the two (no TRENT "
                         "print needed)")
    a = _local_out(ap, ap.parse_args(argv))
    if a.timetable_summary:
        clash = [flag for flag, value in (("--trent", a.trent), ("--old-trent", a.old_trent),
                                          ("--old-pack", a.old_pack), ("--new-pack", a.new_pack),
                                          ("--unit-reports", a.unit_reports), ("--capacity-group", a.seats_group),
                                          ("--capacity-corridor", a.seats_corridor), ("--capacity-from", a.seats_from),
                                          ("--capacity-to", a.seats_to), ("--mileage-period", a.mileage_period),
                                          ("--per-day", a.per_day), ("--output", a.output != "totals_days"),
                                          ("--possible", a.possible), ("--wash-carry", a.wash_carry),
                                          ("--depot-acts", a.depot_acts), ("--unit-period", a.unit_period),
                                          ("--between", a.between), ("--at", a.at),
                                          ("--direction", a.direction), ("--no-seating", a.no_seating),
                                          ("--no-standing", a.no_standing),
                                          ("--corridor-direction", a.corridor_direction != "both"),
                                          ("--no-summary", a.no_summary), ("--changed-tabs-only", a.changed_tabs_only),
                                          ("--changed-rows-only", a.changed_rows_only),
                                          ("--only-changed", a.only_changed),
                                          ("--flag-miles", a.flag_miles is not None)) if value]
        if clash:
            ap.error(f"{', '.join(clash)} cannot be used with --timetable-summary")
        if not a.xml:
            ap.error("--timetable-summary needs --xml (and --old-xml to compare two timetables)")
    if a.mileage_period:
        clash = [flag for flag, value in (("--old-xml", a.old_xml), ("--old-trent", a.old_trent),
                                          ("--old-pack", a.old_pack), ("--new-pack", a.new_pack),
                                          ("--unit-reports", a.unit_reports), ("--capacity-group", a.seats_group),
                                          ("--capacity-corridor", a.seats_corridor), ("--capacity-from", a.seats_from),
                                          ("--capacity-to", a.seats_to), ("--per-day", a.per_day)) if value]
        if clash:
            ap.error(f"{', '.join(clash)} cannot be used with --mileage-period")
        if (a.mileage_period == "month") != bool(a.month):
            ap.error("--month goes with --mileage-period month (and it needs one)")
        if (a.mileage_period == "rail_period") != bool(a.rail_period):
            ap.error("--rail-period goes with --mileage-period rail_period (and it needs one)")
        if a.rail_period:
            from rstools.raildate import RailDateError, parse_period
            try:
                parse_period(a.rail_period)
            except RailDateError as exc:
                ap.error(str(exc))
        if (a.mileage_period == "custom") != bool(a.period_from or a.period_to) or \
                (a.mileage_period == "custom" and not (a.period_from and a.period_to)):
            ap.error("--period-from and --period-to go with --mileage-period custom (and it needs both)")
        from rstools.statspack.period import PeriodError, parse_date, parse_month
        try:                                     # (the values too, before any file is read)
            if a.month:
                parse_month(a.month)
            if a.period_from:
                if parse_date(a.period_to, "last date") < parse_date(a.period_from, "first date"):
                    ap.error("--period-to is before --period-from")
        except PeriodError as exc:
            ap.error(str(exc))
    elif a.month or a.rail_period or a.period_from or a.period_to:
        ap.error("--month, --rail-period, --period-from and --period-to are used with --mileage-period")
    from rstools.statspack.compare import CompareOptions
    cmp = CompareOptions(summary=not a.no_summary, changed_tabs_only=a.changed_tabs_only,
                         changed_rows_only=a.changed_rows_only, only_changed=a.only_changed,
                         flag_miles=(10.0 if a.flag_miles is None else a.flag_miles) or None)
    if a.unit_period and not a.unit_reports:
        ap.error("--unit-period is used with --unit-reports")
    if a.possible and not a.unit_reports:
        ap.error("--possible is used with --unit-reports")
    if a.depot_acts and not a.unit_reports:
        ap.error("--depot-acts is used with --unit-reports")
    if a.wash_carry and (not a.unit_reports or a.per_day or a.unit_period in ("days", "timetable")):
        ap.error("--wash-carry is used with --unit-reports for the whole week")
    if a.unit_period and a.per_day:
        ap.error("use --unit-period days instead of --per-day, not both")
    if (a.old_pack or a.new_pack) and a.xml:
        ap.error("--old-pack / --new-pack compare two stats packs: leave out --xml (or compare the plans instead)")
    capacity = any((a.seats_group, a.seats_corridor, a.seats_from, a.seats_to))
    if a.per_day and not (a.unit_reports or capacity):
        ap.error("--per-day is used with --unit-reports or a capacity report")
    _statspack_combinations(ap, a, capacity)  # every mix of flags checked before any file is read
    from rstools.statspack.engine import (PackOptions, StatsPackError, compare_packs)
    try:
        window = _capacity_window(a)          # checked before the (slow) timetable is read
        _capacity_names(a)
        from cwn_compare.days import parse_day_list
        try:                                  # as the CWN command reads days: MO,TO / Mon Tue / SuO or Su
            days = sorted(parse_day_list(a.days))
        except ValueError as exc:
            raise StatsPackError(f"--days: {str(exc)[:1].lower()}{str(exc)[1:]}")
        if not days:
            raise StatsPackError(f"--days needs at least one day, e.g. {','.join(DAYS)}")
    except StatsPackError as exc:
        ap.error(str(exc))
    for path in (a.xml, a.old_xml):
        if path and not os.path.isfile(path):          # said as the station book says it, not 'Choose the XML'
            _fail(StatsPackError(f"The Attune XML could not be found:\n{path}\nCheck the path and choose it again."))
    try:
        from cwn_compare import __version__ as version
        if a.old_pack or a.new_pack:
            out, n = compare_packs(a.old_pack, a.new_pack, a.out, a.name, cmp, a.format)
            print(f"{plural(n, 'difference')}: {out}")
            return
        o = PackOptions(days=days, operators={x.strip().upper() for x in a.operators.split(",") if x.strip()},
                        fleets={x.strip() for x in a.fleets.split(",") if x.strip()} or None,
                        output=a.output, output_dir=a.out, output_name=a.name, compare=cmp, fmt=a.format,
                        possible=a.possible or "every", wash_carry=a.wash_carry, depot_acts=a.depot_acts)
        # one run for the window and the command line (IMP-03): the original plan (if any) is 'a', the new 'b'
        seats = a.seats_group or a.seats_corridor or a.seats_from or a.seats_to
        mode = ("summaries" if a.timetable_summary and a.old_xml else "summary" if a.timetable_summary
                else "mileage" if a.mileage_period else "seats" if seats else "units" if a.unit_reports
                else "plans" if (a.old_xml or a.old_trent) else "create")
        two = bool(a.old_xml or a.old_trent) and mode not in ("mileage", "summary")
        files = ({"xml_a": a.old_xml or "", "trent_a": a.old_trent, "xml_b": a.xml or "", "trent_b": a.trent} if two
                 else {"xml_a": a.xml or "", "trent_a": a.trent})
        extra: dict = {"two_plans": two}
        if mode == "mileage":
            extra["mileage"] = {"kind": a.mileage_period, "month": a.month, "rail": a.rail_period,
                                "from": a.period_from, "to": a.period_to}
        elif mode == "seats":
            journey = a.seats_from or a.seats_to
            kind, name = (("Station to station", "") if journey else ("Service group", a.seats_group)
                          if a.seats_group else ("Corridor", a.seats_corridor))
            extra["seats"] = {"kind": kind, "groups": {kind: name}, "week": not a.per_day, "window": window is not None,
                              "station": window[0] if window else "", "from": window[1] if window else "",
                              "to": window[2] if window else "", "direction": a.direction or "arriving",
                              "corridor_dir": a.corridor_direction, "journey": (a.seats_from, a.seats_to),
                              "seating": not a.no_seating, "standing": not a.no_standing,
                              "loadings": list(a.loadings), "consists": list(a.consists)}
        elif mode == "units":
            extra["which"] = [w.strip().lower() for w in a.unit_reports.split(",") if w.strip()]  # checked up front
            extra["unit_period"] = a.unit_period or ("days" if a.per_day else "week")
            extra["consists"] = list(a.consists)
        from rstools.statspack.engine import run_task
        paths, warnings, summary = run_task(mode, files, o, extra, version, log=lambda m, *tag: print(m),
                                            missing=_print_warnings)
        print(summary)
        for w in warnings:
            print("Warning:", w)
        for p in paths:
            print("Saved:", p)
    except StatsPackError as exc:
        _fail(exc)


def _print_warnings(lines) -> None:
    for m in lines:
        print("Warning:", m)


def _statspack_combinations(ap, a, capacity: bool):
    """Flags that cannot go together, or that only one kind of run uses, refused up front (not ignored)."""
    from rstools.statspack.engine import UNIT_REPORTS
    if a.unit_reports:
        which = [w.strip().lower() for w in a.unit_reports.split(",") if w.strip()]
        bad = [w for w in which if w not in UNIT_REPORTS]
        if bad or not which:
            what = f"unknown unit report {bad[0]!r}" if bad else "--unit-reports needs at least one report"
            ap.error(f"{what} (use any of {','.join(UNIT_REPORTS)})")
    if a.seats_group and a.seats_corridor:
        ap.error("choose --capacity-group or --capacity-corridor, not both")
    if bool(a.seats_from) != bool(a.seats_to):
        ap.error("--capacity-from and --capacity-to go together")
    if (a.seats_from or a.seats_to) and (a.seats_group or a.seats_corridor):
        ap.error("--capacity-from / --capacity-to is a capacity report of its own: leave out --capacity-group and "
                 "--capacity-corridor")
    if capacity and a.unit_reports:
        ap.error("run a capacity report or --unit-reports, not both at once")
    if a.no_seating and a.no_standing:
        ap.error("--no-seating and --no-standing together leave nothing to count")
    if (a.no_seating or a.no_standing) and not capacity:
        ap.error("--no-seating and --no-standing are used with a capacity report")
    if a.loadings and not capacity:
        ap.error("--loadings is used with a capacity report")
    for f in a.loadings:
        if not os.path.isfile(f):
            ap.error(f"--loadings: {f} was not found")
    ran = "ran" in [w.strip().lower() for w in a.unit_reports.split(",")]
    if a.consists and not (capacity or ran):
        ap.error("--consists is used with a capacity report or --unit-reports ran")
    if ran and not a.consists:
        ap.error("--unit-reports ran needs --consists (days of the PTAC archive)")
    for f in a.consists:
        if not os.path.isfile(f):
            ap.error(f"--consists: {f} was not found")
    if a.corridor_direction != "both" and not a.seats_corridor:
        ap.error("--corridor-direction is used with --capacity-corridor")
    if a.old_pack or a.new_pack:
        if a.old_xml or a.old_trent:
            ap.error("--old-pack / --new-pack compare two stats packs: leave out --old-xml and --old-trent")
        if capacity or a.unit_reports:
            ap.error("--old-pack / --new-pack compare two stats packs: leave out the capacity and unit report flags")
    comparing = bool(a.old_pack or a.new_pack or a.old_xml or a.old_trent)
    used = [f for f, v in (("--no-summary", a.no_summary), ("--changed-tabs-only", a.changed_tabs_only),
                           ("--changed-rows-only", a.changed_rows_only), ("--only-changed", a.only_changed),
                           ("--flag-miles", a.flag_miles is not None))
            if v]
    if used and not comparing:
        ap.error(f"{', '.join(used)} used with a comparison (--old-xml / --old-trent or --old-pack / --new-pack)")
    if a.between:
        start, _sep, end = (part.strip() for part in a.between.partition("-"))
        if start and start == end:
            ap.error("--between: the two times are the same, so nothing can be in the window")
    if a.flag_miles is not None and a.flag_miles < 0:
        ap.error("--flag-miles must be 0 (off) or more")
    packs = bool(a.old_pack or a.new_pack)
    from cwn_compare.days import parse_day_list
    try:
        every_day = parse_day_list(a.days) == set(range(7))
    except ValueError:
        every_day = False                                # (refused by statspack_cli with the day it does not know)
    if a.output != "totals_days" and (packs or capacity or a.unit_reports or a.mileage_period):
        ap.error("--output chooses how a stats pack is saved: leave it out of capacity, unit and mileage-period "
                 "reports and stats pack comparisons")
    if not every_day and (packs or a.mileage_period):
        ap.error("--days is not used " + ("when comparing two stats packs (they keep their own days)" if packs else
                                          "with --mileage-period (every date of the period counts)"))
    if packs and (a.fleets or a.operators != "SNGX,TLGN"):
        ap.error("--operators and --fleets are not used when comparing two stats packs (they keep their own)")
    if a.timetable_summary:                              # (checked above; it reads no TRENT print)
        return
    if a.old_xml and not a.old_trent:                    # MED-22: before the new plan is read
        ap.error("--old-xml goes with --old-trent (the original plan's TRENT print)")
    if a.old_trent and not a.old_xml and not a.unit_reports:
        ap.error("--old-trent goes with --old-xml (the original plan's Attune XML); only --unit-reports can compare "
                 "with a TRENT print alone")
    if not (a.old_pack or a.new_pack) and not a.trent:
        ap.error("--trent (the TRENT unit diagram print) is needed, or compare two packs with --old-pack and "
                 "--new-pack")


def _capacity_names(a):
    """The group or corridor named for a capacity report is checked against the list before the plan is read."""
    if not (a.seats_group or a.seats_corridor):
        return
    from rstools.statspack.engine import seats_group
    kind, name = ("Service group", a.seats_group) if a.seats_group else ("Corridor", a.seats_corridor)
    seats_group(kind, name, a.corridor_direction)    # StatsPackError when it is not known


def _capacity_window(a):
    """--between / --at / --direction checked up front: (station, from, to) for the capacity report, or None.
    A mistake raises StatsPackError (reported by the caller) instead of being ignored; nothing here ends the
    process, so it can be called from anywhere."""
    from rstools.statspack.engine import StatsPackError
    from rstools.statspack.seats import SeatsError, parse_time
    capacity = a.seats_group or a.seats_corridor or a.seats_from or a.seats_to
    journey = a.seats_from or a.seats_to
    try:
        if (a.between or a.at or a.direction) and not capacity:
            raise StatsPackError("--between, --at and --direction are for a capacity report: add --capacity-group, "
                                 "--capacity-corridor or --capacity-from and --capacity-to.")
        if (a.at or a.direction) and not a.between:
            raise StatsPackError("--at and --direction go with --between, e.g. --between 07:00-10:00 --at Brighton.")
        if not a.between:
            return None
        start, sep, end = (part.strip() for part in a.between.partition("-"))
        if not (sep and start and end):
            raise StatsPackError(f"--between needs two times, e.g. 07:00-10:00 (not '{a.between}').")
        parse_time(start), parse_time(end)
        if journey and a.at:
            raise StatsPackError("--at is not used with --capacity-from / --capacity-to: the window is the departure "
                                 "from the first station. Leave out --at.")
        if not journey and not a.at:
            raise StatsPackError("--between needs --at STATION (the station the window is at).")
    except SeatsError as exc:                 # a time that is not a time
        raise StatsPackError(str(exc)) from exc
    return (a.at, start, end)


def timetable_cli(argv):
    ap = _parser(prog="TrainPlanningTools timetable", description="Timing Tools")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--gtr", help="GTR timetable check workbook (compared with --nr)")
    g.add_argument("--prints", nargs="+", help="original train prints (PDF or Word) or Attune VPT exports "
                                               "(compared with --vs)")
    g.add_argument("--lists", help="original Attune train list export (compared with --vs)")
    g.add_argument("--base-prints", nargs="+", help="Attune Single Train Report prints as the reference "
                                                   "(checked against --check)")
    g.add_argument("--base-list", help="Attune train list as the reference (checked against --check)")
    g.add_argument("--tpr", nargs="+", help="original Timetable Planning Rules PDFs (compared with --vs-tpr)")
    g.add_argument("--tpr-check", metavar="XML", help="check an Attune XML against the Timetable Planning Rules "
                                                      "(headways, and BPLAN's running times) in --tpr-pdf")
    g.add_argument("--s4-check", metavar="XML", help="Section 4 check: the Attune XML to check against the Section 4 "
                                                     "PDFs in --s4 (or the rule set in use)")
    ap.add_argument("--check", help="timetable workbook (GTR or Network Rail layout) to check")
    ap.add_argument("--nr", help="Network Rail timetable workbook (the reference)")
    ap.add_argument("--vs", nargs="+", help="updated train prints or train list")
    ap.add_argument("--vpt", metavar="VPT", help="with --s4-check: a VPT of the same plan, whose running lines "
                                                 "settle clashes where only some lines are blocked")
    ap.add_argument("--other-vpt", "--other", "--others", nargs="+", default=[], metavar="FILE", dest="other_vpt",
                    help="with --s4-check: other operators' VPTs (preferred) or Attune Single Train Report (F3) "
                         "prints (.pdf / .docx), whose trains are checked too")
    ap.add_argument("--s4", nargs="+", default=[], help="Section 4 PDFs: for --s4-check, or the original set "
                                                        "compared with --vs-s4")
    ap.add_argument("--vs-s4", nargs="+", default=[], help="updated Section 4 PDFs, compared with --s4")
    ap.add_argument("--vs-tpr", nargs="+", default=[], help="updated TPR PDFs, compared with --tpr")
    ap.add_argument("--tpr-pdf", nargs="+", default=[], help="route TPR PDFs for --tpr-check")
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
    if "--s4" in flags and "--vs-s4" in flags and not flags & {"--gtr", "--prints", "--lists", "--base-prints",
                                                               "--base-list", "--tpr", "--s4-check"}:
        argv.append("--s4-compare")               # --s4 OLD --vs-s4 NEW: the Section 4 comparison
    g.add_argument("--s4-compare", action="store_true", help=argparse.SUPPRESS)
    a = _local_out(ap, ap.parse_args(argv))
    if a.vs_s4 and not a.s4_compare:
        ap.error("--vs-s4 needs --s4 (the original Section 4 PDFs) and no other comparison")
    if a.vs_tpr and not a.tpr:
        ap.error("--vs-tpr is used with --tpr")
    if (a.vpt or a.other_vpt) and not a.s4_check:
        ap.error("--vpt and --other-vpt are used with --s4-check")
    if a.s4 and not (a.s4_check or a.s4_compare):
        ap.error("--s4 is used with --s4-check or --vs-s4")
    if a.highlight_pdfs and not (a.s4_compare or a.tpr):
        ap.error("--highlight-pdfs is used with --s4 / --vs-s4 or --tpr / --vs-tpr")
    if a.passenger_only and not a.prints:
        ap.error("--passenger-only is used with --prints")
    if a.check and not (a.base_prints or a.base_list):
        ap.error("--check is used with --base-prints or --base-list")
    if a.nr and not a.gtr:
        ap.error("--nr is used with --gtr")
    if a.vs and not (a.prints or a.lists):
        ap.error("--vs is used with --prints or --lists")
    if a.tpr_pdf and not a.tpr_check:
        ap.error("--tpr-pdf is used with --tpr-check")
    if a.tpr_check and not a.tpr_pdf:
        ap.error("--tpr-check needs the route TPR PDFs after --tpr-pdf")
    if a.s4_check:
        _check_s4_files(ap, a.s4_check, a.s4, a.vpt, a.other_vpt, "--s4")
        _run_section4(a)
        return
    if a.tpr_check:
        mode, first, second = "tprcheck", [a.tpr_check], a.tpr_pdf
    elif a.s4_compare:
        mode, first, second = "s4docs", a.s4, a.vs_s4
    elif a.tpr:
        mode, first, second = "tprs", a.tpr, a.vs_tpr
    elif a.gtr:
        mode, first, second = "timetables", [a.gtr], [a.nr] if a.nr else []
    elif a.base_prints or a.base_list:
        mode = "print_tt" if a.base_prints else "list_tt"
        first, second = (a.base_prints or [a.base_list]), [a.check] if a.check else []
    else:
        mode, first, second = ("prints", a.prints, a.vs or []) if a.prints else ("lists", [a.lists], a.vs or [])
    if not second:
        ap.error("--nr is needed with --gtr, --vs with --prints / --lists, --check with --base-prints / "
                 "--base-list, and --vs-tpr with --tpr")
    if mode == "lists" and len(second) > 1:      # one train list on each side: a second one was dropped silently
        ap.error("--lists compares one train list with one other: give a single file after --vs")
    from rstools.fsutil import output_folder
    from rstools.timetable.engine import run
    try:
        res = run(mode, first, second, output_folder(a.out), a.name, a.format, log=print,
                  passenger_only=a.passenger_only, highlight_pdfs=a.highlight_pdfs)
    except Exception as exc:                 # the readers' and engine's own messages; anything else is logged
        _fail(exc)
    for line in res.lines + ([res.summary] if res.summary else []):
        print(line)
    print("Saved:", res.path)


def section4_cli(argv):
    """`section4`: the Section 4 possession check of an Attune XML (the same check as `timetable --s4-check`)."""
    ap = _parser(prog="TrainPlanningTools section4",
                                 description="Section 4 check: every train in a Section 4 possession window, with "
                                             "the clashes, the trains the remarks exempt and those not checked")
    ap.add_argument("--xml", required=True, help="the Attune XML to check")
    ap.add_argument("--pdf", nargs="+", default=[], metavar="PDF",
                    help="Network Rail Section 4 PDFs (default: the Section 4 rule set in use)")
    ap.add_argument("--vpt", metavar="VPT", help="a VPT of the same plan, whose running lines settle clashes "
                                                 "where only some lines are blocked")
    ap.add_argument("--other-vpt", "--other", "--others", nargs="+", default=[], metavar="FILE", dest="other_vpt",
                    help="other operators' VPTs (preferred) or Attune Single Train Report (F3) prints "
                         "(.pdf / .docx), whose trains are checked too")
    ap.add_argument("--name", default="", help="output name (default chosen from the XML)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--format", choices=["xlsx", "pdf", "docx"], default="xlsx", help="output format")
    a = _local_out(ap, ap.parse_args(argv))
    _check_s4_files(ap, a.xml, a.pdf, a.vpt, a.other_vpt, "--pdf")
    a.s4_check, a.s4 = a.xml, a.pdf
    _run_section4(a)


OTHER_PRINTS = (".pdf", ".docx", ".docm")      # an other operator's F3 print (an Attune VPT is the other kind)


def _other_ok(path: str) -> bool:
    """An other operator's file for the Section 4 check: an Attune VPT export, or a train print (PDF / Word) -
    whether it is an Attune Single Train Report is checked when it is read."""
    from rstools.timetable.vpt import is_vpt
    return os.path.isfile(path) and (is_vpt(path) or path.lower().endswith(OTHER_PRINTS))


def _check_s4_files(ap, xml: str, pdfs, vpt, others, pdf_flag: str):
    """The Section 4 check's files, for `section4` and `timetable --s4-check` alike, checked before any is read:
    each must exist, the Section 4 documents must be PDFs, --vpt a VPT export and --other-vpt VPTs or F3 prints.
    A problem is a usage error (exit code 2)."""
    missing = [p for p in [xml, *pdfs, *([vpt] if vpt else []), *others] if not os.path.isfile(p)]
    if missing:
        ap.error("these files could not be found: " + ", ".join(missing))
    not_pdf = [p for p in pdfs if not p.lower().endswith(".pdf")]
    if not_pdf:
        ap.error(f"{pdf_flag} takes Section 4 PDF files: " + ", ".join(not_pdf))
    from rstools.timetable.vpt import is_vpt
    bad = [p for p in ([vpt] if vpt else []) if not is_vpt(p)] + [p for p in others if not _other_ok(p)]
    if bad:
        ap.error("these are not Attune VPT exports (.vpt) or F3 prints (.pdf / .docx / .docm): " + ", ".join(bad))


def _section4_cli(a):
    """Run the Section 4 check for `section4` and `timetable --s4-check` and print its summary. Both callers
    have already checked the files; the check's own errors (Section4Error, TimetableRunError) are raised for the
    command to report (_run_section4)."""
    from rstools.fsutil import output_folder
    from rstools.timetable.section4 import run_check
    path, res, st, _start = run_check(a.s4_check, a.s4, output_folder(a.out), a.name, a.format, log=print,
                                      vpt=a.vpt or "", others=a.other_vpt)
    for w in st.warnings + res.warnings:
        print("Warning:", w)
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


def _operators(ap, text: str) -> list:
    """--operators (SNGX, TLGN, Other: rstools.statspack.model.OPERATORS, any case, separated by commas) in the
    order given; the date splits report, merge check and next-day list share it."""
    from rstools.statspack.model import OPERATORS
    known = {k.upper(): k for k in OPERATORS}
    ops = [o.strip() for o in (text or "").split(",") if o.strip()]
    bad = [o for o in ops if o.upper() not in known]
    if bad:
        ap.error(f"--operators takes {', '.join(OPERATORS)}, not {', '.join(bad)}")
    return list(dict.fromkeys(known[o.upper()] for o in ops))


def berthing_cli(argv):
    from cwn_compare.options import PRESET_COLOURS

    ap = _parser(prog="TrainPlanningTools berthing", description="Berthing charts")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--xml", nargs="+", help="make a chart: the LTP Attune XML, then optionally the STP XML "
                                            "(with --blank: the XMLs to take the locations and dates from)")
    g.add_argument("--chart", help="add a round of changes to this chart (with --original and --updated)")
    g.add_argument("--compare", nargs=2, metavar=("OLD", "NEW"), help="compare two charts")
    ap.add_argument("--blank", action="store_true",
                    help="make a blank chart (sheets, berths, capacities and notes, no units) to fill in by hand; "
                         "--xml is optional")
    ap.add_argument("--timetable", default="", help="with --blank and no --xml: the timetable for the cover's "
                                                    "title, e.g. 'May 2027'")
    ap.add_argument("--from", dest="date_from", default="", metavar="YYYY-MM-DD",
                    help="with --blank and no --xml: the first date on the cover")
    ap.add_argument("--to", dest="date_to", default="", metavar="YYYY-MM-DD",
                    help="with --blank and no --xml: the last date on the cover")
    ap.add_argument("--layout", default="", help="the chart whose sheets, berths and notes the new chart follows "
                                                 "(default: the app's built-in layout)")
    ap.add_argument("--counts", action="store_true", help="add the unit counts of each siding location")
    ap.add_argument("--summary", action="store_true",
                    help="add a front page: each siding location's units leaving, arriving and stabled every day, "
                         "sidings over capacity and units of each type against the diagrams (Excel formulas that "
                         "follow changes to the chart)")
    ap.add_argument("--chart-operator", "--operator", dest="operator", default="SNGX", type=str.upper,
                    choices=["SNGX", "TLGN"],
                    help="with --xml or --blank: whose chart, SNGX (the built-in layout, default) or TLGN (a sheet for "
                         "every place TLGN units berth overnight, made from the XML); --operator is the older name")
    ap.add_argument("--leave-out", nargs="+", default=[], metavar="LOCATION",
                    help="with --xml: sheets to leave off the chart (sheet names or TIPLOCs)")
    ap.add_argument("--add", nargs="+", default=[], metavar="LOCATION",
                    help="with --xml: locations to add a sheet for (names or TIPLOCs from the XML)")
    ap.add_argument("--others", nargs="+", default=[], metavar="FILE",
                    help="with --xml or --chart: other operators' files (Attune XML, VPT, Network Rail CIF or "
                         "Attune F3 print); their units are added in grey, matched by place where the file has no "
                         "next-day workings")
    ap.add_argument("--maint", action="store_true",
                    help="with --xml or --chart: show the units of MAINT diagrams (maintenance moves); by default "
                         "they are left off the chart")
    ap.add_argument("--no-notes", action="store_true",
                    help="leave the location notes off the chart (by default they are shown, with any changed for "
                         "the XML's timetable in the app's Settings > Berthing notes)")
    ap.add_argument("--next-day", default="attune", choices=["attune", "berths"],
                    help="with --xml or --chart: next-day workings from Attune's notes, each checked against the "
                         "berths (attune, default), or worked out from the berths: platform or road, order of units "
                         "and the closed end of each road (berths). Either way, any that cannot work is marked")
    ap.add_argument("--next-list", action="store_true",
                    help="with --xml: make the next-day diagram numbers list (a workbook) instead of a chart")
    ap.add_argument("--split-dates", action="store_true",
                    help="with --xml: where the XML has date splits, give each sheet that differs a tab for each "
                         "part (named with the names kept in the app, else the part's dates)")
    ap.add_argument("--mark-activities", action="store_true",
                    help="with --xml: fill each unit whose diagram is missing STABLD, CET, WASH, ATTACH or DETACH, a "
                         "colour for each (as chosen in the app), and list them in the Notes")
    ap.add_argument("--depot-acts", action="store_true",
                    help="with --mark-activities: take units at the major depots as washed and CET'd there, so "
                         "no missing CET or wash is listed for them")
    ap.add_argument("--short-weeks", action="store_true",
                    help="with --xml: show short weeks (a week or less) and small splits (two weeks or less with "
                         "1 diagram in 20 or fewer changed) as parts of their own; by default short weeks are left "
                         "out and small splits taken into the part beside them")
    ap.add_argument("--each-split", action="store_true",
                    help="with --xml: save each part of the date splits the run shows as its own file")
    ap.add_argument("--mark-rules", action="store_true",
                    help="with --xml: fill each unit that breaks a berthing rule (attaching or detaching where it is "
                         "not allowed, over a road's capacity, on a road another road's units block, or a 12-car "
                         "Class 700 where one must not be planned), a colour for each, and list them in the Notes")
    ap.add_argument("--rules", nargs="+", default=[], metavar="FILE",
                    help="with --mark-rules or --next-list: TPRs (.pdf) and rule books (.docx) to read berthing "
                         "rules from, as well as the chart's own notes and capacities")
    ap.add_argument("--mark-splits", action="store_true",
                    help="with --split-dates: fill what each part changes on its tabs, in its colour (as chosen in "
                         "the app, else one of the app's colours)")
    ap.add_argument("--mark-all-splits", action="store_true",
                    help="with --mark-splits: also split and fill for diagrams that changed though the chart shows "
                         "them the same")
    ap.add_argument("--cell-notes", nargs="+", default=[], choices=["units", "acts", "trains"], metavar="KIND",
                    help="with --xml or --chart: a note on each unit's cells showing its units (units), its "
                         "activities where it stands (acts) and the trains it comes in and leaves on (trains)")
    ap.add_argument("--only-changed", action="store_true",
                    help="with --chart, --compare or --mark-splits: mark only the words that changed, in bold in a "
                         "darker shade of the highlight colour, in place of filling the whole cell")
    ap.add_argument("--colour-key", action="store_true",
                    help="with --xml, --chart or --compare: a key beside each sheet to the colours used on it")
    ap.add_argument("--calendar", action="store_true",
                    help="with --xml and --split-dates: a Calendar tab after the cover, every date in its part's "
                         "colour")
    ap.add_argument("--rows", default="full", choices=["full", "capacity", "shown"],
                    help="with --xml: how tall each berth's box is: full (as built, the default), capacity (a row "
                         "for each 4 cars it holds) or shown (only the rows its units need); a note with no room "
                         "goes in a hover note on the berth's name")
    ap.add_argument("--operators", default="",
                    help="with --next-list: only these operators' units, e.g. SNGX,TLGN (SNGX, TLGN, Other; "
                         "default: all)")
    ap.add_argument("--period", default="", metavar="FIRST:LAST",
                    help="with --xml: a dated chart of these nights, e.g. 2027-05-14:2027-06-04, in place of the "
                         "standard week, each date's diagrams those valid on it; give every XML of the timetables "
                         "that run then (LTP and STP, of both timetables across a change)")
    ap.add_argument("--sheets", default="whole", choices=["whole", "weekly", "both"],
                    help="with --period: a sheet for each location across every night (whole, the default), a sheet "
                         "for each week (weekly) or both")
    ap.add_argument("--original", nargs="+", help="the Attune XMLs the chart was made from")
    ap.add_argument("--updated", nargs="+", help="the changed Attune XMLs")
    ap.add_argument("--issue", default="", help="the issue shown under the cover's title, e.g. 'Proof 2' or 'Final' "
                                                "(the title is the timetable the XML is for)")
    ap.add_argument("--colour", default="",
                    help="highlight colour: a name (" + ", ".join(PRESET_COLOURS) + ") or RRGGBB")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    blank_only = [("--timetable", a.timetable), ("--from", a.date_from), ("--to", a.date_to)]
    if a.blank:
        extra = [flag for flag, value in [("--chart", a.chart), ("--compare", a.compare), ("--original", a.original),
                                          ("--updated", a.updated), ("--colour", a.colour), ("--others", a.others),
                                          ("--counts", a.counts), ("--next-list", a.next_list),
                                          ("--split-dates", a.split_dates), ("--mark-activities", a.mark_activities),
                                          ("--mark-splits", a.mark_splits), ("--mark-all-splits", a.mark_all_splits),
                                          ("--mark-rules", a.mark_rules), ("--rules", a.rules),
                                          ("--short-weeks", a.short_weeks), ("--each-split", a.each_split),
                                          ("--next-day", a.next_day != "attune"), ("--cell-notes", a.cell_notes),
                                          ("--only-changed", a.only_changed), ("--calendar", a.calendar),
                                          ("--colour-key", a.colour_key), ("--operators", a.operators),
                                          ("--maint", a.maint)] if value]
        if a.xml:
            extra += [flag for flag, value in blank_only if value]
        if extra:
            ap.error(f"{', '.join(extra)} cannot be used with --blank" + (" and --xml (the XML gives the "
                                                                           "timetable and dates)" if a.xml else ""))
        if a.layout and a.operator != "SNGX":
            ap.error(f"--layout cannot be used with --operator {a.operator}")
        if bool(a.date_from) != bool(a.date_to):
            ap.error("--from and --to go together")
        from rstools.berthing import engine
        from rstools.berthing.xmlread import BerthingError
        try:
            res = engine.blank(a.operator, a.layout, a.xml or [], a.out, a.name, a.issue, a.timetable, a.date_from,
                               a.date_to, a.leave_out, a.add, log=print, show_notes=not a.no_notes,
                               summary=a.summary)
        except BerthingError as exc:
            _fail(exc)
        print(res.summary)
        for w in res.warnings:
            print("Warning:", w)
        print("Saved:", res.chart)
        return
    if not (a.xml or a.chart or a.compare):
        ap.error("one of --xml, --chart, --compare or --blank is required")
    used_blank = [flag for flag, value in blank_only if value]
    if used_blank:
        ap.error(f"{', '.join(used_blank)} can only be used with --blank")
    chart_only = [("--operator", a.operator != "SNGX"), ("--leave-out", a.leave_out), ("--add", a.add),
                  ("--mark-activities", a.mark_activities), ("--mark-splits", a.mark_splits),
                  ("--mark-all-splits", a.mark_all_splits), ("--mark-rules", a.mark_rules), ("--rules", a.rules)]
    ignored = {"--compare": [("--layout", a.layout), ("--issue", a.issue), ("--original", a.original),
                             ("--updated", a.updated), ("--others", a.others), ("--no-notes", a.no_notes)]
                + chart_only,
               "--xml": [("--original", a.original), ("--updated", a.updated), ("--colour", a.colour)],
               "--chart": [("--layout", a.layout), ("--next-list", a.next_list), ("--split-dates", a.split_dates),
                           ("--short-weeks", a.short_weeks), ("--each-split", a.each_split),
                           ("--calendar", a.calendar), ("--rows", a.rows != "full")]
               + chart_only}
    ignored["--compare"] += [("--next-day", a.next_day != "attune"), ("--next-list", a.next_list),
                             ("--split-dates", a.split_dates), ("--short-weeks", a.short_weeks),
                             ("--each-split", a.each_split), ("--cell-notes", a.cell_notes),
                             ("--calendar", a.calendar), ("--maint", a.maint), ("--rows", a.rows != "full")]
    used = "--compare" if a.compare else "--xml" if a.xml else "--chart"
    extra = [flag for flag, value in ignored[used] if value]
    if extra:
        ap.error(f"{', '.join(extra)} cannot be used with {used}")
    if a.xml and a.layout and a.operator != "SNGX":
        ap.error(f"--layout cannot be used with --operator {a.operator} (its chart is laid out from the XML)")
    if a.next_list:
        chart_flags = [flag for flag, value in [("--layout", a.layout), ("--issue", a.issue), ("--counts", a.counts),
                                                ("--summary", a.summary), ("--others", a.others),
                                                ("--leave-out", a.leave_out), ("--add", a.add),
                                                ("--no-notes", a.no_notes), ("--operator", a.operator != "SNGX"),
                                                ("--mark-activities", a.mark_activities),
                                                ("--mark-splits", a.mark_splits),
                                                ("--mark-all-splits", a.mark_all_splits),
                                                ("--mark-rules", a.mark_rules),
                                                ("--only-changed", a.only_changed), ("--calendar", a.calendar),
                                                ("--colour-key", a.colour_key), ("--maint", a.maint),
                                                ("--rows", a.rows != "full")]
                       if value]
        if chart_flags:
            ap.error(f"{', '.join(chart_flags)} cannot be used with --next-list (it makes a list, not a chart)")
    if a.depot_acts and not a.mark_activities:
        ap.error("--depot-acts is used with --mark-activities")
    if a.mark_splits and not a.split_dates:
        ap.error("--mark-splits needs --split-dates")
    if a.calendar and not a.split_dates:
        ap.error("--calendar needs --split-dates")
    if a.operators and not a.next_list:
        ap.error("--operators needs --next-list (a chart is one operator's: --operator)")
    ops = _operators(ap, a.operators)
    if a.xml and a.only_changed and not a.mark_splits:
        ap.error("--only-changed with --xml needs --mark-splits (a new chart has no other highlights)")
    if a.mark_all_splits and not a.mark_splits:
        ap.error("--mark-all-splits needs --mark-splits")
    if a.rules and not (a.mark_rules or a.next_list):
        ap.error("--rules needs --mark-rules or --next-list")
    wrong = [p for p in a.rules if not p.lower().endswith((".pdf", ".docx"))]
    if wrong:
        ap.error(f"--rules takes TPRs (.pdf) and rule books (.docx), not {', '.join(wrong)}")
    colour = _colour(ap, a.colour)
    if a.chart and not (a.original and a.updated):
        ap.error("--chart needs --original XML and --updated XML")
    if (a.period or a.sheets != "whole") and not a.xml:
        ap.error("--period and --sheets need --xml")
    if a.sheets != "whole" and not a.period:
        ap.error("--sheets needs --period")
    if a.period:
        not_dated = [flag for flag, value in [("--next-list", a.next_list), ("--split-dates", a.split_dates),
                                               ("--each-split", a.each_split), ("--short-weeks", a.short_weeks),
                                               ("--colour-key", a.colour_key),
                                               ("--next-day", a.next_day != "attune")] if value]
        if not_dated:
            ap.error(f"{', '.join(not_dated)} cannot be used with --period (a dated chart)")
        from rstools.statspack.period import PeriodError, parse_date
        first, _sep, last = a.period.partition(":")
        try:
            d1, d2 = parse_date(first, "first night"), parse_date(last or first, "last night")
        except PeriodError as exc:
            ap.error(f"--period: {exc}")
        from rstools.berthing import dated
        from rstools.berthing.xmlread import BerthingError as _BE
        try:
            res = dated.generate(a.xml, d1, d2, a.layout, a.out, a.name, a.issue, log=print, counts=a.counts,
                                 operator=a.operator, leave_out=a.leave_out, add=a.add, show_notes=not a.no_notes,
                                 sheets=a.sheets, cell_notes=a.cell_notes, only_changed=a.only_changed,
                                 others=a.others, summary=a.summary, rule_files=a.rules,
                                 activity_colours=_activity_colours() if a.mark_activities else None,
                                 rule_colours=_rule_colours() if a.mark_rules else None, maint=a.maint,
                                 rows=a.rows, depots_done=a.depot_acts)
        except (dated.DatedError, _BE) as exc:
            _fail(exc)
        print(res.summary)
        for w in res.warnings:
            print(("Note: " if w in res.notes else "Warning: ") + w)
        print("Saved:", res.chart)
        return
    from rstools.berthing import engine
    from rstools.berthing.xmlread import BerthingError
    names = {}
    if a.split_dates or a.each_split:
        from rstools.datesplit import load_names
        names = load_names()

    def listed(part: str = ""):
        return engine.next_day_list(a.xml, a.out, a.name, a.next_day, a.split_dates, names, log=print,
                                    rule_files=a.rules, short_weeks=a.short_weeks, part=part, operators=ops,
                                    cell_notes=a.cell_notes)

    def chart(part: str = ""):
        return engine.generate(a.xml, a.layout, a.out, a.name, a.issue, log=print, counts=a.counts,
                             operator=a.operator, leave_out=a.leave_out, add=a.add, others=a.others,
                             show_notes=not a.no_notes, summary=a.summary, next_day=a.next_day,
                             split_dates=a.split_dates, split_names=names,
                             activity_colours=_activity_colours() if a.mark_activities else None,
                             split_colours=_kept_split_colours() if a.mark_splits else None,
                             split_all=a.mark_all_splits, rule_files=a.rules,
                             rule_colours=_rule_colours() if a.mark_rules else None,
                             short_weeks=a.short_weeks, part=part, cell_notes=a.cell_notes,
                             only_changed=a.only_changed, calendar=a.calendar, colour_key=a.colour_key,
                             maint=a.maint, rows=a.rows, depots_done=a.depot_acts)
    try:
        if a.xml:
            run = listed if a.next_list else chart
            res = (engine.each_part(a.xml, run, "" if a.next_list else a.operator, print, a.short_weeks,
                                    "" if a.next_list else a.layout)
                   if a.each_split else run())
        elif a.chart:
            res = engine.add_round(a.chart, a.original, a.updated, colour or engine.unused_colour(a.chart), a.out,
                                   a.name, a.issue,
                                   log=print, counts=a.counts, others=a.others, show_notes=not a.no_notes,
                                   summary=a.summary, next_day=a.next_day, cell_notes=a.cell_notes,
                                   only_changed=a.only_changed, colour_key=a.colour_key, maint=a.maint)
        else:
            res = engine.compare_charts(a.compare[0], a.compare[1], colour or "FFFF00", a.out, a.name, log=print,
                                        counts=a.counts, summary=a.summary, only_changed=a.only_changed,
                                        colour_key=a.colour_key)
    except BerthingError as exc:
        _fail(exc)
    print(res.summary)
    for line in engine.log_lines(res):
        print(line)
    print("Saved:", res.chart)
    if res.report:
        print("Saved:", res.report)


def date_splits_cli(argv):
    ap = _parser(prog="TrainPlanningTools date-splits",
                 description="Save a report of the parts of an Attune XML's timetable where the diagrams change "
                             "(date splits): the main part, crossover and short weeks, what each part changes, and "
                             "what needs checking (periods that overlap, temporary changes)")
    ap.add_argument("xml", nargs="+", help="the Attune XML (and the STP XML)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    ap.add_argument("--show-staggers", action="store_true", help="show a staggered change (one that starts on "
                    "different weekdays) as a part of its own, not in the part it belongs to")
    ap.add_argument("--operators", default="", help="only these operators' diagrams, e.g. SNGX,TLGN (SNGX, TLGN, "
                    "Other; default: all)")
    ap.add_argument("--tabs", default="", help="tabs to add, e.g. trains,crew (trains, crew, stations, stock, "
                    "calendar, groups; default: none)")
    a = _local_out(ap, ap.parse_args(argv))
    if len(a.xml) > 2:
        ap.error("give at most two XMLs: the LTP one and the STP one")
    ops = _operators(ap, a.operators)
    from rstools.berthing.splitcheck import TABS
    tabs = [t.strip().lower() for t in a.tabs.split(",") if t.strip()]
    if any(t not in TABS for t in tabs):
        ap.error(f"--tabs takes {', '.join(TABS)}")
    for path in a.xml:
        if not os.path.isfile(path):
            ap.error(f"this file could not be found: {path}")
    from rstools.berthing import splitcheck
    from rstools.berthing.xmlread import BerthingError
    from rstools.datesplit import load_names
    try:
        res = splitcheck.check(a.xml, a.out, a.name, load_names(), log=print, show_staggers=a.show_staggers,
                               operators=ops, tabs=tabs)
    except BerthingError as exc:
        _fail(exc)
    print(res.summary)
    for w in res.warnings:
        print("Note:", w)
    print("Saved:", res.chart)


def merge_check_cli(argv):
    ap = _parser(prog="TrainPlanningTools merge-check",
                 description="Save a check of a whole-week Attune XML for weekday versions (MO, TO, WO, ThO, FO) of "
                             "unit diagrams, trains and crew turns that could be one version, with a suggested "
                             "renumbering and the steps for Attune")
    ap.add_argument("xml", help="the Attune XML of the whole week")
    ap.add_argument("--vpt", default="", help="the same plan's Attune VPT export (optional): the trains compared in "
                    "full (lines, allowances, timing loads)")
    ap.add_argument("--after", default="", help="the Attune XML after the merges: checked to run the same on every "
                    "date")
    ap.add_argument("--any-days", action="store_true", help="put any weekdays together (MWFO), not only "
                    "neighbouring ones (MTWO)")
    ap.add_argument("--operators", default="", help="only these operators' diagrams, e.g. SNGX,TLGN (SNGX, TLGN, "
                    "Other; default: all)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    ops = _operators(ap, a.operators)
    if a.vpt and not a.vpt.lower().endswith(".vpt"):
        ap.error(f"--vpt takes .vpt files, not {os.path.basename(a.vpt)}")
    for path in [a.xml] + [p for p in (a.vpt, a.after) if p]:
        if not os.path.isfile(path):
            ap.error(f"this file could not be found: {path}")
    from rstools.statspack import merges
    try:
        path, summary = merges.run(a.xml, a.out, a.name, "any" if a.any_days else "neighbours",
                                   ops, a.after, log=print, vpt=a.vpt)
    except merges.MergeError as exc:
        _fail(exc)
    print(summary)
    print("Saved:", path)


def change_summary_cli(argv):
    ap = _parser(prog="TrainPlanningTools change-summary",
                 description="Save a Word document summarising the changes between two timetables: grouped by what "
                             "they share (a retime across a service group, stops added or dropped, a section's "
                             "running time, platforms, trains added or removed, formations), each followed through "
                             "to the unit diagrams, with its evidence and a Reason line")
    ap.add_argument("--old", nargs="+", required=True, help="the old timetable's Attune XML (and its STP XMLs), "
                    "and its VPT to split running time changes into allowances and the sectional running time")
    ap.add_argument("--new", nargs="+", required=True, help="the new timetable's Attune XML (and its STP XMLs), "
                    "and its VPT")
    ap.add_argument("--old-tprs", nargs="+", default=[], help="the TPR PDFs in force with the old timetable")
    ap.add_argument("--new-tprs", nargs="+", default=[], help="the TPR PDFs for the new timetable")
    ap.add_argument("--old-s4", nargs="+", default=[], help="the Section 4 PDFs in force with the old timetable")
    ap.add_argument("--new-s4", nargs="+", default=[], help="the Section 4 PDFs for the new timetable")
    ap.add_argument("--loadings", nargs="+", default=[], help="GTR's passenger loading workbooks from the old "
                    "timetable (evidence of crowding)")
    ap.add_argument("--reasons-from", nargs="+", default=[], help="change summaries made earlier, with their Reason "
                    "lines filled in: the reasons are suggested when the same change turns up again")
    ap.add_argument("--no-real-running", action="store_true", help="leave out real running from Live's records")
    ap.add_argument("--operators", default="", help="only these operators' diagrams, e.g. SNGX,TLGN (SNGX, TLGN, "
                    "Other; default: all)")
    ap.add_argument("--passenger-only", action="store_true", help="passenger trains only (no empty stock)")
    ap.add_argument("--major-only", action="store_true", help="major changes only: no platform changes, "
                    "renumbering or smaller changes, and no retimes or running time changes under 3 minutes")
    ap.add_argument("--service-groups", default="", help="only these service groups, e.g. 1A,2H")
    ap.add_argument("--simple", action="store_true", help="a line for each service group, then each group of "
                    "changes in one row")
    ap.add_argument("--by-service-group", action="store_true", help="the groups of changes by service group, not "
                    "largest first")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .docx")
    a = _local_out(ap, ap.parse_args(argv))
    ops = _operators(ap, a.operators)
    checks = [(a.old + a.new, (".xml", ".vpt"), "Attune XML or VPT"),
              (a.old_tprs + a.new_tprs + a.old_s4 + a.new_s4, ".pdf", "PDF"),
              (a.loadings, ".xlsx", "loading workbook"), (a.reasons_from, ".docx", "change summary")]
    for paths, ext, what in checks:
        for path in paths:
            if not path.lower().endswith(ext):
                shown = " / ".join(ext) if isinstance(ext, tuple) else ext
                ap.error(f"{os.path.basename(path)} is not a{'n' if what[0] in 'AEIOU' else ''} {what} ({shown})")
            if not os.path.isfile(path):
                ap.error(f"this file could not be found: {path}")
    for old, new, what in ((a.old_tprs, a.new_tprs, "TPRs"), (a.old_s4, a.new_s4, "Section 4 documents")):
        if bool(old) != bool(new):
            ap.error(f"give the {what} of both timetables (--old-... and --new-...), or neither")
    from rstools import changesummary
    try:
        view = changesummary.View(a.passenger_only, a.major_only, changesummary.view_groups(a.service_groups),
                                  changesummary.SIMPLE if a.simple else changesummary.FULL,
                                  changesummary.BY_GROUP if a.by_service_group else changesummary.BY_SIZE)
        res = changesummary.run(a.old, a.new, a.out, a.name, ops, (a.old_tprs, a.new_tprs), (a.old_s4, a.new_s4),
                                a.loadings, a.reasons_from, not a.no_real_running, log=print, view=view)
    except changesummary.SummaryError as exc:
        _fail(exc)
    print(res.summary)
    print("Saved:", res.path)


def _date_span(ap, text: str, flag: str):
    """FIRST:LAST (2026-11-02:2026-11-27 or 02/11/2026:27/11/2026) as two dates, else the parser's error."""
    from rstools.statspack.period import PeriodError, parse_date
    parts = text.split(":")
    if len(parts) != 2:
        ap.error(f"{flag}: give the first and last dates as FIRST:LAST, e.g. 2026-11-02:2026-11-27")
    try:
        return parse_date(parts[0], "first date"), parse_date(parts[1], "last date")
    except PeriodError as exc:
        ap.error(f"{flag}: {exc}")


def change_check_cli(argv):
    ap = _parser(prog="TrainPlanningTools change-check",
                 description="Check whether the changes a change summary gives reasons for worked: for each Reason "
                             "line filled in, the changed trains against similar unchanged trains before and after "
                             "the change, from HSP (with the key saved in Settings > Accounts and keys) and Live "
                             "records on this PC. Saved as a Word document")
    ap.add_argument("--summary", required=True, help="the change summary (.docx) with its Reason lines filled in")
    ap.add_argument("--old", nargs="+", required=True, help="the old timetable's Attune XML (and its STP XMLs)")
    ap.add_argument("--new", nargs="+", required=True, help="the new timetable's Attune XML (and its STP XMLs)")
    ap.add_argument("--before", required=True, metavar="FIRST:LAST",
                    help="days of the old timetable, e.g. 2026-09-07:2026-11-27 (8 to 12 weeks is best)")
    ap.add_argument("--after", required=True, metavar="FIRST:LAST",
                    help="days of the new timetable, e.g. 2027-01-04:2027-03-26 (at least 4 weeks of each kind of day)")
    ap.add_argument("--days", default="", metavar="CODE",
                    help="the days of the week as a days-run code, e.g. SX, SO, SuO (default: every day)")
    ap.add_argument("--source", choices=["both", "hsp", "live"], default="both",
                    help="HSP, Live records on this PC, or both (default both)")
    ap.add_argument("--records", default="", help="a folder of Live records (default: this PC's)")
    ap.add_argument("--old-loadings", nargs="+", default=[], help="GTR's loading workbooks from the old timetable")
    ap.add_argument("--new-loadings", nargs="+", default=[], help="GTR's loading workbooks from the new timetable")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .docx")
    a = _local_out(ap, ap.parse_args(argv))
    from rstools import changecheck
    from rstools.days import days_of_code
    weekdays = tuple(sorted(days_of_code(a.days))) if a.days else tuple(range(7))
    if not weekdays:
        ap.error("--days: give a days-run code, e.g. SX, SO or SuO")
    periods = changecheck.Periods(_date_span(ap, a.before, "--before"), _date_span(ap, a.after, "--after"),
                                  weekdays)
    problem = changecheck.check_periods(periods)
    if problem:
        ap.error(problem)
    for paths, ext, what in (([a.summary], ".docx", "change summary"), (a.old + a.new, ".xml", "Attune XML"),
                             (a.old_loadings + a.new_loadings, ".xlsx", "loading workbook")):
        for path in paths:
            if not path.lower().endswith(ext):
                ap.error(f"{os.path.basename(path)} is not a{'n' if what[0] in 'AEIOU' else ''} {what} ({ext})")
            if not os.path.isfile(path):
                ap.error(f"this file could not be found: {path}")
    if a.records and not os.path.isdir(a.records):
        ap.error(f"--records: this folder could not be found: {a.records}")
    key = ""
    if a.source != "live":
        from rstools.livefeed import account
        key = account.hsp_key()
        if not key:
            _fail(changecheck.CheckError("Add your Rail Data Marketplace key for HSP in Settings > Accounts and "
                                         "keys (in the window), or use --source live."))
    try:
        res = changecheck.run(a.summary, a.old, a.new, periods, a.out, a.name, a.source, key, a.records or None,
                              (a.old_loadings, a.new_loadings), log=print)
    except changecheck.CheckError as exc:
        _fail(exc)
    print(res.summary)
    print("Saved:", res.path)


def crowding_cli(argv):
    ap = _parser(prog="TrainPlanningTools crowding",
                 description="Check crowding and performance: the worst trains for crowding (GTR's passenger "
                             "loadings), delays and runs with no arrival recorded (Live records, HSP or both), the "
                             "reasons the evidence suggests, and fixes checked against the plan and the rules you "
                             "confirmed. Saved as a Word report and a workbook of the full list")
    ap.add_argument("--xml", nargs="+", required=True, help="the Attune XML (and its STP XMLs)")
    ap.add_argument("--loadings", nargs="+", required=True,
                    help="GTR's passenger loading workbooks, one for each period")
    ap.add_argument("--days", default="SX", metavar="CODE",
                    help="the days of the week as a days-run code, e.g. SX, SO, SuO (default SX)")
    ap.add_argument("--source", choices=["live", "hsp", "both", "none"], default="live",
                    help="real running from Live records on this PC, HSP, both, or none (default live)")
    ap.add_argument("--running", default="", metavar="FIRST:LAST",
                    help="days of real running, e.g. 2026-10-18:2026-11-14 (default: the loadings' days)")
    ap.add_argument("--records", default="", help="a folder of Live records (default: this PC's)")
    ap.add_argument("--operators", default="", help="only these operators' trains, e.g. SNGX,TLGN (or Other)")
    ap.add_argument("--tpr", nargs="+", default=[], metavar="TPR.pdf",
                    help="the routes' Timetable Planning Rules: headways, minimum turn-rounds and platform lengths "
                         "for the fixes (default: 3 and 4 minutes, and the lengths of the TPRs added on the track "
                         "map with Maps > Add PDFs...)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .docx")
    a = _local_out(ap, ap.parse_args(argv))
    from rstools import crowding, crowdreport
    from rstools.days import days_of_code
    weekdays = tuple(sorted(days_of_code(a.days)))
    if not weekdays:
        ap.error("--days: give a days-run code, e.g. SX, SO or SuO")
    dates = _date_span(ap, a.running, "--running") if a.running else None
    if dates and dates[0] > dates[1]:
        ap.error("--running: the dates are the wrong way round: put the earlier date first")
    for paths, ext, what in ((a.xml, ".xml", "Attune XML"), (a.loadings, ".xlsx", "loading workbook"),
                             (a.tpr, ".pdf", "Timetable Planning Rules PDF")):
        for path in paths:
            if not path.lower().endswith(ext):
                ap.error(f"{os.path.basename(path)} is not a{'n' if what[0] in 'AEIOU' else ''} {what} ({ext})")
            if not os.path.isfile(path):
                ap.error(f"this file could not be found: {path}")
    if a.records and not os.path.isdir(a.records):
        ap.error(f"--records: this folder could not be found: {a.records}")
    operators = tuple(_operators(ap, a.operators))
    key = ""
    if a.source in ("hsp", "both"):
        from rstools.livefeed import account
        key = account.hsp_key()
        if not key:
            _fail(crowding.CrowdingError("Add your Rail Data Marketplace key for HSP in Settings > Accounts and "
                                         "keys (in the window), or use --source live."))
    q = crowding.Query(tuple(a.xml), tuple(a.loadings), weekdays, a.source, dates, operators,
                       a.records or None, tuple(a.tpr))
    try:
        res = crowdreport.run(q, a.out, a.name, key, log=print)
    except crowding.CrowdingError as exc:
        _fail(exc)
    print(res.summary)
    print("Saved:", res.path)
    print("Saved:", res.workbook)


def robustness_cli(argv):
    from rstools import robust
    ap = _parser(prog="TrainPlanningTools robustness",
                 description="Check how robust a plan is, from real running: tight unit turnarounds, connections at "
                             "interchanges, platform use against the plan, last period's delays replayed through "
                             "the unit diagrams and crew reliefs, or risky crew changeovers; each can compare the "
                             "plan that ran with a new one. "
                             "Saved as a Word report and a workbook")
    ap.add_argument("--check", choices=list(robust.CHECKS), required=True, help="which check to run")
    ap.add_argument("--xml", nargs="+", required=True, help="the Attune XML of the plan that ran (and its STP XMLs)")
    ap.add_argument("--new", nargs="+", default=[], metavar="NEW.xml",
                    help="a new plan's Attune XML (and its STP XMLs) to compare with it")
    ap.add_argument("--days", default="SX", metavar="CODE",
                    help="the days of the week as a days-run code, e.g. SX, SO, SuO (default SX)")
    ap.add_argument("--source", choices=list(robust.SOURCES), default="live",
                    help="real running from Live records on this PC, HSP (asked about the tightest turnarounds or "
                         "connections only) or both (default live; platforms and replay: live only)")
    ap.add_argument("--running", default="", metavar="FIRST:LAST",
                    help="days of real running, e.g. 2026-10-18:2026-11-14 (default: the replay's last rail period; "
                         "the other checks' last 28 days)")
    ap.add_argument("--records", default="", help="a folder of Live records (default: this PC's)")
    ap.add_argument("--operators", default="", help="only these operators' trains, e.g. SNGX,TLGN (or Other)")
    ap.add_argument("--tpr", nargs="+", default=[], metavar="TPR.pdf",
                    help="the routes' Timetable Planning Rules: minimum turnarounds (default 4 minutes)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .docx")
    a = _local_out(ap, ap.parse_args(argv))
    from rstools import robustreport
    from rstools.days import days_of_code
    weekdays = tuple(sorted(days_of_code(a.days)))
    if not weekdays:
        ap.error("--days: give a days-run code, e.g. SX, SO or SuO")
    dates = _date_span(ap, a.running, "--running") if a.running else None
    if dates and dates[0] > dates[1]:
        ap.error("--running: the dates are the wrong way round: put the earlier date first")
    for paths, ext, what in ((a.xml + a.new, ".xml", "Attune XML"), (a.tpr, ".pdf", "Timetable Planning Rules PDF")):
        for path in paths:
            if not path.lower().endswith(ext):
                ap.error(f"{os.path.basename(path)} is not a{'n' if what[0] in 'AEIOU' else ''} {what} ({ext})")
            if not os.path.isfile(path):
                ap.error(f"this file could not be found: {path}")
    if a.records and not os.path.isdir(a.records):
        ap.error(f"--records: this folder could not be found: {a.records}")
    operators = tuple(_operators(ap, a.operators))
    q = robust.Query(tuple(a.xml), a.check, tuple(a.new), weekdays, a.source, dates, operators, a.records or None,
                     tuple(a.tpr))
    problem = robust.check_query(q)
    if problem:
        ap.error(problem)
    key = ""
    if a.source in ("hsp", "both"):
        from rstools.livefeed import account
        key = account.hsp_key()
        if not key:
            _fail(robust.RobustError("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys "
                                     "(in the window), or use --source live."))
    try:
        res = robustreport.run(q, a.out, a.name, key, log=print)
    except robust.RobustError as exc:
        _fail(exc)
    print(res.summary)
    print("Saved:", res.path)
    print("Saved:", res.workbook)


def check_pc_cli(argv):
    ap = _parser(prog="TrainPlanningTools check-pc",
                 description="Check this PC (as Help > Check this PC... does): the sample files built into the app "
                             "run through every tool and compared with their expected results, the outputs opened "
                             "in Excel and Word, the start-up and a save timed, the network tried and the error log "
                             "summed up, in one dated report with no names or paths")
    ap.add_argument("--samples-only", action="store_true",
                    help="only the sample files, compared with their expected results (exit code 1 if any differ; "
                         "the release build runs this)")
    ap.add_argument("--no-office", action="store_true", help="leave out opening the outputs in Excel and Word")
    ap.add_argument("--xml", default="", help="your own Attune XML of a whole week (optional)")
    ap.add_argument("--vpt", default="", help="the same plan's VPT (optional)")
    ap.add_argument("--trent", default="", help="the same plan's TRENT VehicleLayout29 print (optional)")
    ap.add_argument("--cwn", nargs=2, default=[], metavar=("A", "B"), help="two of your CWNs to compare (optional)")
    ap.add_argument("--compare", nargs=2, default=[], metavar=("FIRST", "SECOND"),
                    help="two reports: the outputs whose fingerprints differ (the same files run at work and at "
                         "home)")
    ap.add_argument("--out", default="", help="folder for the report (default: Downloads)")
    a = _local_out(ap, ap.parse_args(argv))
    from rstools.checkpc import check
    if a.compare:
        texts = []
        for path in a.compare:
            if not os.path.isfile(path):
                ap.error(f"this file could not be found: {path}")
            with open(path, encoding="utf-8") as fh:
                texts.append(fh.read())
        found = check.compare(*texts)
        if not check.fingerprints(texts[0]) or not check.fingerprints(texts[1]):
            ap.error("a report holds no fingerprints: give two PC check reports")
        print("\n".join(found) if found else "Every output has the same fingerprint in both reports.")
        sys.exit(1 if found else 0)
    real = {"xml": a.xml, "vpt": a.vpt, "trent": a.trent, "cwn_a": a.cwn[0] if a.cwn else "",
            "cwn_b": a.cwn[1] if a.cwn else ""}
    for path in [p for p in real.values() if p]:
        if not os.path.isfile(path):
            ap.error(f"this file could not be found: {path}")
    if a.samples_only and any(real.values()):
        ap.error("--samples-only runs the sample files alone: leave out your own files")
    only = a.samples_only
    opts = check.Options(samples=True, office=not (a.no_office or only), start=not only, network=not only,
                         real={k: v for k, v in real.items() if v}, output_folder=a.out)
    outcome = check.run(opts, say=print)
    text = check.report_text(outcome)
    if only:
        print(text.split("\nSpeed\n")[0])
        bad = [v for v in outcome.samples if v["state"] != "same"]
        sys.exit(1 if bad else 0)
    path = check.save_report(text, a.out)
    print(text)
    print("Saved:", path)


TT_SET_OPTIONS = (("xmls", "--xml"), ("stp_xmls", "--stp-xml"), ("vpts", "--vpt"), ("trent", "--trent"),
                  ("crew_prints", "--crew-prints"), ("compendiums", "--compendiums"), ("cwns", "--cwn"),
                  ("loadings", "--loadings"), ("section4", "--section4"), ("trackers", "--tracker"))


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
        return ("Date split parts: " if text[0].isdigit() else "") + text[0].upper() + text[1:] + "."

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
            new.left_out = ([k for k in checkall.KEYS if k not in a.checks] if a.checks is not None
                            else list(old.left_out) if old else [])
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


def exchange_cli(argv):
    ap = _parser(prog="TrainPlanningTools exchange",
                 description="The file exchange with your other PC (set it up in Settings > Accounts and keys): files "
                             "are encrypted on this PC and go through your private GitHub repository")
    sub = ap.add_subparsers(dest="action", required=True)
    send = sub.add_parser("send", help="send files to your other PC")
    send.add_argument("files", nargs="+", help="the files to send")
    get = sub.add_parser("get", help="fetch the files your other PC sent, decrypted under their own names")
    get.add_argument("--delete", action="store_true", help="delete them from GitHub once fetched")
    get.add_argument("--out", default="", help="folder to save them in (default: From my other PC beside the "
                                               "outputs)")
    sub.add_parser("list", help="what is waiting for this PC, and what this PC sent that is not fetched yet")
    a = ap.parse_args(argv)
    from rstools import exchange
    setup = exchange.load()
    if not setup.ready():
        ap.error("set up the file exchange first in Settings > Accounts and keys: "
                 f"{', '.join(setup.missing())} still needed")
    try:
        if a.action == "send":
            for path in a.files:
                if not os.path.isfile(path):
                    ap.error(f"this file could not be found: {path}")
            sent = exchange.send(a.files, setup, say=print)
            print(f"Sent {plural(sent, 'file')} to your {setup.other()} PC.")
        elif a.action == "get":
            if a.out:
                a = _local_out(get, a)
            folder = a.out or exchange.received_folder()
            problems: list = []                   # (a file that cannot be opened holds up none of the others)
            try:
                got = exchange.fetch(setup, folder, delete=a.delete, say=print, problems=problems)
            finally:
                exchange.save_state(setup)        # (what was fetched is kept, so it is not fetched again)
            for r in got:
                print("Saved:", r.path)
            print(f"{plural(len(got), 'file')} fetched" + (" and deleted from GitHub." if a.delete and got else "."))
            for text in problems:
                print("Warning:", text)
            if problems:
                sys.exit(1)
            return
        else:
            waiting = exchange.waiting(setup) or []
            old = exchange.stale(setup, days=0)
            print(f"Waiting for this PC: {plural(len(waiting), 'file')}.")
            print(f"Sent from this PC, not fetched yet: {plural(len(old), 'file')}"
                  + (f" (the oldest {max(x.age_days() for x in old):.0f} days)." if old else "."))
        exchange.save(setup)
    except exchange.ExchangeError as exc:
        _fail(exc)


def cwn_split_cli(argv):
    from cwn_compare.options import PRESET_COLOURS

    ap = _parser(prog="TrainPlanningTools cwn-split",
                 description="Save a copy of a CWN where each location tab that changes part way through the "
                             "timetable (a date split in the Attune XML's diagrams) has a tab for each part beside it")
    ap.add_argument("cwn", help="the CWN")
    ap.add_argument("--xml", nargs="+", required=True, help="the Attune XML the CWN was made from (and the STP XML)")
    ap.add_argument("--colour", default="", help="the colour changed diagrams are highlighted in: a name ("
                                                 + ", ".join(PRESET_COLOURS) + ") or RRGGBB (default yellow)")
    ap.add_argument("--short-weeks", action="store_true",
                    help="show short weeks (a week or less) and small splits (two weeks or less with 1 diagram in "
                         "20 or fewer changed) as parts of their own; by default short weeks are left out and small "
                         "splits taken into the part beside them")
    ap.add_argument("--each-split", action="store_true",
                    help="save a copy of the CWN for each part of the date splits the run shows")
    ap.add_argument("--calendar", action="store_true",
                    help="a Calendar tab at the end of each copy, every date in its part's colour")
    ap.add_argument("--only-changed", action="store_true",
                    help="mark only the words that changed in each diagram cell, in bold in a darker shade of the "
                         "colour, in place of filling the whole cell")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    colour = _colour(ap, a.colour, "FFFF00")
    for path in [a.cwn, *a.xml]:
        if not os.path.isfile(path):
            ap.error(f"this file could not be found: {path}")
    from cwn_compare.datesplit import SplitError, split_cwn
    from rstools.datesplit import load_names
    try:
        res = split_cwn(a.cwn, a.xml, a.out, a.name, colour, load_names(), log=print, short_weeks=a.short_weeks,
                        separate=a.each_split, calendar=a.calendar, only_changed=a.only_changed)
    except SplitError as exc:
        _fail(exc)
    print(res["summary"])
    for w in res["warnings"]:
        print("Warning:", w)
    for n in res.get("notes", []):
        print("Note:", n)


def cwn_build_cli(argv):
    ap = _parser(prog="TrainPlanningTools cwn-build",
                 description="Create a CWN from the Attune XML: a tab for each location with every train that "
                             "starts, calls or passes there, its units, inward working and berths, in TRENT's layout")
    ap.add_argument("xml", help="the Attune XML (its unit diagrams give the units)")
    ap.add_argument("--vpt", default="", help="the timetable's VPT: its activities show where a train reverses, "
                                              "attaches or detaches")
    ap.add_argument("--learn-from", default="", metavar="CWN",
                    help="an earlier CWN made in TRENT: its place names, tabs and route lines are used")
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
            ap.error(f"--week '{a.week}' is not a date (YYYY-MM-DD)")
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
    ap.add_argument("--layout", default="merged", choices=("merged", "separate"),
                    help="merged: each period's version under the first one's on one tab (default); separate: a "
                         "tab for each period beside each location tab")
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
    for w in res["warnings"]:
        print("Warning:", w)


def workings_berthing_cli(argv):
    ap = _parser(prog="TrainPlanningTools workings-berthing",
                                 description="Save a copy of platform workings (Victoria, London Bridge or "
                                             "Brighton) with each day's Berthing Arrangements made from its trains")
    ap.add_argument("--workings", required=True, help="the platform workings (.xlsx)")
    ap.add_argument("--xml", nargs="+", default=[], help="optional Attune XMLs: they give the siding road each "
                                                         "unit stands on")
    ap.add_argument("--others", nargs="+", default=[], metavar="FILE",
                    help="other operators' files (Attune XML, VPT, Network Rail CIF or Attune F3 print): their "
                         "units berthed at the platforms are added to the arrangements (the workings' own rows are "
                         "not changed)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    ap.add_argument("--cell-notes", nargs="+", default=[], choices=["units", "trains"], metavar="KIND",
                    help="a note on each platform's line showing its units (units) and the trains they come in and "
                         "leave on (trains)")
    a = _local_out(ap, ap.parse_args(argv))
    for path in [a.workings, *a.xml, *a.others]:
        if not os.path.isfile(path):
            ap.error(f"this file could not be found: {path}")
    from cwn_compare.workings_berthing import WorkingsError, add_berthing
    try:
        res = add_berthing(a.workings, a.xml, a.out, a.name, log=print, others=a.others, cell_notes=a.cell_notes)
    except WorkingsError as exc:
        _fail(exc)
    print(res.summary)                          # add_berthing has logged where it saved


def workings_check_cli(argv):
    ap = _parser(prog="TrainPlanningTools workings-check",
                 description="Save a copy of platform workings with each clash, train leaving or arriving past "
                             "another, train too long for its platform and arrival inside the platform "
                             "re-occupation margin marked, and a Platform Checks sheet listing them (platform "
                             "lengths and margins from the TPRs added on the track map with Maps > Add PDFs...)")
    ap.add_argument("workings", help="the platform workings (.xlsx)")
    ap.add_argument("--margin", type=float, default=None, help="minutes used where the TPRs give no platform "
                                                               "re-occupation margin (default 3)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    if a.margin is not None and not 0 <= a.margin <= 30:
        ap.error("--margin should be 0 to 30 minutes")
    if not os.path.isfile(a.workings):
        ap.error(f"this file could not be found: {a.workings}")
    from cwn_compare.workings_berthing import WorkingsError
    from cwn_compare.workings_check import run as check_workings
    try:
        res = check_workings(a.workings, a.out, a.name, log=print, margin=a.margin)
    except WorkingsError as exc:
        _fail(exc)
    print(res.summary)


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


def day_merge_cli(argv):
    """The day merge check, retired: its VPT details and near misses are part of merge-check (weekdays only)."""
    print("day-merge has been retired: run merge-check PLAN.xml --vpt PLAN.vpt instead (weekday versions only).",
          file=sys.stderr)
    sys.exit(2)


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


def crew_changes_cli(argv):
    ap = _parser(prog="TrainPlanningTools crew-changes",
                 description="Save a workbook of the changes between two timetables from the crew side, by depot: the "
                             "turns each changed train touches, connections and breaks a retime cuts, sign-on and "
                             "sign-off moved, trains sent where a depot's turns do not go or given a unit type they "
                             "do not use. The turns are the crew prints read under Settings > Crew rules, or --prints")
    ap.add_argument("--old", nargs="+", required=True, help="the old timetable's Attune XML (and its STP XMLs)")
    ap.add_argument("--new", nargs="+", required=True, help="the new timetable's Attune XML (and its STP XMLs)")
    ap.add_argument("--prints", nargs="+", default=[], help="TRENT crew diagram prints (Word) of the old timetable, "
                                                            "read for this run only")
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
        res = crewchanges.run(a.old, a.new, a.out, a.name, ops, log=print, prints=a.prints)
    except crewchanges.CrewChangesError as exc:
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
    ap.add_argument("--prints", nargs="+", default=[], help="TRENT crew diagram prints (Word), each put with the "
                                                            "timetable its turns' dates fall in")
    ap.add_argument("--periods", nargs="+", default=[], help="schemes or periods whose STP work to count, each "
                    "\"NAME: DD/MM/YYYY-DD/MM/YYYY\"")
    ap.add_argument("--weights", default="", help="weights for one overall figure, e.g. trains=1,diagrams=4,crew=3 "
                                                  "(default: none, each area on its own)")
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
    except workload.WorkError as exc:
        ap.error(str(exc))
    try:
        res = workload.run(a.xml, a.out, a.name, a.prints, a.periods, a.weights, ops, log=print)
    except workload.WorkError as exc:
        _fail(exc)
    print(res.summary)
    print(f"Saved {res.path}")


def rsid_check_cli(argv):
    ap = _parser(prog="TrainPlanningTools rsid-check",
                 description="Save a workbook of every passenger train's RSID checked against GTR's RSID rules: "
                             "missing, of another brand, used twice on a day, a portion with no partner, odd or even "
                             "against the headcode, outside its service group's range, different on other days")
    ap.add_argument("file", help="the timetable's Attune VPT export, or an RSID list (.csv or .xlsx) with a Full "
                                 "RSID column")
    ap.add_argument("--earlier", default="", help="the timetable before, as a VPT or RSID list: trains whose RSID "
                                                  "changed from it are listed")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    exts = (".vpt", ".csv", ".xlsx", ".xlsm")
    for path in (a.file, a.earlier):
        if not path:
            continue
        if not path.lower().endswith(exts):
            ap.error(f"{os.path.basename(path)} is not a VPT export or RSID list (.vpt, .csv or .xlsx)")
        if not os.path.isfile(path):
            ap.error(f"this file could not be found: {path}")
    from rstools import rsid
    try:
        res = rsid.run(a.file, a.earlier, a.out, a.name, log=print)
    except rsid.RsidError as exc:
        _fail(exc)
    print(res.summary)
    print(f"Saved {res.path}")


def crew_reliefs_cli(argv):
    from rstools import crewstands
    ap = _parser(prog="TrainPlanningTools crew-reliefs",
                 description="Save a workbook of where units stand long enough for a crew change at the relief "
                             "points the crew prints give (read under Settings > Crew rules), by station and hour, "
                             "with the walk between the platforms and to the signing-on point (the compendium's "
                             "walking times, else estimated from the map)")
    ap.add_argument("--xml", nargs="+", required=True, help="the timetable's Attune XML (and its STP XMLs)")
    ap.add_argument("--days", default="SX", help="days-run code (default SX: Mondays to Fridays)")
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
                             "rostering, diagram), from the running record kept while Live was on, traced to the "
                             "turns and depots of the crew prints read under Settings > Crew rules, by turn, depot, "
                             "day and hour")
    ap.add_argument("--dates", required=True, help="first and last date, YYYY-MM-DD:YYYY-MM-DD")
    ap.add_argument("--days", default="", help="days-run code, e.g. SX (default: every day)")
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


def crew_rules_cli(argv):
    ap = _parser(prog="TrainPlanningTools crew-rules",
                 description="Read crew diagram compendiums (Word) into the crew rules lists kept in the data folder "
                             "on this PC (as Settings > Crew rules does), work out the relief points from crew "
                             "prints, or list what is kept")
    ap.add_argument("compendiums", nargs="*", help="the compendium's Word files (the compendium, its taxi times, the "
                                                   "walking times); a compendium only in PDF gives its walking times")
    ap.add_argument("--prints", nargs="+", default=[], help="TRENT crew diagram prints saved as Word: work out the "
                                                            "relief points from them")
    ap.add_argument("--xml", nargs="+", default=[], help="with --prints: the Attune XMLs whose places the relief "
                                                         "points are linked to")
    a = ap.parse_args(argv)
    if a.xml and not a.prints:
        ap.error("--xml goes with --prints")
    for p in a.compendiums + a.prints + a.xml:
        if not os.path.isfile(p):
            ap.error(f"the file '{p}' does not exist")
    from rstools.crew import compendium
    if a.prints:
        from rstools.crew import reliefs
        from rstools.crew.prints import PrintError
        try:
            rows, work, turns, said = reliefs.read_prints(a.prints, a.xml)
        except (OSError, ValueError, PrintError) as exc:
            print(f"Error: {exc}")
            sys.exit(1)
        print(f"{said}. The relief points list has {len(reliefs.keep('relief_points', rows))} rows; "
              f"{len(work):,} trains worked are kept for the date splits report.")
        reliefs.keep("crew_work", work)
        reliefs.keep("crew_turns", turns)
    if a.compendiums:
        kept, errors = compendium.add(a.compendiums)
        for e in errors:
            print(f"Error: {e}")
        for name, n in kept.items():
            print(f"{compendium.LISTS[name][1].split(':')[0]}: {n}")
        if errors and not kept:
            sys.exit(1)
    if a.compendiums or a.prints:
        return
    for name, rows in compendium.load(warn=print).items():
        print(f"{compendium.LISTS[name][1].split(':')[0]}: {len(rows) if rows else 'not read'}")


def live_learn_cli(argv):
    ap = _parser(prog="TrainPlanningTools live-learn",
                 description="Learn what each bit of the train describer's signalling data means, for Live trains' "
                             "signals and track circuits. --hours listens with the Network Rail open data account "
                             "saved in Settings > Accounts and keys, "
                             "learning and recording as it goes (Ctrl+C stops it early); --work-out tries "
                             "every answer for every bit over the recordings, keeps the answers and saves a report")
    ap.add_argument("--hours", type=float, help="listen for this many hours (up to 720)")
    ap.add_argument("--no-record", action="store_true", help="with --hours: learn only, keep no recording")
    ap.add_argument("--work-out", action="store_true", help="work every bit out from the recordings")
    ap.add_argument("--recordings", default="", help="with --work-out: the folder of recordings (default: the ones "
                                                     "Live trains keeps)")
    ap.add_argument("--areas", default="", help="with --work-out: only these train describer areas, e.g. TB,XA")
    ap.add_argument("--no-keep", action="store_true", help="with --work-out: report only, keep nothing learned")
    ap.add_argument("--out", default="", help="with --work-out: the report's folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="with --work-out: the report's file name, without .csv")
    a = _local_out(ap, ap.parse_args(argv))
    if (a.hours is None) == (not a.work_out):
        ap.error("give either --hours or --work-out")
    if a.hours is not None and not 0 < a.hours <= 720:
        ap.error("--hours must be more than 0 and at most 720")
    if a.hours is not None and (a.recordings or a.areas or a.no_keep or a.out or a.name):
        ap.error("--recordings, --areas, --no-keep, --out and --name go with --work-out, not --hours")
    if a.work_out and a.no_record:
        ap.error("--no-record goes with --hours, not --work-out")
    if a.recordings and not os.path.isdir(a.recordings):
        ap.error(f"--recordings: the folder '{a.recordings}' does not exist")
    from rstools.livefeed import learn
    from rstools.livefeed.solve import SignallingError
    try:
        if a.hours is not None:
            try:
                n = learn.listen(a.hours, record=not a.no_record)
            except KeyboardInterrupt:
                print("Stopped.")
                return
            print(f"Done: {plural(n, 'bit')} of signalling known.")
            return
        areas = [x.strip().upper() for x in a.areas.split(",") if x.strip()] or None
        res = learn.work_out(a.recordings, areas, a.out, a.name, keep=not a.no_keep)
    except SignallingError as exc:
        _fail(exc)
    print(res.summary)
    if res.score:
        print(res.score)
    print("Saved:", res.report)


def running_cli(argv):
    ap = _parser(prog="TrainPlanningTools running",
                 description="Check running against the plan: how trains between two stations kept their booked "
                             "times on past days, and where they lost time, from HSP (Historical Service "
                             "Performance) with the key saved in Settings > Accounts and keys. Saved as Excel")
    ap.add_argument("--from", dest="frm", required=True, metavar="CRS", help="the first station's code, e.g. BTN")
    ap.add_argument("--to", required=True, metavar="CRS", help="the second station's code, e.g. VIC")
    ap.add_argument("--times", required=True, metavar="HHMM-HHMM",
                    help="booked departures from the first station between these times, e.g. 0700-1000")
    ap.add_argument("--dates", required=True, metavar="FIRST:LAST",
                    help="the days to look at, e.g. 2026-11-02:2026-11-27 (or 02/11/2026:27/11/2026)")
    ap.add_argument("--days", choices=["weekday", "saturday", "sunday"], default="weekday",
                    help="weekdays (Monday to Friday), Saturdays or Sundays (default weekday)")
    ap.add_argument("--operators", default="", help="only these operators' trains, e.g. GX,SN (Darwin's codes)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    import re
    from rstools.livefeed import hsp
    from rstools.statspack.period import PeriodError, parse_date
    times = re.fullmatch(r"\s*(\d{4})\s*-\s*(\d{4})\s*", a.times)
    if not times:
        ap.error("--times: give two times as HHMM-HHMM, e.g. 0700-1000")
    parts = a.dates.split(":")
    if len(parts) != 2:
        ap.error("--dates: give the first and last dates as FIRST:LAST, e.g. 2026-11-02:2026-11-27")
    try:
        first, last = parse_date(parts[0], "first date"), parse_date(parts[1], "last date")
    except PeriodError as exc:
        ap.error(f"--dates: {exc}")
    days = a.days.upper()
    tocs = [t.strip().upper() for t in a.operators.split(",") if t.strip()]
    if any(not re.fullmatch(r"[A-Z0-9]{2}", t) for t in tocs):
        ap.error("--operators: give Darwin's two-letter operator codes, e.g. GX,SN")
    problem = hsp.check_query(a.frm.strip().upper(), a.to.strip().upper(), times.group(1), times.group(2), first,
                              last, days)
    if problem:
        ap.error(problem)
    from rstools.livefeed import account, running
    key = account.hsp_key()
    if not key:
        _fail(hsp.HspError("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys "
                           "(in the window), then run this again."))
    try:
        path, summary, warning = running.run(key, a.frm, a.to, times.group(1), times.group(2), first, last, days,
                                             a.out, a.name, tocs, log=print)
    except hsp.HspError as exc:
        _fail(exc)
    print(summary)
    if warning:
        print("Warning:", warning)
    print("Saved:", path)


def delays_cli(argv):
    ap = _parser(prog="TrainPlanningTools delays",
                 description="Check delays for chosen services: how the trains of one or more headcodes, service "
                             "groups or corridors really ran between two dates, from HSP (with the key saved in "
                             "Settings > Accounts and keys) and Live records on this PC, matched to the trains "
                             "of an Attune XML. Saved as Excel")
    ap.add_argument("xml", help="the Attune XML of the timetable that ran")
    ap.add_argument("--trains", required=True,
                    help="headcodes, service groups or corridors, separated by commas, e.g. \"1F23, 2H\"")
    ap.add_argument("--dates", required=True, metavar="FIRST:LAST",
                    help="the days to look at, e.g. 2026-11-02:2026-11-27 (or 02/11/2026:27/11/2026)")
    ap.add_argument("--days", default="SX", metavar="CODE",
                    help="the days of the week as a days-run code, e.g. SX (weekdays, the default), SO, SuO, MSX")
    ap.add_argument("--source", choices=["both", "hsp", "live"], default="both",
                    help="HSP, Live records on this PC, or both (default both)")
    ap.add_argument("--late-daily", action="store_true",
                    help="add Late day after day: trains late at the same place on most days")
    ap.add_argument("--sections", action="store_true",
                    help="add Section running: each section's real running time against the planned one")
    ap.add_argument("--compare", default="", metavar="FIRST:LAST",
                    help="compare with a second range of dates (before and after a change)")
    ap.add_argument("--records", default="", help="a folder of Live records (default: this PC's)")
    ap.add_argument("--operators", default="", help="only the trains these operators' unit diagrams work, e.g. "
                    "SNGX,TLGN (SNGX, TLGN, Other; default: all)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    from rstools.days import days_of_code
    from rstools.livefeed import delays
    from rstools.statspack.period import PeriodError, parse_date

    def span(text: str, flag: str):
        parts = text.split(":")
        if len(parts) != 2:
            ap.error(f"{flag}: give the first and last dates as FIRST:LAST, e.g. 2026-11-02:2026-11-27")
        try:
            return parse_date(parts[0], "first date"), parse_date(parts[1], "last date")
        except PeriodError as exc:
            ap.error(f"{flag}: {exc}")
    d1, d2 = span(a.dates, "--dates")
    compare = span(a.compare, "--compare") if a.compare else None
    weekdays = tuple(sorted(days_of_code(a.days)))
    if not weekdays:
        ap.error("--days: give a days-run code, e.g. SX, SO or SuO")
    if a.records and not os.path.isdir(a.records):
        ap.error(f"--records: this folder could not be found: {a.records}")
    q = delays.Query(a.xml, a.trains, d1, d2, weekdays, a.source, a.late_daily, a.sections, compare,
                     tuple(_operators(ap, a.operators)))
    problem = delays.check_query(q)
    if problem:
        ap.error(problem)
    if not os.path.isfile(a.xml):
        ap.error(f"the XML could not be found: {a.xml}")
    key = ""
    if a.source != "live":
        from rstools.livefeed import account
        key = account.hsp_key()
        if not key:
            _fail(delays.DelayError("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys "
                                    "(in the window), or use --source live."))
    try:
        res = delays.run(q, a.out, a.name, key, log=print, records=a.records or None)
    except delays.DelayError as exc:
        _fail(exc)
    print(res.summary)
    if res.warning:
        print("Warning:", res.warning)
    print("Saved:", res.path)


def trains_at_cli(argv):
    ap = _parser(prog="TrainPlanningTools trains-at",
                 description="List the trains at chosen locations: every train that calls, stops or passes at each "
                             "location on a date or over a range of dates, a tab each, with its times, planned "
                             "dwell, platform, operator and stock; optionally compared with another date or "
                             "timetable, and with the real dwells recorded (HSP, Live records). Saved as Excel")
    ap.add_argument("files", nargs="+", help="the timetable's files: its Attune XML, any STP XMLs and other "
                                             "operators' files (XML, VPT, CIF or F3 print)")
    ap.add_argument("--places", required=True, help="locations separated by semicolons: names as the XML names "
                    "them, TIPLOCs or CRS codes, e.g. \"Brighton; HHE; London Victoria\"")
    ap.add_argument("--dates", required=True, metavar="FIRST[:LAST]",
                    help="a date or the first and last dates, e.g. 2027-06-07 or 2027-06-07:2027-06-13")
    ap.add_argument("--days", default="", metavar="CODE",
                    help="with a range, only these days of the week as a days-run code, e.g. SX, SO, SuO (default all)")
    ap.add_argument("--show", default="calls,stops,passes,ecs", metavar="KINDS",
                    help="what to list, separated by commas: calls (passenger calls), stops (other stops), passes, "
                         "ecs (empty stock and other non-passenger trains); default all")
    ap.add_argument("--operators", default="", help="only these operators' trains, e.g. SNGX,TLGN (SNGX, TLGN, "
                    "Other, or another operator's code from its file; default all)")
    ap.add_argument("--compare", nargs="*", default=None, metavar="FILE",
                    help="compare with another timetable's files (none given: the same timetable, with "
                         "--compare-date)")
    ap.add_argument("--compare-date", default="", help="compare with this date (with one date listed)")
    ap.add_argument("--real", choices=["both", "hsp", "live"], default=None,
                    help="add the real dwells recorded on the dates listed (before today): HSP, Live records or both")
    ap.add_argument("--records", default="", help="a folder of Live records (default: this PC's)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    from rstools import placelist as PL
    from rstools.days import days_of_code
    from rstools.statspack.period import PeriodError, parse_date
    try:
        first, _sep, last = a.dates.partition(":")
        d1 = parse_date(first, "first date")
        d2 = parse_date(last, "last date") if last else d1
        on = parse_date(a.compare_date, "compare date") if a.compare_date else None
    except PeriodError as exc:
        ap.error(str(exc))
    weekdays = tuple(sorted(days_of_code(a.days))) if a.days else tuple(range(7))
    if not weekdays:
        ap.error("--days: give a days-run code, e.g. SX, SO or SuO")
    kinds = tuple(k.strip().lower() for k in a.show.split(",") if k.strip())
    if any(k not in PL.KINDS for k in kinds):
        ap.error(f"--show takes {', '.join(PL.KINDS)}")
    for f in list(a.files) + list(a.compare or []):
        if not os.path.isfile(f):
            ap.error(f"this file could not be found: {f}")
    if a.compare is not None and not a.compare and not on:
        ap.error("--compare without files needs --compare-date")
    if a.records and not os.path.isdir(a.records):
        ap.error(f"--records: this folder could not be found: {a.records}")
    q = PL.Query(tuple(a.files), tuple(p.strip() for p in a.places.split(";") if p.strip()), d1, d2, weekdays,
                 kinds, tuple(o.strip() for o in a.operators.split(",") if o.strip()), tuple(a.compare or ()), on,
                 a.real or "")
    problem = PL.check_query(q)
    if problem:
        ap.error(problem)
    key = ""
    if a.real in ("both", "hsp"):
        from rstools.livefeed import account
        key = account.hsp_key()
        if not key:
            _fail(PL.PlaceListError("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys "
                                    "(in the window), or use --real live."))
    try:
        res = PL.run(q, a.out, a.name, key, log=print, records=a.records or None)
    except PL.PlaceListError as exc:
        _fail(exc)
    print(res.summary)
    for w in res.warnings:
        print("Warning:", w)
    print("Saved:", res.path)


def stp_macro_cli(argv):
    ap = _parser(prog="TrainPlanningTools stp-macro",
                 description="Make the STP macro workbook (.xlsm) for STP planners, who do not have the app: five of "
                             "the app's tasks as Excel macros, with a Trial sheet that checks Excel runs them from the "
                             "shared drive. It is made with "
                             "this PC's Excel, which needs Trust access to the VBA project object model ticked")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsm")
    ap.add_argument("--check", action="store_true",
                    help="only list the macro modules inside the app (no Excel needed; the build runs this)")
    a = _local_out(ap, ap.parse_args(argv))
    from rstools import stpmacro
    if a.check:
        found = stpmacro.modules()
        if not found:
            _fail(stpmacro.MacroError("The app's macro modules are missing."))
        print("Macro modules:", ", ".join(os.path.basename(m) for m in found))
        return
    try:
        path = stpmacro.build(a.out, a.name, log=print)
    except stpmacro.MacroError as exc:
        _fail(exc)
    print("Saved:", path)


def selftest_cli(argv):
    """Checks the packaged exe (used by the build): its fast PDF reader reads an Attune print, the built-in
    Section 4 rule set and berthing layout are inside it, and the window opens with every tool, draws a track map
    scene and starts a helper process (tpt_qt.app.selftest)."""
    from rstools.timetable.prints import _pdfium_lines
    if argv and argv[0] in ("-h", "--help"):
        print("usage: TrainPlanningTools selftest ATTUNE_PRINT.pdf\n\nChecks the built exe: it reads an Attune print "
              "with PDFium, finds its built-in Section 4 rules and berthing layout, and opens the window with every "
              "tool and a track map scene. Exits with 1 if anything is wrong.")
        return
    path = argv[0] if argv else ""
    pages = _pdfium_lines(path) if path else None
    if not pages:
        print("Error: the fast PDF reader (PDFium) could not read", path or "(no file given)")
        sys.exit(1)
    print(f"PDFium OK: {plural(len(pages), 'page')}")
    from rstools import rules
    builtin = rules._builtin_data()
    if builtin is None:
        print("Error: the built-in Section 4 rule set is missing from the exe")
        sys.exit(1)
    print(f"Rules OK: {rules.BUILT_IN_S4}, {len(builtin['possessions'])} possession rows")
    from rstools.berthing.layout import default_info
    lay = default_info()
    if lay is None:
        print("Error: the built-in berthing chart layout is missing from the exe")
        sys.exit(1)
    print(f"Layout OK: berthing chart layout from {lay['source']}, {lay['sheets']} sheets")
    from tpt_qt.app import selftest
    if selftest(report=print) != 0:
        sys.exit(1)


COMMANDS = ("stationbook", "reorder", "cwn-split", "cwn-build", "cwn-periods", "date-splits",
            "merge-check", "change-summary",
            "change-check",
            "crowding", "robustness", "statspack",
            "timetable", "section4",
            "berthing", "workings-berthing", "workings-check", "other-trains",
            "associations", "changes-sheet", "running",
            "delays", "trains-at", "live-learn", "crew-rules", "crew-changes", "crew-reliefs", "crew-cancellations",
            "timetable-work", "rsid-check",
            "check-pc", "stp-macro",
            "timetable-set", "exchange", "selftest")


def main(argv):
    """Open the window (no arguments), run a subcommand, or compare two CWNs (arguments starting with --).
    TrainPlanningTools-cli.exe (the console launcher, packaging/cli_launcher.py) shows the options instead of a window;
    --version prints the version."""
    if not argv and _FROM_CLI:
        argv = ["--help"]
    if argv in (["--version"], ["-V"]):
        from rstools.console import attach
        attach(_NO_STDOUT, _NO_STDERR)
        from cwn_compare import __version__
        print(f"Train Planning Tools {__version__}")
        return
    if argv:
        from rstools.console import attach
        attach(_NO_STDOUT, _NO_STDERR)   # what it prints shows in the Command Prompt that started it
    first = argv[0].lower() if argv else ""
    runners = {"statspack": statspack_cli, "stationbook": stationbook_cli, "reorder": reorder_cli,
               "cwn-split": cwn_split_cli, "cwn-build": cwn_build_cli, "date-splits": date_splits_cli,
               "cwn-periods": cwn_periods_cli, "merge-check": merge_check_cli,
               "change-summary": change_summary_cli, "change-check": change_check_cli,
               "crowding": crowding_cli, "robustness": robustness_cli, "timetable": timetable_cli,
               "section4": section4_cli,
               "berthing": berthing_cli,
               "workings-berthing": workings_berthing_cli, "workings-check": workings_check_cli,
               "other-trains": other_trains_cli,
               "associations": associations_cli, "changes-sheet": changes_sheet_cli,
               "tovr": changes_sheet_cli,                             # (its name before 4.37.7)
               "day-merge": day_merge_cli,                            # (retired: it says so)
               "running": running_cli, "delays": delays_cli, "trains-at": trains_at_cli,
               "live-learn": live_learn_cli,
               "crew-rules": crew_rules_cli, "crew-changes": crew_changes_cli, "crew-reliefs": crew_reliefs_cli,
               "crew-cancellations": crew_cancellations_cli, "check-pc": check_pc_cli,
               "timetable-work": timetable_work_cli, "rsid-check": rsid_check_cli,
               "stp-macro": stp_macro_cli,
               "exchange": exchange_cli, "timetable-set": timetable_set_cli,
               "selftest": selftest_cli}
    if argv and first not in runners and not argv[0].startswith("-"):
        sys.stderr.write(f"TrainPlanningTools: unknown command '{argv[0]}' (commands: {', '.join(COMMANDS)}; "
                         "or compare CWNs with --original and --updated; run with --help for the options)\n")
        sys.exit(2)
    if not argv:
        _open_window()
        return
    from rstools import formats
    formats.take()                    # (only this command's files: none left from earlier in the process)
    try:
        runners[first](argv[1:]) if first in runners else cli(argv)
    except Exception as exc:          # an error no command expected: saved to error.log, Error: line, exit code 1
        _fail(exc)
    finally:                          # what the files had that the app does not read (rstools.formats)
        for note in formats.take():
            print(note)


def _open_window():
    """The window (tpt_qt). The exe has no console, so a failure while it opens goes in error.log and a message
    box - never a silent exit."""
    try:
        from tpt_qt.app import main as open_window
        code = open_window()
    except Exception as exc:
        from rstools import errorlog
        errorlog.write(errorlog.format_exc())
        try:
            from PySide6.QtWidgets import QApplication, QMessageBox
            QApplication.instance() or QApplication([sys.argv[0]])
            QMessageBox.critical(None, "Train Planning Tools", errorlog.describe(exc))
        except Exception:
            pass
        sys.exit(1)
    sys.exit(code)


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()   # lets the packaged exe start its helper process
    main(sys.argv[1:])
