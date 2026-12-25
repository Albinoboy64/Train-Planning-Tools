"""The commands on real running: live-learn, delays, late-running and running (its earlier name for two stations)."""

import os
import sys

from rstools.commands.base import _date_span, _fail, _local_out, _operators, _parser
from rstools.naming import plural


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
        ap.error(f"--recordings: this folder could not be found: {a.recordings}")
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


def late_running_cli(argv):
    ap = _parser(prog="TrainPlanningTools late-running",
                 description="Save how late trains ran at each location, hour, train, service group and day of the "
                             "week, from the real times kept on this PC while Live trains was on (the track map's "
                             "Reports > Late running report). Saved as Excel")
    ap.add_argument("--dates", default="", metavar="FIRST:LAST",
                    help="only the days between two dates, e.g. 2026-11-02:2026-11-27 (default: every day kept)")
    ap.add_argument("--days", default="", help="the days of the week as a days-run code, e.g. SX, SO, SuO "
                    "(default: every day)")
    ap.add_argument("--records", default="", help="a folder of real times kept (default: this PC's)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    from rstools.days import days_of_code
    dates = _date_span(ap, a.dates, "--dates") if a.dates else None
    if dates and dates[0] > dates[1]:
        ap.error("--dates: the dates are the wrong way round: put the earlier date first")
    weekdays = tuple(sorted(days_of_code(a.days))) if a.days else tuple(range(7))
    if not weekdays:
        ap.error("--days: give a days-run code, e.g. SX, SO or SuO")
    if a.records and not os.path.isdir(a.records):
        ap.error(f"--records: this folder could not be found: {a.records}")
    from rstools.livefeed import report
    try:
        res = report.run(a.out, a.name, dates, weekdays, folder=a.records or None)
    except report.LateRunningError as exc:
        _fail(exc)
    print(res.summary)
    print(f"Saved {res.path}")


def running_cli(argv):
    ap = _parser(prog="TrainPlanningTools running",
                 description="The earlier name of delays --from --to --times --dwells: how trains between two stations "
                             "kept their booked times on past days, from HSP (Historical Service Performance) with "
                             "the key saved in Settings > Accounts and keys. Saved as Excel")
    ap.add_argument("--from", dest="frm", required=True, metavar="CRS", help="the first station's code, e.g. BTN")
    ap.add_argument("--to", required=True, metavar="CRS", help="the second station's code, e.g. VIC")
    ap.add_argument("--times", required=True, metavar="HHMM-HHMM",
                    help="booked departures from the first station between these times, e.g. 0700-1000")
    ap.add_argument("--dates", required=True, metavar="FIRST:LAST",
                    help="the days to look at, e.g. 2026-11-02:2026-11-27 (or 02/11/2026:27/11/2026)")
    ap.add_argument("--days", choices=["weekday", "saturday", "sunday"], default="weekday",
                    help="weekdays (Monday to Friday), Saturdays or Sundays, the three HSP keeps (default weekday)")
    ap.add_argument("--operators", default="", help="only these operators' trains, e.g. GX,SN (Darwin's codes)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    print("Note: running is now part of delays: delays --from ... --to ... --times ... --dwells. This name still "
          "works for now.", file=sys.stderr)
    days = {"weekday": "SX", "saturday": "SO", "sunday": "SuO"}[a.days]
    given = ["--from", a.frm, "--to", a.to, "--times", a.times, "--dates", a.dates, "--days", days, "--dwells"]
    for flag, value in (("--operators", a.operators), ("--out", a.out), ("--name", a.name)):
        given += [flag, value] if value else []
    delays_cli(given)


def _between(ap, a):
    """The two stations, times and operators of delays --from (rstools.livefeed.delays.Stations), or None."""
    import re
    from rstools.livefeed import delays
    if not (a.frm or a.to or a.times):
        if not a.xml or not a.trains:
            ap.error("give the Attune XML and --trains, or two stations and times (--from BTN --to VIC --times "
                     "0700-1000) for HSP's own trains")
        return None
    if a.xml or a.trains:
        ap.error("--from: give an XML and --trains, or two stations, not both")
    if not (a.frm and a.to and a.times):
        ap.error("--from, --to and --times go together, e.g. --from BTN --to VIC --times 0700-1000")
    for flag, wrong in (("--source live", a.source == "live"), ("--compare", a.compare), ("--records", a.records),
                        ("--platforms", a.platforms)):
        if wrong:
            ap.error(f"{flag}: needs an XML and --trains, not two stations")
    times = re.fullmatch(r"\s*(\d{4})\s*-\s*(\d{4})\s*", a.times)
    if times is None:
        return ap.error("--times: give two times as HHMM-HHMM, e.g. 0700-1000")
    tocs = [t.strip().upper() for t in a.operators.split(",") if t.strip()]
    if any(not re.fullmatch(r"[A-Z0-9]{2}", t) for t in tocs):
        ap.error("--operators: with two stations, give Darwin's two-letter operator codes, e.g. GX,SN")
    return delays.Stations(a.frm.strip().upper(), a.to.strip().upper(), times.group(1), times.group(2), tuple(tocs))


def delays_cli(argv):
    ap = _parser(prog="TrainPlanningTools delays",
                 description="Check delays for chosen services: how the trains of one or more headcodes, service "
                             "groups or corridors really ran between two dates, from HSP (with the key saved in "
                             "Settings > Accounts and keys) and Live records on this PC, matched to the trains "
                             "of an Attune XML; or every train between two stations, from HSP alone. Saved as Excel")
    ap.add_argument("xml", nargs="?", default="", help="the Attune XML of the timetable that ran")
    ap.add_argument("--from", dest="frm", default="", metavar="CRS",
                    help="with no XML: every train from this station, e.g. BTN")
    ap.add_argument("--to", default="", metavar="CRS", help="with --from: to this station, e.g. VIC")
    ap.add_argument("--times", default="", metavar="HHMM-HHMM",
                    help="with --from: booked to leave it between these times, e.g. 0700-1000")
    ap.add_argument("--trains", default="",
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
    ap.add_argument("--dwells", action="store_true", help="add Dwells: the time stood at each stop, booked and actual")
    ap.add_argument("--every-run", action="store_true",
                    help="add Every Run: each run's stops with their booked and actual times")
    ap.add_argument("--platforms", action="store_true",
                    help="add Platforms: the platforms used against those booked, from Live records")
    ap.add_argument("--compare", default="", metavar="FIRST:LAST",
                    help="compare with a second range of dates (before and after a change)")
    ap.add_argument("--records", default="", help="a folder of Live records (default: this PC's)")
    ap.add_argument("--operators", default="", help="only the trains these operators' unit diagrams work, e.g. "
                    "SNGX,TLGN (SNGX, TLGN, Other; default: all); with --from, Darwin's codes, e.g. GX,SN")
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
    between = _between(ap, a)
    d1, d2 = span(a.dates, "--dates")
    compare = span(a.compare, "--compare") if a.compare else None
    weekdays = tuple(sorted(days_of_code(a.days)))
    if not weekdays:
        ap.error("--days: give a days-run code, e.g. SX, SO or SuO")
    if a.records and not os.path.isdir(a.records):
        ap.error(f"--records: this folder could not be found: {a.records}")
    q = delays.Query(a.xml, a.trains, d1, d2, weekdays, "hsp" if between else a.source, a.late_daily, a.sections,
                     compare, () if between else tuple(_operators(ap, a.operators)), a.dwells, a.every_run, between,
                     a.platforms)
    problem = delays.check_query(q)
    if problem:
        ap.error(problem)
    if not between and not os.path.isfile(a.xml):
        ap.error(f"this file could not be found: {a.xml}")
    key = ""
    if q.source != "live":
        from rstools.livefeed import account
        key = account.hsp_key()
        if not key:
            _fail(delays.DelayError("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys "
                                    "(in the window)" + (", then run this again." if between
                                                          else ", or use --source live.")))
    try:
        res = delays.run(q, a.out, a.name, key, log=print, records=a.records or None)
    except delays.DelayError as exc:
        _fail(exc)
    print(res.summary)
    if res.warning:
        print("Warning:", res.warning)
    print("Saved:", res.path)
