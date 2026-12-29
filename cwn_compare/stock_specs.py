"""The Stock Tools tab's tasks and their boxes (no window code: read by the window, Side by side and tests)."""
from .compare import CATEGORIES
from rstools.timetable.choices import PL_BOXES

# the settings that are Stock Tools' own: what its Saved settings keep and put back (every other setting, another
# tool's or the window's, is left as it is)
STOCK_KEYS = ("mode", "variant_order", "merge_variants", "merge_diagrams", "merge_berths", "merge_berth_diagrams",
              "book_station", "book_platforms", "book_list", "book_group", "book_notes", "book_compare",
              "book_earlier", "book_hidden_ops",
              "book_timetable",
              "book_services", "book_label", "book_merge", "book_days", "berth_files", "berth_issue", "berth_counts",
              "berth_summary", "berth_maint", "berth_box_rows", "berth_depots_done", "berth_notes", "berth_timetable",
              "berth_next",
              "berth_split",
              "berth_mark_acts",
              "berth_act_colours", "berth_mark_splits", "berth_split_all", "berth_short_weeks", "berth_split_files",
              "berth_mark_rules", "berth_cell_notes", "berth_only_changed", "berth_colour_key", "split_staggers",
              "split_operators",
              "split_tabs", "split_put_away", "berth_calendar", "next_operators", "cwn_tools", "merge_days", "places",
              "berth_rule_files", "berth_period", "berth_period_sheets", "berth_dates",
              "use_others",
              "berth_operator", "berth_leave_out",
              "berth_add", "original", "updated", "output_type", "colour", "highlight_tabs", "only_changed",
              "keep_links",
              "make_report", "report_format", "output_dir", "output_name", "ignore_spacing", "count_diagrams",
              "days", "categories")
