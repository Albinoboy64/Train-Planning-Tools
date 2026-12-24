"""The berthing commands: berthing, date-splits, workings-berthing, workings-check and trains-at."""

import os

from rstools.commands.base import _colour, _fail, _local_out, _operators, _parser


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


def berthing_cli(argv):
    ap = _berthing_parser()
    a = _local_out(ap, ap.parse_args(argv))
    blank_only = [("--timetable", a.timetable), ("--from", a.date_from), ("--to", a.date_to)]
    if a.blank:
        _berthing_blank(ap, a, blank_only)
        return
    ops, colour = _berthing_checks(ap, a, blank_only)
    if a.period:
        _berthing_dated(ap, a)
        return
    _berthing_run(a, ops, colour)


def _berthing_parser():
    """The berthing command's options, in the order --help lists them."""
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
    _berthing_mark_options(ap)
    ap.add_argument("--original", nargs="+", help="the Attune XMLs the chart was made from")
    ap.add_argument("--updated", nargs="+", help="the changed Attune XMLs")
    ap.add_argument("--issue", default="", help="the issue shown under the cover's title, e.g. 'Proof 2' or 'Final' "
                                                "(the title is the timetable the XML is for)")
    ap.add_argument("--colour", default="",
                    help="highlight colour: a name (" + ", ".join(PRESET_COLOURS) + ") or RRGGBB")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    return ap


def _berthing_mark_options(ap) -> None:
    """The options that mark, split, note and lay out a chart made with --xml (and --period's dated chart)."""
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


def _berthing_blank(ap, a, blank_only) -> None:
    """--blank: its options checked, then the blank chart made and where it was saved printed."""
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
    for line in engine.log_lines(res):
        print(line)
    print("Saved:", res.chart)


def _berthing_checks(ap, a, blank_only):
    """Options that do not go together, or that the run chosen (--xml, --chart or --compare) does not use,
    refused before any file is read. Returns --operators as a list and the highlight colour."""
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
    if a.chart:
        from rstools.fsutil import same_file
        if len(a.original) == len(a.updated) and all(any(same_file(x, y) for y in a.updated) for x in a.original):
            ap.error("--original and --updated are the same XMLs, so there is nothing to add")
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
    return ops, colour


def _berthing_dated(ap, a) -> None:
    """--period: the dated chart of those nights made, and where it was saved printed."""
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
    from rstools.berthing.engine import log_lines
    for line in log_lines(res):
        print(line)
    print("Saved:", res.chart)


def _berthing_run(a, ops, colour) -> None:
    """The chart or next-day list from --xml (each part as its own file with --each-split), a round of changes
    added to --chart, or two charts compared; then its summary, log lines and where it was saved."""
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
    ap.add_argument("--put-away", action="store_true", help="with the crew tabs, also list the turns that detach, "
                    "berth, dispose of or immobilise a changed train")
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
                               operators=ops, tabs=tabs, put_away=a.put_away)
    except BerthingError as exc:
        _fail(exc)
    print(res.summary)
    for w in res.warnings:
        print("Note:", w)
    print("Saved:", res.chart)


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
    from rstools.run_texts import on_command_line
    for line in res.look:
        print("Warning:", on_command_line(line))
    print(on_command_line(res.summary))         # add_berthing has logged where it saved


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
    for line in res.unchecked:
        print("Warning:", line)
    print(res.summary)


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
