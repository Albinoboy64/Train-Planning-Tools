"""The stationbook command."""

import sys

from rstools.commands.base import _colour, _fail, _local_out, _parser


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
    ap.add_argument("--title-operator", dest="operator", default="",
                    help="title text instead of the book operator's, e.g. GTR(TLGN)")
    ap.add_argument("--timetable", default="", help="for the title, e.g. Dec23 (default: from the XML)")
    ap.add_argument("--services", default="", help="for the title (default: from --book-operator, e.g. "
                                                   "'Thameslink and Great Northern services only')")
    ap.add_argument("--label", default="", help="sheet name before SX / SO / Su (default: station (operator))")
    ap.add_argument("--sheets", default="SX,SO,Su", help="day sheets, any of SX,SO,Su (or MO, TO ... for one day)")
    ap.add_argument("--merge", nargs="+", default=[], metavar="FILE",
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
    ap.add_argument("--earlier", default="", metavar="XML",
                    help="an earlier timetable's Attune XML: what changed since it is marked (changed words bold, in a "
                         "darker shade of the highlight colour) and listed on a Changes tab")
    ap.add_argument("--colour", default="", help="with --earlier, the highlight colour: a name (Yellow, "
                                                 "\"Light green\", Orange...) or an RRGGBB code (default Yellow)")
    a = _local_out(ap, ap.parse_args(argv))
    if a.colour and not a.earlier:
        ap.error("--colour is for the changes marked: give the earlier timetable with --earlier")
    a.colour = _colour(ap, a.colour)
    if a.other_operators is not None and not a.merge:
        ap.error("--other-operators chooses among the merged operators: give their files with --merge")
    from rstools.days import DAY_CODES
    from rstools.stationbook import DAY_GROUPS, SINGLE_DAYS, StationBookError
    if a.earlier:
        from rstools.bookchanges import check_file
        try:
            check_file(a.xml, a.earlier)
        except StationBookError as exc:
            ap.error(f"--earlier: {exc}")
    known = {k.casefold(): k for k in [*DAY_GROUPS, *SINGLE_DAYS]}       # any case; SuO as Su (rstools.days)
    known.update({code.casefold(): next(k for k, v in SINGLE_DAYS.items() if v == (i,))
                  for i, code in enumerate(DAY_CODES)})
    sheets = [known.get(s.strip().casefold(), s.strip()) for s in a.sheets.split(",") if s.strip()]
    bad = [s for s in sheets if s not in DAY_GROUPS and s not in SINGLE_DAYS]
    if bad or not sheets:                    # refused before the XML is read, not left out silently
        ap.error(f"--sheets: {'unknown ' + ', '.join(bad) if bad else 'none given'} (use any of "
                 f"{', '.join(dict.fromkeys([*DAY_GROUPS, *SINGLE_DAYS]))})")
    others = None if a.other_operators is None else [o.strip() for o in a.other_operators.split(",") if o.strip()]
    from rstools.stationbook import make_book, make_books, parse_platforms, parse_station_list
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
                                 cell_notes=a.cell_notes, earlier=a.earlier, colour=a.colour)
        except StationBookError as exc:
            _fail(exc)
        for station, path, warnings, summary, error in results:
            print(f"{station}: " + (f"Error: {error}" if error else f"{summary} Saved: {path}"))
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
                                            cell_notes=a.cell_notes, earlier=a.earlier, colour=a.colour)
    except StationBookError as exc:
        _fail(exc)
    for w in warnings:
        print("Warning:", w)
    print(summary)