REPORT_FORMATS = {"xlsx": "Excel", "pdf": "PDF", "docx": "Word"}
DAY_MODES = ("compare", "cumulative")     # the tasks whose ticked days pick the trains checked
HAS_OLD = {k: has_old for k, _label, has_old, _desc in CATEGORIES}
# berthing charts: mode -> (radio button, [(file box label, kind)], run button, intro)
BOOK_GROUPS = (("TLGN", "TLGN"), ("SNGX", "SNGX"), ("GTR", "All GTR"))     # station book operator: (key, shown)
BERTH_MODES = {
    "berth_make": ("Create a berthing chart from an Attune XML",
                   [("Attune XML (LTP):", "xml"), ("STP XML (optional):", "xml"),
                    ("Layout from chart (optional):", "xlsx"), ("Other operators (optional):", "other")],
                   "Create berthing chart", "Creates a berthing chart from an Attune XML: SNGX in the app's built-in "
                   "layout (or laid out like a chart you choose), TLGN with a sheet for every location its units berth "
                   "at. Choose locations to leave some out or add others. Attach the STP XML too for an STP chart."),
    "berth_dated": ("Create a berthing chart for chosen dates",
                    [("Attune XMLs (LTP and STP, of each timetable):", "xml"),
                     ("Layout from chart (optional):", "xlsx"), ("Other operators (optional):", "other")],
                    "Create chart for dates", "Creates a berthing chart of the nights you choose, up to a whole "
                    "timetable, with each date over its columns. Each date shows the diagrams that run then: STP "
                    "in place of LTP on its own dates. Across a timetable change, choose both timetables' XMLs and "
                    "the old working ties to the new."),
    "berth_next": ("Create next-day diagram numbers from an Attune XML",
                   [("Attune XML (LTP):", "xml"), ("STP XML (optional):", "xml")],
                   "Create next-day diagram numbers", "Lists every unit that ends a diagram, where it berths and "
                   "the diagram it works next, worked out from the berths: the platform or road, the order units came "
                   "in and the end each road is left by. Attune's own number is shown beside it, and any that cannot "
                   "work is marked."),
    "berth_blank": ("Create a blank berthing chart",
                    [("Attune XML for locations (optional):", "xml"), ("Layout from chart (optional):", "xlsx")],
                    "Create blank chart", "Creates a blank berthing chart to fill in by hand: the sheets, berths, "
                    "capacities and cover notes with no units. SNGX has the built-in locations (or those of a chart "
                    "you choose); TLGN has a sheet for every location its units berth at in the XML, or only the "
                    "locations you add. Choose locations to leave some out or add any others."),
    "berth_round": ("Add a round of changes to a berthing chart",
                    [("Berthing chart:", "xlsx"), ("Original Attune XMLs:", "xml"),
                     ("Updated Attune XMLs:", "xml"), ("Other operators (optional):", "other")],
                    "Add round of changes", "Remakes a berthing chart from an updated Attune XML and highlights "
                    "what changed since the original XML."),
    "work_berth": ("Add berthing arrangements to platform workings",
                   [("Platform workings:", "xlsx"), ("Attune XML for siding roads (optional):", "xml"),
                    ("Other operators (optional):", "other")],
                   "Add berthing arrangements", "Saves a copy of platform workings (Victoria, London Bridge or "
                   "Brighton) with each day's berthing arrangements made from the trains: what stands at each "
                   "platform and siding at the end of the day, and the train it works next."),
    "work_check": ("Check platform workings",
                   [("Platform workings:", "xlsx")],
                   "Check platform workings", "Saves a copy of platform workings with each clash, train leaving or "
                   "arriving past another, train too long for its platform and arrival inside the TPRs' platform "
                   "re-occupation margin marked on its platform, and a list of them."),
    "add_others": ("Add other operators' trains to a CWN or platform workings",
                   [("CWN or platform workings:", "xlsx"), ("Other operators:", "other")],
                   "Add other operators' trains", "Saves a copy of a CWN or platform workings with other operators' "
                   "trains (from their Attune XML, a VPT or a Network Rail CIF) added in time order, in grey italics, "
                   "with the operator code as the stock. The existing rows are not changed."),
    "cwn_build": ("Create a CWN from an Attune XML",
                  [("Attune XML:", "xml"), ("VPT (optional):", "vpt"), ("Earlier CWN from TRENT (optional):", "xlsx")],
                  "Create CWN", "Makes a CWN for one week of the timetable from the Attune XML, in TRENT's layout: "
                  "a tab for each location with every train that starts, calls or passes there, its units, inward "
                  "working and berths. The VPT shows reversals, attaching and detaching; an earlier CWN gives location "
                  "names, tabs and route lines."),
    "cwn_periods": ("Combine the CWNs of timetable periods",
                    [("First period's CWN or workings:", "xlsx"), ("Later periods' CWNs (optional):", "xlsx"),
                     ("Attune XML for its date splits (optional):", "xml"),
                     ("VPTs, first period's first (optional):", "vpt"), ("STP XML (optional):", "xml")],
                    "Combine CWNs", "Lays the first period's CWN (or platform workings) out with each later "
                    "period's: the trains a period changes, adds or no longer runs, compared day by day. Choose the "
                    "later periods' CWNs, or the Attune XML to lay its date splits onto the first week's CWN. To split "
                    "one CWN by date, choose the Own tabs layout and the Attune XML."),
    "cwn_check": ("Check a CWN against the Attune XML",
                  [("CWN:", "xlsx"), ("Attune XML:", "xml"), ("VPT (optional):", "vpt")],
                  "Check CWN", "Makes the CWN again from the Attune XML and lists where the two differ: trains, times, "
                  "platforms, units, diagrams, inward and next workings, and CET, wash and fuel. What the XML does not "
                  "hold (the AM column, typed notes) is left out. The VPT adds S, C and P."),
    "date_check": ("Check the date splits",
                   [("Attune XML (LTP):", "xml"), ("STP XML (optional):", "xml")],
                   "Check date splits", "Lists the parts of the timetable where the diagrams change: the main part, "
                   "crossover and short weeks, staggered changes and small splits, what each part changes and its "
                   "likely cause. Flags what needs checking: periods that overlap, temporary changes and parts that "
                   "change very few diagrams."),
    "merges": ("Check unit diagrams and trains for possible merges",
               [("Attune XML (the whole week):", "xml"), ("VPT (optional):", "vpt"),
                ("Attune XML after the merges (optional):", "xml")],
               "Check for merges", "Lists the weekday versions of unit diagrams, trains and crew turns that are the "
               "same or nearly the same and could be put together, Monday to Friday, with the timetable period each "
               "runs in and those from depot to depot marked. With the XML after the merges, "
               "checks that every train and diagram still runs as before on every date."),
    "places": ("List the trains at chosen locations",
               [(label, "plan") for _key, label, *_r in PL_BOXES],                 # (the words its checks use)
               "List trains", "Lists every train at each location on a date or over a range of dates, a tab each, with "
               "its times, planned dwell, platform, operator and stock. STP versions replace the LTP on their own "
               "dates. Saved as Excel."),
    "berth_compare": ("Compare two berthing charts",
                      [("Original berthing chart:", "xlsx"), ("Updated berthing chart:", "xlsx")],
                      "Compare charts", "Compares two berthing charts and highlights the differences in the updated "
                      "one."),
    # (18 Dec 2026: moved here from the Help menu) no files: it is made with this PC's Excel (rstools.stpmacro)
    "stp_macro": ("Create the STP macro workbook", [],
                  "Create macro workbook", "Makes the macro workbook for STP planners, who do not have the app: "
                  "compare CWNs or platform workings, add berthing to platform workings, find missing activities and "
                  "check the berthing chart and platform workings, with this app's rules and lists. Copy it to the "
                  "shared drive. It is made with this PC's Excel, which needs Trust access to the VBA project object "
                  "model ticked (File > Options > Trust Centre > Trust Centre Settings > Macro Settings)."),
}

