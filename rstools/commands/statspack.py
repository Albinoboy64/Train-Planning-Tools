"""The Stats Pack commands: statspack, merge-check and rsid-check."""

import os

from rstools.run_texts import warned
from rstools.commands.base import _fail, _local_out, _operators, _parser
from rstools.naming import plural


STATSPACK_OUTPUTS = ("days", "totals", "totals_days")     # rstools.statspack.engine.OUTPUTS (checked by a test)


def statspack_cli(argv):
    ap = _statspack_parser()
    a = _local_out(ap, ap.parse_args(argv))
    _statspack_summary_flags(ap, a)
    _statspack_mileage_flags(ap, a)
    from rstools.statspack.compare import CompareOptions
    cmp = CompareOptions(summary=not a.no_summary, changed_tabs_only=a.changed_tabs_only,
                         changed_rows_only=a.changed_rows_only, only_changed=a.only_changed,
                         flag_miles=(10.0 if a.flag_miles is None else a.flag_miles) or None)
    _statspack_unit_flags(ap, a)
    capacity = any((a.seats_group, a.seats_corridor, a.seats_from, a.seats_to))
    if a.per_day and not (a.unit_reports or capacity):
        ap.error("--per-day is used with --unit-reports or a capacity report")
    _statspack_combinations(ap, a, capacity)  # every mix of flags checked before any file is read
    from rstools.statspack.engine import (PackOptions, StatsPackError, compare_packs)
    window, days = _statspack_window_and_days(ap, a)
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
        mode, files, extra = _statspack_task(a, window)
        from rstools.statspack.engine import run_task
        paths, warnings, summary = run_task(mode, files, o, extra, version, log=lambda m, *tag: print(m),
                                            missing=_print_warnings)
        print(summary)
        for w in warnings:
            print(warned(w))
        for p in paths:
            print("Saved:", p)
    except StatsPackError as exc:
        _fail(exc)


def _statspack_parser():
    """The statspack command's options, in the order --help lists them."""
    from rstools.days import DAYS

    ap = _parser(prog="TrainPlanningTools statspack", description="Rolling stock stats pack")
    ap.add_argument("--xml", help="Attune diagram XML")
    ap.add_argument("--trent", help="TRENT unit print in the VehicleLayout29 layout (.docx); "
                                    "several separated by ';' (e.g. the SNGX and TLGN prints, or the LTP print and "
                                    "a week's STP print)")
    ap.add_argument("--old-xml", help="original plan XML (compare two plans)")
    ap.add_argument("--old-trent", help="original plan TRENT unit print (compare two plans)")
    ap.add_argument("--old-pack", help="original stats pack (compare two packs)")
    ap.add_argument("--new-pack", help="updated stats pack (compare two packs)")
    ap.add_argument("--days", default=",".join(DAYS), help="the days to count, separated by commas: "
                    + ",".join(DAYS) + " (default: every day)")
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
                    help="instead of a stats pack: unit reports, any of washes,cets,depots,captive,fuel,"
                         "allowances,prep,ran (allowances: attach, detach and change-ends times; prep: the crew "
                         "turns' prep and dispose times; ran: the diagrams run, with --consists)")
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
    _statspack_report_options(ap)
    return ap


def _statspack_report_options(ap) -> None:
    """The options of the capacity report, the mileage over a period and the timetable summary."""
    ap.add_argument("--capacity-group", dest="seats_group", default="",
                    help="capacity report for a service group, e.g. 1F")
    ap.add_argument("--capacity-corridor", dest="seats_corridor", default="",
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
    ap.add_argument("--capacity-from", dest="seats_from", default="",
                    help="capacity report from this station (with --capacity-to)")
    ap.add_argument("--capacity-to", dest="seats_to", default="",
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


def _statspack_summary_flags(ap, a) -> None:
    """--timetable-summary: the options it does not use are refused, and it needs --xml."""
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


def _statspack_mileage_flags(ap, a) -> None:
    """--mileage-period with its --month, --rail-period, --period-from and --period-to: what does not go with
    it is refused, and the values are read before any file is."""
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


def _statspack_unit_flags(ap, a) -> None:
    """The unit reports' own options are refused without --unit-reports, and two packs are not compared with
    --xml."""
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


def _statspack_window_and_days(ap, a):
    """The capacity report's window and names, and --days as day numbers, checked before the (slow) timetable is
    read: (window, days)."""
    from rstools.days import DAYS
    from rstools.statspack.engine import StatsPackError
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
    return window, days


def _statspack_task(a, window):
    """What engine.run_task is asked for: (mode, files, extra)."""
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
    return mode, files, extra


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
            ap.error(f"--loadings: this file could not be found: {f}")
    ran = "ran" in [w.strip().lower() for w in a.unit_reports.split(",")]
    if a.consists and not (capacity or ran):
        ap.error("--consists is used with a capacity report or --unit-reports ran")
    if ran and not a.consists:
        ap.error("--unit-reports ran needs --consists (days of the PTAC archive)")
    for f in a.consists:
        if not os.path.isfile(f):
            ap.error(f"--consists: this file could not be found: {f}")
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
        ap.error("--old-xml goes with --old-trent (the original plan's TRENT unit print)")
    if a.old_trent and not a.old_xml and not a.unit_reports:
        ap.error("--old-trent goes with --old-xml (the original plan's Attune XML); only --unit-reports can compare "
                 "with a TRENT unit print alone")
    if not (a.old_pack or a.new_pack) and not a.trent:
        ap.error("--trent (the TRENT unit print) is needed, or compare two packs with --old-pack and "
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
    ap.add_argument("--fill-in", action="store_true", help="also save a copy of the VPT with every passenger train's "
                                                           "RSID filled in: the earlier timetable's, or a new one")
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
    if a.fill_in and not a.file.lower().endswith(".vpt"):
        ap.error(rsid.FILL_NEEDS_VPT)
    try:
        res = rsid.run(a.file, a.earlier, a.out, a.name, log=print, fill_in=a.fill_in)
    except rsid.RsidError as exc:
        _fail(exc)
    print(res.summary)
    print(f"Saved {res.path}")
    if res.vpt:
        print(f"Saved {res.vpt}")
