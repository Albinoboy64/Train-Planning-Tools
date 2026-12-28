"""The track map's reports as commands: map-coverage, stretch-seats, speed-restrictions and signal-waits (the map's
Reports menu saves the same)."""

import os

from rstools.commands.base import _date_span, _fail, _local_out, _parser
from rstools.days import DAY_NAMES
from rstools.naming import plural


def _day(ap, text: str) -> int:
    """--day as 0 (Monday) to 6: a day's name or its first letters (Mon, Tue, Sat)."""
    low = text.strip().lower()
    hits = [i for i, name in enumerate(DAY_NAMES) if len(low) >= 2 and name.lower().startswith(low)]
    if len(hits) != 1:
        ap.error(f"--day: give one day of the week, e.g. Mon or Saturday (not '{text}')")
    return hits[0]


def _files(ap, paths) -> None:
    for p in paths:
        if not os.path.isfile(p):
            ap.error(f"this file could not be found: {p}")


def map_coverage_cli(argv):
    ap = _parser(prog="TrainPlanningTools map-coverage",
                 description="Save which locations an Attune XML's units stand at are on the track maps added to the "
                             "app, and which platforms and roads are not (the track map's Reports > Track map "
                             "coverage report). Saved as Excel")
    ap.add_argument("--xml", required=True, help="the timetable's Attune XML")
    ap.add_argument("--day", default="Monday", help="the day of the week looked at, e.g. Sat (default Monday)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    day = _day(ap, a.day)
    _files(ap, [a.xml])
    from rstools.trackmap.engine import coverage, save_coverage
    from rstools.trackmap.follow import coverage_summary
    try:
        rows = coverage(a.xml, day)
        print(coverage_summary(rows, save_coverage(rows, a.out, day, a.name))[0])
    except Exception as exc:          # a reader's own error, or one saved to the error log
        _fail(exc)


def stretch_seats_cli(argv):
    ap = _parser(prog="TrainPlanningTools stretch-seats",
                 description="Save the trains, seats and standing room each hour each way between two locations (the "
                             "track map's Reports > Seats on a stretch...). Saved as Excel, PDF or Word")
    ap.add_argument("--xml", nargs="+", required=True, help="the timetable's Attune XML, with any others of GTR's")
    ap.add_argument("--from", dest="frm", required=True, metavar="LOCATION",
                    help="the first location: its name in the XML, its TIPLOC or its CRS code, e.g. Brighton")
    ap.add_argument("--to", required=True, metavar="LOCATION", help="the second location, given the same way")
    ap.add_argument("--day", default="Monday", help="the day of the week, e.g. Sat (default Monday)")
    ap.add_argument("--between", default="", metavar="HH:MM-HH:MM",
                    help="only trains passing the first location reached between two times, to the end of the last "
                         "minute, e.g. 07:00-09:59 (default: all day)")
    ap.add_argument("--format", choices=["xlsx", "pdf", "docx"], default="xlsx", help="file type (default xlsx)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without its ending")
    a = _local_out(ap, ap.parse_args(argv))
    from rstools.clock import typed_secs
    day = _day(ap, a.day)
    first, sep, last = (a.between or "00:00-23:59").partition("-")
    start, end = typed_secs(first), typed_secs(last)
    if not sep or start is None or end is None:
        ap.error(f"--between needs two times, e.g. 07:00-09:59 (not '{a.between}')")
    if start > end:
        ap.error("--between: put the earlier time first")
    _files(ap, a.xml)
    from rstools.mapdata import seats
    try:
        got = seats.on_stretch(a.xml, a.frm, a.to, day, start, end + 59)
        path = seats.save(a.out, got.a_name, got.b_name, start, end + 59, got.rows, "." + a.format, a.name)
    except Exception as exc:          # a reader's own error, or one saved to the error log
        _fail(exc)
    print(f"{plural(len(got.rows), 'train')} between {got.a_name} and {got.b_name}, "
          f"{sum(p.seats for p in got.rows):,} seats.")
    print(f"Saved {path}")


def speed_restrictions_cli(argv):
    ap = _parser(prog="TrainPlanningTools speed-restrictions",
                 description="Save which trains of an Attune XML are planned to pass each temporary speed restriction "
                             "Live trains holds (the track map's Reports > Trains passing speed restrictions). The "
                             "most a train would lose is given where the restriction's mileages and the line "
                             "speed are held. Saved as Excel")
    ap.add_argument("--xml", required=True, help="the timetable's Attune XML")
    ap.add_argument("--restrictions", default="", metavar="FILE",
                    help="another file of speed restrictions kept by Live trains, tsr.json (default: this PC's)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    _files(ap, [a.xml] + ([a.restrictions] if a.restrictions else []))
    from rstools import restrictions
    try:
        res = restrictions.run(a.xml, a.out, a.name, a.restrictions)
    except Exception as exc:          # a reader's own error, or one saved to the error log
        _fail(exc)
    print(res.summary)
    if res.warning:
        print(res.warning)
    print(f"Saved {res.path}")


def signal_waits_cli(argv):
    ap = _parser(prog="TrainPlanningTools signal-waits",
                 description="Save the signals trains were held at, by hour, on the routes an Attune XML's trains run "
                             "over, from the train describer recordings Live trains keeps on this PC (the track map's "
                             "Reports > Where trains wait at signals). Saved as Excel")
    ap.add_argument("--xml", required=True, help="the timetable's Attune XML")
    ap.add_argument("--dates", default="", metavar="FIRST:LAST",
                    help="only the days between two dates, e.g. 2026-11-02:2026-11-27 (default: every day kept)")
    ap.add_argument("--days", default="", help="the days of the week as a days-run code, e.g. SX, SO, SuO "
                    "(default: every day)")
    ap.add_argument("--recordings", default="", metavar="FOLDER",
                    help="another Live trains folder's td-recordings (default: this PC's)")
    ap.add_argument("--out", default="", help="output folder on this PC (default: Downloads)")
    ap.add_argument("--name", default="", help="output file name, without .xlsx")
    a = _local_out(ap, ap.parse_args(argv))
    from rstools.days import days_of_code
    from rstools.fsutil import DATES_WRONG_WAY
    dates = _date_span(ap, a.dates, "--dates") if a.dates else None
    if dates and dates[0] > dates[1]:
        ap.error(f"--dates: {DATES_WRONG_WAY}")
    weekdays = tuple(sorted(days_of_code(a.days))) if a.days else tuple(range(7))
    if not weekdays:
        ap.error("--days: give a days-run code, e.g. SX, SO or SuO")
    if a.recordings and not os.path.isdir(a.recordings):
        ap.error(f"--recordings: this folder could not be found: {a.recordings}")
    _files(ap, [a.xml])
    from rstools.livefeed import waits
    try:
        res = waits.run(a.xml, a.out, a.name, dates, weekdays, a.recordings)
    except Exception as exc:          # a reader's own error, or one saved to the error log
        _fail(exc)
    print(res.summary)
    if res.warning:
        print("Warning:", res.warning)
    print(f"Saved {res.path}")