NEXT_DAY_FROM = (("attune", "Attune's next-working notes"),
                 ("berths", "The berths (platform or road, unit order, road ends)"))
# a berthing chart cell's hover notes (4.37.26, the owner's words): (rstools.berthing.writer.NOTE_KINDS key, tick box)
# a dated chart's sheets (rstools.berthing.dated.SHEETS): (key, words)
PERIOD_SHEETS = (("whole", "A sheet for each location"), ("weekly", "A sheet for each location and week"),
                 ("both", "Both"))
# (5.0.21) how tall each berth's box is on a new chart (rstools.berthing.writer.ROW_MODES): (key, words)
BOX_ROWS = (("full", "As built"), ("capacity", "To each berth's capacity"), ("shown", "To the units shown"))
CELL_NOTES = (("units", "Show unit numbers"), ("acts", "Show activities"), ("trains", "Show trains in and out"))
# the merge check's day groups (rstools.statspack.merges.GROUPINGS; a Stats Pack task before 5.0.8)
MERGE_DAYS = (("neighbours", "Neighbouring days only (SX, MTWO, TWThO...)"), ("any", "Any days (MWFO, TThO...)"))
# how Combine the CWNs of timetable periods lays them out: (key, words). OWN_TABS was the task Split a CWN by date until
# 5.0.50 (cwn_compare.datesplit: the CWN's own rows and look, each part's diagrams in place)
OWN_TABS = "own"
PERIOD_LAYOUTS = (("merged", "Merged: each period's version under the first one's"),
                  ("separate", "Separate: a tab for each period beside each tab"),
                  (OWN_TABS, "Own tabs: the CWN's own tabs, split by date"))
# its file boxes by layout: the later CWNs and VPTs are not used with the CWN's own tabs, the STP XML only with them
PERIOD_ROWS = {OWN_TABS: (0, 2, 4)}
MERGE_DAYS_TIP = ("Which weekdays may be put together: next to each other only, or any of Monday to Friday. Saturday "
                  "and Sunday are never merged into weekdays.")
# the 'Layout from chart' box of the tasks that take one (SNGX)
LAYOUT_ROW = {"berth_make": 2, "berth_blank": 1, "berth_dated": 1}

