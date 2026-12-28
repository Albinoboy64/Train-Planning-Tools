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
    TrainPlanningTools-cli cwn-build PLAN.xml [--vpt PLAN.vpt] [--learn-from EARLIER_CWN.xlsx] [--days SX|SO|SU]
                           [--week YYYY-MM-DD] [--title "SX May 27"] [--name NAME] [--out DIR]  (a CWN from the XML)
    TrainPlanningTools-cli cwn-periods BASE_CWN.xlsx [LATER_CWN.xlsx ... | --xml PLAN.xml [--vpt PLAN.vpt]]
                           [--all-changes [--vpts BASE.vpt LATER.vpt ...]] [--layout merged|separate] [--changes-only]
                           [--whole-row] [--no-highlight] [--short-notes] [--no-diagrams] [--in-order]
                           [--names "SX May 27" ...] [--name NAME] [--out DIR]   (CWNs of timetable periods together)
    TrainPlanningTools-cli cwn-periods CWN.xlsx --xml PLAN.xml --layout own [--stp STP.xml] [--colour Yellow]
                           (a tab for each date split; once: cwn-split)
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
    TrainPlanningTools-cli crew-check --xml PLAN.xml --prints PRINT.docx [PRINT.docx ...]
                           (the crew prints against the timetable)
    TrainPlanningTools-cli schedule-check --xml PLAN.xml [STP.xml] [--date 2027-06-16] [--stp] [--schedule FILE]
                           (an Attune XML against Network Rail's own timetable on a date)
    TrainPlanningTools-cli late-running [--dates FIRST:LAST] [--days SX] [--records FOLDER]
                           (late running by location, hour, train, service group and day, from Live records)
    TrainPlanningTools-cli map-coverage --xml PLAN.xml [--day Sat]
                           (the locations units stand at that are on the track maps)
    TrainPlanningTools-cli stretch-seats --xml PLAN.xml --from Brighton --to "Haywards Heath" [--day Sat]
                           [--between 07:00-09:59] [--format xlsx|pdf|docx]
                           (the trains and seats each hour each way between two locations)
    TrainPlanningTools-cli speed-restrictions --xml PLAN.xml [--restrictions FILE]
                           (the trains planned to pass each temporary speed restriction)
    TrainPlanningTools-cli signal-waits --xml PLAN.xml [--dates FIRST:LAST] [--days SX] [--recordings FOLDER]
                           (the signals trains were held at, by hour, from the recordings Live trains keeps)
    TrainPlanningTools-cli change-check --summary SUMMARY.docx --old OLD.xml --new NEW.xml
                           --before FIRST:LAST --after FIRST:LAST [--days SX] [--source both|hsp|live]
                           (whether the changes a change summary gives reasons for worked, as a Word document)
    TrainPlanningTools-cli berthing --xml LTP.xml [STP.xml] --layout CHART.xlsx [--issue "Proof 1"]
    TrainPlanningTools-cli berthing --chart CHART.xlsx --original OLD.xml --updated NEW.xml [--colour "Light green"]
    TrainPlanningTools-cli berthing --compare OLD_CHART.xlsx NEW_CHART.xlsx [--colour Orange]
    TrainPlanningTools-cli berthing --blank [--chart-operator TLGN] [--xml LTP.xml] [--leave-out ...] [--add ...]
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
    TrainPlanningTools-cli timetable --reference PRINT.pdf [...]|ATTUNE_LIST.xlsx --check TIMETABLE.xlsx
    TrainPlanningTools-cli section4 --xml PLAN.xml [--pdf SECTION4.pdf ...] [--vpt OURS.vpt]
                                    [--other-vpt OTHER.vpt ...] [--out DIR] [--name NAME] [--format xlsx|pdf|docx]
    TrainPlanningTools-cli timetable --s4 OLD_S4.pdf [...] --vs-s4 NEW_S4.pdf [...] [--highlight-pdfs]
    TrainPlanningTools-cli timetable --tpr OLD_TPR.pdf [...] --vs-tpr NEW_TPR.pdf [...] [--highlight-pdfs]
    TrainPlanningTools-cli timetable --tpr-check PLAN.xml --tpr-pdf TPR.pdf [...] [--station-checks]
                           (headways and BPLAN running times; turnarounds, platforms and train lengths too)
    TrainPlanningTools-cli statspack --xml PLAN.xml --trent VL29.docx --mileage-period timetable|month|custom
    TrainPlanningTools-cli statspack --xml NEW.xml [--old-xml OLD.xml] --timetable-summary   (no TRENT print needed)
    TrainPlanningTools-cli workings-berthing --workings WORKINGS.xlsx [--xml PLAN.xml ...] [--others OTHER.cif ...]
    TrainPlanningTools-cli workings-check WORKINGS.xlsx [--margin MINUTES] [--out DIR] [--name NAME]
    TrainPlanningTools-cli other-trains --file CWN_OR_WORKINGS.xlsx --others OTHER.xml|.vpt|.cif [...]
    TrainPlanningTools-cli associations --base TRACKER.xlsx --xml PLAN.xml --vpt PLAN.vpt [--out DIR] [--name NAME]
    TrainPlanningTools-cli changes-sheet --report CHANGES.pdf [--vpt PLAN.vpt] [--tracker TRACKER.xlsx]
                           [--xml PLAN.xml [--operators Southern,Thameslink] [--operator-column]]
                           [--trains LIST.xlsx] [--previous OLD.xml OLD.vpt ...] [--merge-hours] [--other TEXT]
    TrainPlanningTools-cli delays --from BTN --to VIC --times 0700-1000 --dates 2026-11-02:2026-11-27 [--days SX]
                           [--operators GX,SN]   (every train between two stations, from HSP; once: running)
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
import os
import sys

from rstools import lazyload

lazyload.switch_on()                   # (the app's own imports load when first used: rstools.lazyload)
from rstools import retired  # noqa: E402
from rstools.commands import COMMANDS  # noqa: E402
from rstools.commands.base import _fail, nearest  # noqa: E402
from rstools.commands.berthing import (berthing_cli, date_splits_cli, trains_at_cli,  # noqa: E402
                                       workings_berthing_cli, workings_check_cli)
from rstools.commands.changes import (change_check_cli, change_summary_cli, crowding_cli,  # noqa: E402
                                      robustness_cli)
from rstools.commands.crew import (crew_cancellations_cli, crew_changes_cli, crew_check_cli, crew_reliefs_cli,  # noqa: E402
                                   crew_rules_cli)
from rstools.commands.cwn import (cli, cwn_build_cli, cwn_check_cli, cwn_periods_cli, cwn_split_cli,  # noqa: E402
                                  other_trains_cli, reorder_cli)
from rstools.commands.live import delays_cli, late_running_cli, live_learn_cli, running_cli  # noqa: E402
from rstools.commands.stationbook import stationbook_cli  # noqa: E402
from rstools.commands.statspack import merge_check_cli, rsid_check_cli, statspack_cli  # noqa: E402
from rstools.commands.system import check_pc_cli, exchange_cli, stp_macro_cli  # noqa: E402
from rstools.commands.timetable import (associations_cli, changes_sheet_cli, schedule_check_cli,  # noqa: E402
                                        section4_cli, timetable_cli, timetable_set_cli, timetable_work_cli)
from rstools.commands.trackmap import (map_coverage_cli, signal_waits_cli, speed_restrictions_cli,  # noqa: E402
                                       stretch_seats_cli)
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
# 2 the command was given wrongly ('error: ...' on stderr), refused before any input is read.
# The engines are imported only once the arguments are checked, so --help and a mistake answer at once.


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


def _runners() -> dict:
    """Each command's function, by the name it is run with (rstools/commands holds them, by area). Made only when a
    command runs: the window opens without loading them."""
    return {"statspack": statspack_cli, "stationbook": stationbook_cli, "reorder": reorder_cli,
            "cwn-split": cwn_split_cli, "cwn-build": cwn_build_cli, "cwn-check": cwn_check_cli,
            "date-splits": date_splits_cli,
            "cwn-periods": cwn_periods_cli, "merge-check": merge_check_cli,
            "change-summary": change_summary_cli, "change-check": change_check_cli,
            "crowding": crowding_cli, "robustness": robustness_cli, "timetable": timetable_cli,
            "section4": section4_cli,
            "berthing": berthing_cli,
            "workings-berthing": workings_berthing_cli, "workings-check": workings_check_cli,
            "other-trains": other_trains_cli,
            "associations": associations_cli, "changes-sheet": changes_sheet_cli,
            "running": running_cli, "delays": delays_cli, "trains-at": trains_at_cli,
            "live-learn": live_learn_cli, "late-running": late_running_cli,
            "map-coverage": map_coverage_cli, "stretch-seats": stretch_seats_cli,
            "speed-restrictions": speed_restrictions_cli, "signal-waits": signal_waits_cli,
            "crew-rules": crew_rules_cli, "crew-changes": crew_changes_cli, "crew-reliefs": crew_reliefs_cli,
            "crew-cancellations": crew_cancellations_cli, "crew-check": crew_check_cli, "check-pc": check_pc_cli,
            "schedule-check": schedule_check_cli, "timetable-work": timetable_work_cli, "rsid-check": rsid_check_cli,
            "stp-macro": stp_macro_cli,
            "exchange": exchange_cli, "timetable-set": timetable_set_cli,
            "selftest": selftest_cli}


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
    if not argv:
        _open_window()
        return
    first = argv[0].lower()
    runners = _runners()
    if first not in runners and not argv[0].startswith("-"):
        now, near = retired.COMMANDS.get(first, ""), nearest(first, COMMANDS)
        says = f": it is now {now}." if now else "." + (f" Did you mean {near}?" if near else "")
        sys.stderr.write(f"TrainPlanningTools: unknown command '{argv[0]}'{says}\n"
                         "Run TrainPlanningTools --help to see the commands.\n")
        sys.exit(2)
    from rstools import formats
    formats.take()                    # (only this command's files: none left from earlier in the process)
    from rstools import quietgc
    try:
        with quietgc.fewer():         # (a run's objects are all in use: the collector looks through them less often)
            runners[first](argv[1:]) if first in runners else cli(argv)
    except SystemExit as exc:
        if exc.code:                  # (a file that failed was not 'read as usual')
            formats.take()
        raise
    except Exception as exc:          # an error no command expected: saved to error.log, Error: line, exit code 1
        formats.take()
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
