"""The commands that weigh a timetable change or a plan: change-summary, change-check, crowding and robustness."""

import os

from rstools.commands.base import _date_span, _fail, _local_out, _operators, _parser


def change_summary_cli(argv):
    ap = _parser(prog="TrainPlanningTools change-summary",
                 description="Save a Word document summarising the changes between two timetables: grouped by what "
                             "they share (a retime across a service group, stops added or dropped, a section's "
                             "running time, platforms, trains added or removed, formations), each followed through "
                             "to the unit diagrams, with its evidence and a Reason line")
    ap.add_argument("--old", nargs="+", required=True, help="the earlier timetable's Attune XML (and its STP XMLs), "
                    "and its VPT to split running time changes into allowances and the sectional running time")
    ap.add_argument("--new", nargs="+", required=True, help="the new timetable's Attune XML (and its STP XMLs), "
                    "and its VPT")
    ap.add_argument("--old-tprs", nargs="+", default=[], help="the TPR PDFs in force with the earlier timetable")
    ap.add_argument("--new-tprs", nargs="+", default=[], help="the TPR PDFs for the new timetable")
    ap.add_argument("--old-s4", nargs="+", default=[], help="the Section 4 PDFs in force with the earlier timetable")
    ap.add_argument("--new-s4", nargs="+", default=[], help="the Section 4 PDFs for the new timetable")
    ap.add_argument("--loadings", nargs="+", default=[], help="GTR's passenger loading workbooks from the earlier "
                    "timetable (evidence of crowding)")
    ap.add_argument("--reasons-from", nargs="+", default=[], help="change summaries made earlier, with their Reason "
                    "lines filled in: the reasons are suggested when the same change turns up again")
    ap.add_argument("--no-real-running", action="store_true", help="leave out real running from Live records")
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
    ap.add_argument("--put-away", action="store_true", help="also list the crew turns that detach, berth, dispose of "
                    "or immobilise a changed train")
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
                                a.loadings, a.reasons_from, not a.no_real_running, log=print, view=view,
                                put_away=a.put_away)
    except changesummary.SummaryError as exc:
        _fail(exc)
    print(res.summary)
    print("Saved:", res.path)


def change_check_cli(argv):
    ap = _parser(prog="TrainPlanningTools change-check",
                 description="Check whether the changes a change summary gives reasons for worked: for each Reason "
                             "line filled in, the changed trains against similar unchanged trains before and after "
                             "the change, from HSP (with the key saved in Settings > Accounts and keys) and Live "
                             "records on this PC. Saved as a Word document")
    ap.add_argument("--summary", required=True, help="the change summary (.docx) with its Reason lines filled in")
    ap.add_argument("--old", nargs="+", required=True, help="the earlier timetable's Attune XML (and its STP XMLs)")
    ap.add_argument("--new", nargs="+", required=True, help="the new timetable's Attune XML (and its STP XMLs)")
    ap.add_argument("--before", required=True, metavar="FIRST:LAST",
                    help="days of the earlier timetable, e.g. 2026-09-07:2026-11-27 (8 to 12 weeks is best)")
    ap.add_argument("--after", required=True, metavar="FIRST:LAST",
                    help="days of the new timetable, e.g. 2027-01-04:2027-03-26 (at least 4 weeks of each kind of day)")
    ap.add_argument("--days", default="", metavar="CODE",
                    help="the days of the week as a days-run code, e.g. SX, SO, SuO (default: every day)")
    ap.add_argument("--source", choices=["both", "hsp", "live"], default="both",
                    help="HSP, Live records on this PC, or both (default both)")
    ap.add_argument("--records", default="", help="a folder of Live records (default: this PC's)")
    ap.add_argument("--old-loadings", nargs="+", default=[], help="GTR's loading workbooks from the earlier timetable")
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
                    help="the routes' Timetable Planning Rules: headways, minimum turnarounds and platform lengths "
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