# every task of the Stock Tools tab, grouped, each group in the order the work goes: (mode, wording)
STOCK_GROUPS = [            # (24 Dec 2026, the owner: the checks and the STP macro in groups of their own)
    ("Compare", [("compare", "Compare two CWNs or platform workings"),
                 ("batch", "Compare two folders of CWNs or workings (batch)"),
                 ("cumulative", "Add a new round to an earlier CWN comparison")]),
    ("Checks", [(mode, BERTH_MODES[mode][0]) for mode in ("cwn_check", "work_check", "date_check",
                                                               "merges")]),
    ("Platform workings", [(mode, BERTH_MODES[mode][0]) for mode in ("work_berth", "add_others")]),
    ("Make and arrange CWNs", [("cwn_build", BERTH_MODES["cwn_build"][0]),
                               ("cwn_periods", BERTH_MODES["cwn_periods"][0]),
                               ("reorder", "Put each train's day variants in order (one CWN)")]),
    ("Berthing charts", [(mode, BERTH_MODES[mode][0]) for mode in ("berth_make", "berth_dated", "berth_next",
                                                                     "berth_blank", "berth_round",
                                                                     "berth_compare")]),
    ("Station books and train lists", [
        ("station", "Create a station working book from an Attune XML (TRACS-RS layout)"),
        ("places", BERTH_MODES["places"][0])]),
    ("STP macro", [("stp_macro", BERTH_MODES["stp_macro"][0])]),
]
CATEGORY_GROUPS = [["CANCELLED", "NEW"],                                  # whole trains
                   ["DAYS", "LOCATION", "PLATFORM", "TIME"],             # timing and route
                   ["BERTHING", "FORMATION", "STOCK"],                   # stock and workings
                   ["NOTES"]]
assert sorted(k for g in CATEGORY_GROUPS for k in g) == sorted(c[0] for c in CATEGORIES)
STOCK_TASKS = [task for _group, tasks in STOCK_GROUPS for task in tasks]

OPENABLE = (".xlsx", ".xlsm", ".xls", ".pdf", ".docx", ".csv", ".txt", ".log")

# the berthing tasks' boxes that take several files, by task and row (every 'other' box does too): said here, not
# guessed from a box's words (the dated chart's 'Attune XMLs (LTP and STP, of each timetable)' was taken as one file)
MANY_ROWS = {("berth_dated", 0), ("berth_round", 1), ("berth_round", 2), ("cwn_periods", 1), ("cwn_periods", 3),
             ("places", 0), ("places", 1)}
# each berthing task's Attune XML boxes, for the Timetable line (the updated ones when adding a round)
XML_ROWS = {"berth_round": (2,), "cwn_periods": (2, 4), "cwn_build": (0,), "cwn_check": (1,),
            "berth_dated": (0,)}


def takes_many(mode: str, row: int) -> bool:
    """Whether a berthing task's box takes several files."""
    return BERTH_MODES[mode][1][row][1] == "other" or (mode, row) in MANY_ROWS


def period_rows(layout: object) -> tuple:
    """The boxes of Combine the CWNs of timetable periods its layout uses."""
    return PERIOD_ROWS.get(str(layout), (0, 1, 2, 3))


def xml_rows(mode: str) -> tuple:
    """A berthing task's Attune XML boxes (the updated ones when adding a round)."""
    return XML_ROWS.get(mode, (0, 1))


# the berthing tasks' 'Other operators' box (kind 'other'): each shows the one shared list (Options.other_files)
OTHER_ROW = {mode: i for mode, spec in BERTH_MODES.items() for i, (_label, kind) in enumerate(spec[1])
             if kind == "other"}

BOOK_COMPARE = "Mark the changes since an earlier timetable"           # the station book's tick (book_compare)
BOOK_COMPARE_TIP = ("Marks what changed in the book since the earlier timetable (changed words bold, in a darker shade "
                    "of the highlight colour) and adds a Changes tab, trains taken out included.")
BOOK_EARLIER_TIP = "The earlier timetable's Attune XML. The same station, platforms, operator and sheets are used."
