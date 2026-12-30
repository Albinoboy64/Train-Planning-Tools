"""The Timing Tools tab's rules, used by the window (tpt_qt.timing): its tasks and the boxes each one shows, where
dropped files go, the output name hint, the Section 4 rule set note, the settings (timetable.json and saved settings),
the checks before a run and the run's summaries.

No window code: every function takes and returns plain values."""
from __future__ import annotations

import datetime as _dt
import os
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from rstools.run_texts import to_heed, warned
from rstools.fsutil import DATES_WRONG_WAY, RUNNING_WRONG_WAY, given_twice, no_file, split_paths
from rstools.naming import agree, file_label, nonzero, plural
from rstools.filetypes import dialog_filter
from rstools.retired import task_now
from rstools.timetable import reference

MODE_TEXT = {
    "timetables": ("Check the GTR timetable against Network Rail", "Check against Network Rail"),
    "print_tt": ("Check a timetable against train prints or an Attune train list", "Check timetable"),
    "prints": ("Compare two sets of train prints or VPT exports", "Compare train prints"),
    "lists": ("Compare two Attune train lists", "Compare train lists"),
    "s4docs": ("Compare two sets of Section 4 PDFs", "Compare Section 4 PDFs"),
    "tprs": ("Compare two sets of Timetable Planning Rules", "Compare TPRs"),
    "tprcheck": ("Check an Attune XML against the Timetable Planning Rules", "Check against the TPRs"),
}
SIDES = {
    "timetables": ("GTR timetable:", "Network Rail timetable:"),
    "print_tt": ("Train prints or Attune train list (reference):", "Timetable to check:"),
    "prints": ("Original train prints or VPT:", "Updated train prints or VPT:"),
    "lists": ("Original Attune train list:", "Updated Attune train list:"),
    "s4docs": ("Original Section 4 PDFs:", "Updated Section 4 PDFs:"),
    "tprs": ("Original TPR PDFs:", "Updated TPR PDFs:"),
    "tprcheck": ("Attune XML:", "Route TPR PDFs:"),
}
XL, PR, LI = (".xlsx", ".xlsm"), reference.PRINT_EXTS, reference.LIST_EXTS
PL = PR + LI                                           # a reference: train prints or an Attune train list
PV = PR + (".vpt",)                                    # two sets of train prints: or Attune VPT exports
FILETYPES = {PV: dialog_filter("prints", "vpt", name="Train prints and VPT exports"),     # (rstools.filetypes)
             PL: dialog_filter("prints", "train_list", name="Train prints and train lists"),
             XL: dialog_filter("workbook"), LI: dialog_filter("train_list"),
             (".pdf",): dialog_filter("pdf"), (".xml",): dialog_filter("xml")}
EXTS = {"timetables": (XL, XL), "print_tt": (PL, XL), "prints": (PV, PV),
        "lists": (LI, LI), "s4docs": ((".pdf",), (".pdf",)), "tprs": ((".pdf",), (".pdf",)),
        "tprcheck": ((".xml",), (".pdf",))}
MULTI = {"print_tt": (True, False), "prints": (True, True), "s4docs": (True, True),     # boxes that take several
         "tprs": (True, True), "tprcheck": (False, True)}                               # files
SEP = " ; "
S4 = "section4"                 # the Section 4 possession check
ASSOC = "associations"          # the associations, RSID and split dwell check (rstools.associations)
TOVR = "tovr"                   # a changes sheet (once TOVR) from Attune's changes report (rstools.timetable.tovr)
DELAYS = "delays"               # delays for chosen services, from HSP and Live (rstools.livefeed.delays)
CHANGES = "changesum"           # the changes between two timetables, grouped (rstools.changesummary)
CHECK = "changecheck"           # whether the changes a change summary gives reasons for worked (rstools.changecheck)
CROWDING = "crowding"           # the worst trains for crowding and performance, and fixes (rstools.crowding)
ROBUST = "robustness"           # where the plan is fragile, from real running (rstools.robust)
# (the trains at chosen locations, rstools.placelist, moved to Stock Tools in 5.0.8: its words and checks stay here)
WORK = "work"                   # how much work each timetable change was (rstools.workload)
RSID = "rsids"                  # every passenger train's RSID against the RSID rules (rstools.rsid)
RELIEFS = "crewreliefs"         # where units stand long enough for a crew change (rstools.crewstands)
CANCELS = "crewcancels"         # trains cancelled for a crew reason, by turn and depot (rstools.crewcancels)
CREWCHECK = "crewcheck"         # the crew prints against the timetable (rstools.crewcheck)
SCHED = "schedule"              # an Attune XML against Network Rail's SCHEDULE (rstools.schedulecheck)
LATE = "laterunning"            # late running from the real times kept on this PC (rstools.livefeed.report)
SPECIAL = (S4, ASSOC, TOVR, DELAYS, CHANGES, CHECK, CROWDING, ROBUST, WORK, RSID, RELIEFS, CANCELS,
           CREWCHECK, SCHED, LATE)   # own boxes
DL_KEYS = ("dl_trains", "dl_d1", "dl_d2", "dl_c1", "dl_c2")         # the delay check's typed boxes and dates
DL_STATION_KEYS = ("dl_from", "dl_to", "dl_t1", "dl_t2", "dl_tocs")    # ...and those for two stations, with no XML
DL_FLAGS = ("dl_daily", "dl_sections", "dl_dwells", "dl_runs", "dl_plats",
            "dl_compare")                                       # its tick boxes (off by default)
DL_BY = (("xml", "An Attune XML"), ("stations", "Two stations (HSP only)"))
DL_BY_TIP = ("An Attune XML: the trains you name in it, from HSP and Live records. Two stations: every train HSP has "
             "between them, with no XML needed.")
DL_DAYS = (("0", "Mon"), ("1", "Tue"), ("2", "Wed"), ("3", "Thu"), ("4", "Fri"), ("5", "Sat"), ("6", "Sun"))
DL_SOURCES = (("both", "HSP and Live records"), ("hsp", "HSP"), ("live", "Live records"))
DL_TRAINS_TIP = ("Headcodes (1F23), service groups (1F, or any start of a headcode) or corridors from Settings > "
                 "Corridors, separated by commas.")
DL_DATES_TIP = "The first and last days to look at. HSP holds trains that have run, so it is asked only before today."
DL_SOURCE_TIP = ("HSP (Historical Service Performance) needs your Rail Data Marketplace key; Live records are "
                 "the train movements kept on this PC while Live trains was on. Where both have a run, HSP's is used.")
DL_DAILY_TEXT = "Late day after day (trains late at the same location on most days)"
DL_SECTIONS_TEXT = "Section running against the plan (real running times against the planned ones)"
DL_DWELLS_TEXT = "Dwells (the time stood at each stop, booked and actual)"
DL_RUNS_TEXT = "Every run (each run's stops, with their booked and actual times)"
DL_PLATS_TEXT = "Platforms used against those booked (from Live records)"
DL_PLATS_TIP = ("How often each booked platform was used, and the trains regularly at another. Live records only: HSP "
                "gives no platforms.")
DL_COMPARE_TEXT = "Compare with a second range of dates"
DL_COMPARE_TIP = "The same trains before and after a change: each measure in both ranges and the change."
DL_NOTE = ("Matched to the trains of the XML. Saved as Excel: each train's and service group's On Time, Time to 3, "
           "Time to 15, PPM and CaSL, lateness, minutes lost by section and delay reasons.")
DL_STATIONS_NOTE = ("Every train HSP (Historical Service Performance) has between the two stations. Saved as Excel: "
                    "each train's arrivals, On Time, Time to 3, Time to 15, PPM and CaSL, the time lost between "
                    "stations and delay reasons.")
DL_STATION_TIP = "Type a station's name and pick it from the list, or type its three-letter code (CRS), e.g. BTN."
DL_TIMES_TIP = "Trains booked to leave the first station between these two times (24-hour clock)."
DL_TOCS_TIP = ("Darwin's two-letter operator codes, e.g. GX (Gatwick Express), SN (Southern), TL (Thameslink). "
               "Leave it blank for every operator.")
S4_BOXES = (("xml", "Attune XML:", False), ("pdf", "Section 4 PDFs:", True),          # (key, label, takes several)
            ("vpt", "GTR VPT (optional):", False), ("others", "Other operators (optional):", True))
# each box: (key, label, the extensions it takes, its file dialog's filter from rstools.filetypes)
ASSOC_BOXES = (("base", "Associations tracker (base):", (".xlsx", ".xlsm"), dialog_filter("workbook")),
               ("xml", "Attune XML:", (".xml",), dialog_filter("xml")),
               ("vpt", "VPT:", (".vpt",), dialog_filter("vpt")))
TOVR_BOXES = (("report", "Attune changes report:", (".pdf",), dialog_filter("pdf")),
              ("vpt", "VPT (optional):", (".vpt",), dialog_filter("vpt")),
              ("xml", "Attune XML of the same plan (optional):", (".xml",), dialog_filter("xml")),
              ("trains", "Trains to check (optional):", (".xlsx", ".xlsm", ".csv", ".txt", ".vpt"),
               dialog_filter("train_check")),
              ("previous", "Previous plan (optional):", (".xml", ".vpt", ".pdf", ".docx", ".docm", ".cif", ".mca"),
               dialog_filter("xml", "vpt", "prints", "cif", name="Plan")),
              ("tracker", "Add to tracker (optional):", (".xlsx",), dialog_filter("workbook")))
_XML_TYPES = dialog_filter("xml")
_PDF_TYPES = dialog_filter("pdf")
_XML_VPT_TYPES = dialog_filter("xml", "vpt", name="Attune XML or VPT")
CS_BOXES = (("old", "Earlier timetable (Attune XMLs, VPT optional):", (".xml", ".vpt"), _XML_VPT_TYPES),
            ("new", "New timetable (Attune XMLs, VPT optional):", (".xml", ".vpt"), _XML_VPT_TYPES),
            ("old_tprs", "Earlier TPRs (optional):", (".pdf",), _PDF_TYPES),
            ("new_tprs", "New TPRs (optional):", (".pdf",), _PDF_TYPES),
            ("old_s4", "Earlier Section 4 (optional):", (".pdf",), _PDF_TYPES),
            ("new_s4", "New Section 4 (optional):", (".pdf",), _PDF_TYPES),
            ("loadings", "GTR loadings (optional):", (".xlsx",), dialog_filter("loadings")),
            ("reasons", "Earlier change summaries (optional):", (".docx",), dialog_filter("word")))
CS_PAIRS = (("old_tprs", "new_tprs", "TPRs"), ("old_s4", "new_s4", "Section 4 documents"))
CS_NOTE = ("Each timetable is its Attune XML, with its STP XMLs if it has them; the main parts are compared. Add each "
           "timetable's VPT to split running time changes into allowances and the sectional running time. Saved as "
           "a Word document: the changes grouped by what they share, largest first, each followed through to the "
           "unit diagrams, with its evidence and a Reason line to fill in.")
CS_REASONS_NOTE = ("Change summaries you made before, with their Reason lines filled in: a reason is suggested "
                   "when the same change turns up again (and kept on this PC for later summaries).")
CS_REAL_TEXT = "Real running in the earlier timetable, from the Live records on this PC"
CS_CREW_TEXT = "Also save the changes for crew, by depot (Excel)"
CS_CREW_TIP = ("A workbook of the turns each changed train touches, connections and breaks cut, and trains sent where "
               "a depot's turns do not go, from the crew prints read under Settings > Crew rules.")
CS_REAL_TIP = ("How the changed trains ran over the earlier timetable's last eight weeks, from the train "
               "movements Live trains kept. Nothing is asked of HSP.")
# what the summary shows (5.0.8): rstools.changesummary.View
CS_PAX_TEXT = "Passenger trains only"
CS_PAX_TIP = "Leave out empty stock, light engines and other trains that are not in the public timetable."
CS_MAJOR_TEXT = "Major changes only"
CS_MAJOR_TIP = ("Leave out platform changes, renumbering, the smaller changes, and retimes or running time changes "
                "under 3 minutes.")
CS_LAYOUTS = (("full", "Full"), ("simple", "Simple: a line for each service group"))
CS_LAYOUT_TIP = ("Full: each group of changes with what it leads to, its evidence and a Reason line. Simple: a line "
                 "for each service group, then each group of changes in one row, with no Reason lines, so the change "
                 "check cannot use it.")
CS_ORDERS = (("size", "Largest first"), ("group", "By service group"))
CS_GROUPS_TIP = ("Only these service groups (the start of the headcode, e.g. 1A, 2H), with commas between them. "
                 "Leave blank for every service group.")
CS_VIEW_KEYS = {"cs_pax": False, "cs_major": False, "cs_layout": "full", "cs_order": "size", "cs_groups": ""}


def cs_view(state: Dict[str, Any]):
    """The change summary's View from Timing Tools' choices."""
    from rstools.changesummary import View, view_groups
    return View(bool(state.get("cs_pax")), bool(state.get("cs_major")),
                view_groups(str(state.get("cs_groups") or "")),
                str(state.get("cs_layout")) if state.get("cs_layout") in dict(CS_LAYOUTS) else "full",
                str(state.get("cs_order")) if state.get("cs_order") in dict(CS_ORDERS) else "size")


CS_DROP = ("Drop the two timetables' Attune XMLs (.xml) and VPTs (.vpt): the first goes in Earlier timetable and the "
           "next in New timetable. Drop TPR and Section 4 PDFs on their own boxes.")
_XLSX_TYPES = dialog_filter("loadings")
CC_BOXES = (("summary", "Change summary (Word, reasons filled in):", (".docx",), dialog_filter("word")),
            ("old", "Earlier timetable (Attune XMLs):", (".xml",), _XML_TYPES),
            ("new", "New timetable (Attune XMLs):", (".xml",), _XML_TYPES),
            ("old_load", "GTR loadings before (optional):", (".xlsx",), _XLSX_TYPES),
            ("new_load", "GTR loadings after (optional):", (".xlsx",), _XLSX_TYPES))
CC_DATES = ("cc_b1", "cc_b2", "cc_a1", "cc_a2")     # before the change: first and last date; after it: the same
CC_NOTE = ("For each change whose Reason line is filled in, the changed trains are compared with similar unchanged "
           "trains, before and after the change, so the season and disruption on the route cancel out. Saved as a "
           "Word document: a verdict for each reason (improved, worse, no clear change or not enough data yet), "
           "with its likely range and what it rests on.")
CC_DATES_TIP = ("Before: a stretch of the earlier timetable (8 to 12 weeks is best). After: from the change on; at "
                "least 4 weeks of each kind of day are needed for a verdict.")
CC_LOAD_TIP = "Loading counts for each period: a crowding reason shows the loads before and after (no verdict)."
CC_DROP = ("Drop the change summary (.docx) with its reasons filled in and the two timetables' Attune XMLs (.xml): "
           "the first XML goes in Earlier timetable and the next in New timetable.")
CR_BOXES = (("xml", "Attune XML (and its STP XMLs):", (".xml",), _XML_TYPES),
            ("loads", "GTR's passenger loading files (one or more periods):", (".xlsx",), _XLSX_TYPES),
            ("tprs", "Timetable Planning Rules (optional):", (".pdf",), _PDF_TYPES))
CR_OPTIONAL = ("tprs",)
CR_DATES = ("cr_d1", "cr_d2")                        # real running: first and last date (blank: the loadings' own)
CR_SOURCES = (("live", "Live records"), ("hsp", "HSP"), ("both", "HSP and Live records"), ("none", "None"))
CR_NOTE = ("Finds the trains most often full, late or with no arrival recorded, suggests why from the counts and "
           "the running, and checks fixes against the plan. Saved as a Word report with a workbook of every train.")
CR_DATES_TIP = "The dates to take real running from. Leave both blank to use the dates the loading files cover."
CR_SOURCE_TIP = ("Where the real running comes from: HSP (Historical Service Performance) needs your Rail Data "
                 "Marketplace key; Live records are the train movements kept on this PC while Live trains was on. None "
                 "checks crowding only.")
CR_DROP = ("Drop the Attune XML (.xml), GTR's passenger loading files (.xlsx) and, if you like, the routes' "
           "Timetable Planning Rules (.pdf): each goes in its own box.")
CR_TPR_TIP = ("The routes' TPRs give each location's headway and minimum turnaround, and the platform lengths, for the "
              "fixes. Without them the fixes keep 3 and 4 minutes, and the report says where.")
RB_BOXES = (("xml", "Attune XML of the timetable that ran (and its STP XMLs):", (".xml",), _XML_TYPES),
            ("new", "New timetable's Attune XML to compare (optional):", (".xml",), _XML_TYPES),
            ("tprs", "Timetable Planning Rules (optional):", (".pdf",), _PDF_TYPES))
RB_OPTIONAL = ("new", "tprs")
RB_CHECKS = (("turnarounds", "Tight turnarounds"), ("connections", "Connections"), ("platforms", "Platform use"),
             ("replay", "Replay delays"), ("crew", "Crew changeovers"))
RB_DATES = ("rb_d1", "rb_d2")                        # real running: first and last date (blank: the check's default)
RB_SOURCES = (("live", "Live records"), ("hsp", "HSP"), ("both", "HSP and Live records"))
RB_NOTE = ("Finds where the plan is fragile from how it really ran: tight unit turnarounds, connections at "
           "interchanges, platform use, last period's delays replayed through the unit diagrams and crew reliefs, "
           "or the crew changeovers most often missed. Give a new timetable to see how it would cope. Saved as a "
           "Word report with a workbook.")
RB_CHECK_TIP = ("Tight turnarounds, Connections and Crew changeovers take HSP too; Platform use and Replay delays "
                "need Live records (HSP has no platforms and is asked one train at a time).")
RB_DATES_TIP = ("The dates to take real running from. Leave both blank for the last 28 days, or for Replay delays "
                "the last complete rail period.")
RB_SOURCE_TIP = ("Where the real running comes from: Live records are the train movements kept on this PC while Live "
                 "trains was on; HSP needs your Rail Data Marketplace key and is asked about the 100 tightest "
                 "turnarounds or connections only.")
RB_DROP = ("Drop the Attune XML of the timetable that ran (.xml), then, if you like, the new timetable's XML and the "
           "routes' Timetable Planning Rules (.pdf).")
RB_TPR_TIP = ("The routes' TPRs give each location's minimum turnaround. Without them every turnaround needs 4 "
              "minutes, and the report says where.")
_PLAN_EXTS = (".xml", ".vpt", ".cif", ".mca", ".pdf", ".docx", ".docm")
_PLAN_TYPES = dialog_filter("xml", "vpt", "cif", "prints", name="Timetable files")
PL_BOXES = (("files", "Timetable (Attune XML and its STP XMLs, other operators' files):", _PLAN_EXTS, _PLAN_TYPES),
            ("compare", "Timetable to compare with (optional):", _PLAN_EXTS, _PLAN_TYPES))
PL_OPTIONAL = ("compare",)
PL_TEXTS = ("pl_places", "pl_d1", "pl_d2", "pl_cdate")   # the typed boxes
PL_SHOW = (("calls", "Passenger calls"), ("stops", "Other stops"), ("passes", "Passing"), ("ecs", "Empty stock"))
PL_REAL = (("none", "None"), ("live", "Live records"), ("hsp", "HSP"), ("both", "HSP and Live records"))
PL_PLACES_TIP = ("Locations separated by semicolons: names as the XML names them, TIPLOCs or three-letter codes "
                 "(CRS). Each gets its own tab.")
PL_DATES_TIP = "A date, or the first and last dates of a range. Leave the last date blank for one date."
PL_SHOW_TIP = "Empty stock covers every train that is not a passenger train; untick it for passenger trains only."
PL_COMPARE_TIP = ("Another date of the same timetable, or another timetable's files above, on one date: each train "
                  "is paired with its version there and the changes are named.")
PL_REAL_TIP = ("The real dwells recorded on the dates listed before today: Live records are the train movements kept "
               "on this PC while Live trains was on; HSP needs your Rail Data Marketplace key.")
WK_BOXES = (("xml", "Timetables (Attune XMLs, LTP and STP, any order):", (".xml",), _XML_TYPES),
            ("prints", "Crew prints (optional):", (".docx", ".docm"), dialog_filter("word")))
WK_OPTIONAL = ("prints",)
WK_TEXTS = ("wk_periods", "wk_weights", "wk_cutoffs")          # the typed boxes
WK_XML_TIP = ("Each timetable's LTP Attune XML, two or more, with any STP XMLs: they are put in date order and each "
              "STP XML with the timetable it falls in.")
WK_PRINTS_TIP = ("TRENT crew prints (Word) of two or more of the timetables: each goes with the timetable its "
                 "turns' dates fall in, and crew turns are counted where both timetables of a change have prints.")
WK_PERIODS_TIP = ("Schemes or periods whose STP work to count from the STP XMLs, each a name, a colon and its dates, "
                  "separated by semicolons, e.g. Brighton blockade: 01/02/2027-14/02/2027.")
WK_WEIGHTS_TIP = ("How much a train, a diagram and a crew turn change take against each other, for one overall "
                  "figure, e.g. trains=1, diagrams=4, crew=3. Leave blank to show each area on its own.")
WK_REWORK_TEXT = "Count the rework between proofs"
WK_REWORK_TIP = ("Sets each proof of a timetable against the one before it. Choose every proof's Attune XML: XMLs with "
                 "the same dates are proofs of one timetable, in the order they were exported.")
WK_CUTOFFS_TIP = ("Counts the changes made after a date, from the last proof exported on or before it to the last "
                  "proof, e.g. 01/09/2026. Give one for each timetable, separated by semicolons.")
WK_NOTE = ("Counts the trains, unit diagrams and crew turns changed from each timetable to the next, each split "
           "version as a change, and sets each change against the change before (more or less work). Saved as "
           "Excel, with a chart.")
WK_DROP = "Drop the timetables' Attune XMLs (.xml) and, if you like, their crew prints (.docx)."
_RSID_TYPES = dialog_filter("rsid_list")
RS_BOXES = (("file", "VPT or RSID list:", (".vpt", ".csv", ".xlsx", ".xlsm"), _RSID_TYPES),
            ("earlier", "Earlier timetable (optional):", (".vpt", ".csv", ".xlsx", ".xlsm"), _RSID_TYPES))
RS_OPTIONAL = ("earlier",)
RS_FILE_TIP = ("The timetable's Attune VPT export (it holds each train's RSID number and portion), or an RSID list "
               "exported from the plan as CSV or Excel, with a Full RSID column.")
RS_EARLIER_TIP = ("The timetable before, as a VPT or RSID list: trains whose RSID changed from it are listed, as an "
                  "RSID is kept from one timetable to the next wherever possible.")
RS_NOTE = ("Checks every passenger train has an RSID, of its own brand (SN, GX, TL, GN), used once a day (or by an "
           "association's portions 01 and 02), odd or even as its headcode, in its service group's range, and the "
           "same on every day the journey runs. Saved as Excel.")
RS_FILL_TEXT = "Save a copy of the VPT with the RSIDs filled in"
RS_FILL_TIP = ("Gives each passenger train its RSID from the earlier timetable, in place of one it has now, or a new "
               "one by its time band where it is not there. Only the RSID and business sector change.")
RS_DROP = "Drop the timetable's VPT (.vpt) or RSID list (.csv or .xlsx), and if you like the earlier timetable's."
KR_BOXES = (("xml", "Attune XML (LTP and STP):", (".xml",), _XML_TYPES),)
KR_XML_TIP = "The timetable's LTP Attune XML, with any STP XMLs of it."
KR_LEAST = (1, 240, 5)                           # the least stand in minutes: from, to, and what it starts at
KR_LEAST_TIP = "Stands shorter than this are left out. It should be enough for one crew to leave and the next to join."
KR_OPS_TIP = "Only these operators' unit diagrams. None chosen: all of them."
KR_NOTE = ("Lists where units stand long enough for a crew change at the relief points, by station and hour, with the "
           "walk between platforms and to the signing-on point, or how the crew travels there. The relief points, "
           "walking times and turns are the ones read under Settings > Crew rules. Saved as Excel.")
KR_DROP = "Drop the timetable's Attune XML (.xml), with any STP XMLs of it."
KC_DATES = ("kc_d1", "kc_d2")
KC_DATES_TIP = "The days to look at, up to today. Days when Live trains was off are missing from the running record."
KC_NOTE = ("Lists the trains cancelled for a crew reason in the running record kept on this PC while Live trains was "
           "on, traced to the turns and depots of the crew prints read under Settings > Crew rules. Saved as Excel.")
KC_DROP = "This task takes no files: choose the dates and run it."
CK_BOXES = (("xml", "Attune XML:", (".xml",), _XML_TYPES),
            ("prints", "Crew prints:", (".docx", ".docm"), dialog_filter("word")))
CK_MULTI = ("prints",)
CK_XML_TIP = "The timetable's LTP Attune XML."
CK_PRINTS_TIP = ("The same timetable's TRENT crew prints (Word). Trains without a turn are looked for only when the "
                 "drivers' prints are among them.")
CK_NOTE = ("Lists the trains no driver's turn works, and the trains in the crew prints that are not in the timetable "
           "or are timed differently there, on the dates both cover. Trains a crew only travels on, prepares or puts "
           "away are left out. Saved as Excel.")
CK_DROP = "Drop the timetable's Attune XML (.xml) and its crew prints (.docx)."
NR_BOXES = (("xml", "Attune XML:", (".xml",), _XML_TYPES),
            ("file", "SCHEDULE file:", (".gz", ".json"), dialog_filter("schedule")))
NR_MULTI, NR_OPTIONAL = ("xml",), ("file",)
NR_XML_TIP = "The timetable's LTP Attune XML, with any STP XMLs of it."
NR_FILE_TIP = ("Network Rail's whole timetable (SCHEDULE). Leave blank for the file Live trains fetches each day and "
               "keeps on this PC.")
NR_DAY_TIP = ("The date to compare; leave blank for the first Wednesday that both the XML and Network Rail's file "
              "cover. Dates before the file's own cannot be compared.")
NR_STP_TEXT = "Include short-term (STP) changes"
NR_STP_TIP = ("Compares the date as each side's STP changes and cancellations leave it. Left clear, the XML's LTP "
              "trains are compared with Network Rail's long-term timetable.")
NR_NOTE = ("Lists the trains only one of them has, and the times, platforms, stops and routes that differ, on one "
           "date. Short-notice (VSTP) trains, public times and buses are not compared. Saved as Excel.")
NR_DROP = "Drop the Attune XML (.xml), or Network Rail's SCHEDULE file (.json.gz)."
LR_DATES = ("lr_d1", "lr_d2")
LR_DATES_TIP = "The days to look at: every day kept to start with. Days when Live trains was off are missing."
LR_NOTE = ("Shows how late trains ran at each location, hour, train, service group and day of the week, from the real "
           "times kept on this PC while Live trains was on. The track map's Reports > Late running report saves the "
           "same for every day kept. Saved as Excel.")
TOVR_OPTIONAL = ("vpt", "xml", "trains", "previous", "tracker")
TOVR_MULTI = ("previous",)                           # boxes that take several files
TOVR_PREVIOUS_NOTE = ("The plan Network Rail already has (its Attune XML or VPT, train prints or Network Rail's CIF; "
                      "one or more). A train changed back to it, or added since and now cancelled, is listed: nothing "
                      "need be sent for it, and its rows can come off the tracker. Needs the VPT or XML of the plan "
                      "now.")
TOVR_OPCOL_TEXT = "Add an Operator column (needs the XML)"
TOVR_OPCOL_TIP = ("Each row's operator in a column after Other information. On a tracker it goes in the tracker's "
                  "own Operator column, if it has one.")
TOVR_BY_TYPE = ("report", "vpt", "xml", "tracker")    # the boxes a file dropped on the page goes to, by its type
TOVR_XML_NOTE = ("With the XML, each train's operator is found from the units that work it, so the sheet can show "
                 "some operators only.")
TOVR_OPS_TEXT = "Operators to show:"
TOVR_OPS_TIP = ("Needs the XML. A train whose operator the XML does not show (a cancelled train with no train in "
                "its place) is kept, and listed in the details.")
TOVR_TRAINS_NOTE = ("The trains you meant to change (an Excel or CSV list, or a VPT of them from Attune): each one "
                    "is checked for a row on the sheet and, with the XML or VPT, for a place in Attune.")
TOVR_REVIEW_TEXT = "Read the report"
TOVR_REVIEW_TIP = "Read the report and list its rows below, to add a note to any of them before you create the sheet."
TOVR_REVIEW_NOTE = ("Type a note beside any row: it goes in that row's Other information, after the words above. "
                    "An alteration can be reworded here too, and a row left off the sheet. They are kept for this "
                    "report, so they are here again when you read it next time.")
TOVR_NOTES_HEADINGS = ("TID", "Days run", "Time", "Alteration", "Note", "Previous plan", "Leave off")
TOVR_EDITABLE = (3, 4)                               # the review table's columns the planner types in
TOVR_LEAVE_COL = 6
TOVR_MERGE_TEXT = "Merge trains with the same change at a standard interval into one row"
TOVR_MERGE_TIP = ("Trains with the same change, days and route every 15, 20 or 30 minutes, hourly or two-hourly "
                  "(three or more) are put on one row that lists each TID.")
TOVR_OTHER_TEXT = "Other information (optional):"
TOVR_OTHER_TIP = ("Your own words for the Other information column of every row, e.g. the bid's name (Bid 5) or "
                  "a reason (Signaller request).")
TOVR_NOTE = ("The changes report, from Attune: select the trains, click Compare to previous timetable by date and "
             "check the report's filter, then right-click, choose Print preview and print it to PDF.")
TOVR_ABOUT = ("Saved as a changes sheet (SX, Sat and Sun tabs), worded as the planners write it. With the VPT, every "
              "train in it is checked for an entry. With a tracker, the rows are added to a copy of it, below its "
              "own rows: nothing on it is changed.")
TOVR_DROP = ("Drop Attune's changes report (.pdf) and, if you like, the VPT (.vpt) and Attune XML (.xml) of the "
             "same plan and the tracker to add to (.xlsx). Drop the previous plan's files on their own box.")
TASK_GROUPS = [          # the Task list: each group in the order the work goes (regrouped 18 Dec 2026)
    ("Timetable checks", [("timetables", MODE_TEXT["timetables"][0]),
                          (SCHED, "Check an Attune XML against Network Rail's timetable"),
                          ("print_tt", MODE_TEXT["print_tt"][0]),
                          (ASSOC, "Check associations and RSIDs against the tracker"),
                          (RSID, "Check every passenger train's RSID")]),
    ("Train prints and lists", [("prints", MODE_TEXT["prints"][0]), ("lists", MODE_TEXT["lists"][0])]),
    ("Section 4 and Timetable Planning Rules (TPRs)", [(S4, "Check an Attune XML against Section 4 possessions"),
                                                       ("tprcheck", MODE_TEXT["tprcheck"][0]),
                                                       ("s4docs", MODE_TEXT["s4docs"][0]),
                                                       ("tprs", MODE_TEXT["tprs"][0])]),
    ("How the plan ran", [(DELAYS, "Check delays for chosen services (past trains, from HSP and Live records)"),
                          (CROWDING, "Check crowding and performance"),
                          (ROBUST, "Check how robust the plan is"),
                          (LATE, "Report late running")]),
    ("Crew", [(CREWCHECK, "Check crew prints against the timetable"),
              (RELIEFS, "List crew reliefs and their walks"), (CANCELS, "List crew cancellations")]),
    ("Timetable changes", [(TOVR, "Create a changes sheet from an Attune changes report"),
                           (CHANGES, "Summarise the changes between two timetables"),
                           (CHECK, "Check whether timetable changes worked"),
                           (WORK, "Measure the work of each timetable change")]),
]
FORMATS = (("xlsx", "Excel"), ("pdf", "PDF"), ("docx", "Word"))
PAX_TEXT = "Passenger times only (leave out passing and working-only times)"
PAX_TIP = ("For prints where one side does not show the intermediate timing points: passing times and calls without "
           "a public time are not compared.")
HL_TEXT = "Also save the PDFs with the changes highlighted"
HL_TIP = ("Saves a copy of the updated PDFs (changes yellow, additions green) and of the original PDFs (removals red) "
          "beside the report. Each highlight has a note saying what changed.")
STATIONS_TEXT = "Station checks (turnarounds, platform re-occupation and train lengths)"
STATIONS_TIP = ("Also lists turnarounds below the TPRs' minimum, platforms re-occupied sooner than their margin, and "
                "trains longer than their booked platform.")
ASSOC_NOTE = "Saved as an updated tracker: the base for the next timetable."
STOP_TIP = "Stop the run (Esc). Files already finished are kept; the one being made is not saved."
S4_DROP = "Drop the Attune XML (.xml), Network Rail's Section 4 PDFs and any VPTs."
# other operators' files: the one list every tool shares (opts.other_files: berthing charts, the station book, the
# track map...), so the Section 4 check takes whatever the shared reader takes (rstools.stationbook.read_plan)
OTHERS_EXTS = (".vpt", ".xml", ".pdf", ".docx", ".docm", ".cif", ".mca")
OTHERS_TIP = ("Other operators' VPTs, Attune XMLs, F3 prints or CIF files, checked too. The same list as on the "
              "berthing chart, the station working book and the track map: a change here shows there.")
ASSOC_DROP = "Drop the associations tracker (.xlsx), the Attune XML (.xml) and the VPT (.vpt)."
FILES_DROP = "Drop Excel timetables or train lists (.xlsx), train prints (.pdf / .docx) or Attune VPT exports (.vpt)."
ONE_FILE = "That box takes one file, so the first was used."
MODES_ALL = tuple(MODE_TEXT) + SPECIAL
# a run's result and notification, in a few words each (Side by side says the same: crosslinks.end_titles)
DONE_TITLES = {S4: "Section 4 check finished", ASSOC: "Associations check finished", TOVR: "Changes sheet created",
               DELAYS: "Delay check finished", CHANGES: "Change summary created",
               CHECK: "Change check finished", CROWDING: "Crowding check finished",
               ROBUST: "Robustness check finished", WORK: "Work measured",
               RSID: "RSID check finished", RELIEFS: "Crew reliefs listed",
               CANCELS: "Crew cancellations listed", CREWCHECK: "Crew print check finished",
               SCHED: "Network Rail timetable check finished",
               LATE: "Late running report created", "timetables": "Timetable check finished",
               "print_tt": "Timetable check finished", "prints": "Train print comparison finished",
               "lists": "Train list comparison finished", "s4docs": "Section 4 comparison finished",
               "tprcheck": "TPR check finished", "tprs": "TPR comparison finished"}
FAILED_TITLES = {S4: "Section 4 check failed", ASSOC: "Associations check failed",
                 TOVR: "Changes sheet not created", DELAYS: "Delay check failed",
                 CHANGES: "Change summary not created", CHECK: "Change check failed",
                 CROWDING: "Crowding check failed", ROBUST: "Robustness check failed",
                 WORK: "Work not measured", RSID: "RSID check failed",
                 RELIEFS: "Crew reliefs not listed", CANCELS: "Crew cancellations not listed",
                 CREWCHECK: "Crew print check failed", SCHED: "Network Rail timetable check failed",
                 LATE: "Late running report not created", "timetables": "Timetable check failed",
                 "print_tt": "Timetable check failed", "prints": "Train print comparison failed",
                 "lists": "Train list comparison failed", "s4docs": "Section 4 comparison failed",
                 "tprcheck": "TPR check failed", "tprs": "TPR comparison failed"}


def settings_path() -> str:
    from rstools.branding import settings_dir
    return os.path.join(settings_dir(), "timetable.json")


def join(existing: str, new: Sequence[str]) -> str:
    """Files added to a box's own (each once, in order)."""
    return SEP.join(dict.fromkeys(split_paths(existing) + list(new)))


# ------------------------------------------------------------------------------------------------------ the boxes
@dataclass
class Look:
    """What a task shows."""
    section: str                       # 'compare', 's4' or 'assoc': which input card
    cmp: str                           # the comparison its two boxes are set for (kept while another task is shown)
    labels: Tuple[str, str]
    multi: Tuple[bool, bool]           # each box takes several files ('Add...' and 'Clear')
    pax: bool                          # 'Passenger times only'
    highlight: bool                    # 'Also save the PDFs with the changes highlighted'
    stations: bool                     # 'Station checks', for the TPR check
    swap: bool                         # 'Swap the two files'
    formats: bool                      # the Save as row (a tracker: Excel only)
    run_text: str


def layout(mode: str, last_cmp: str) -> Look:
    cmp = mode if mode in MODE_TEXT else last_cmp
    multi = MULTI.get(cmp, (False, False))
    section = {S4: "s4", ASSOC: "assoc", TOVR: "tovr", DELAYS: "delays",
               CHANGES: "changesum", CHECK: "changecheck", CROWDING: "crowding",
               ROBUST: "robustness", WORK: "work", RSID: "rsids", RELIEFS: "crewreliefs",
               CANCELS: "crewcancels", CREWCHECK: "crewcheck", SCHED: "schedule",
               LATE: "laterunning"}.get(mode, "compare")
    run_text = {S4: "Check Section 4", ASSOC: "Check associations", TOVR: "Create changes sheet",
                DELAYS: "Check delays", CHANGES: "Summarise changes", CHECK: "Check the changes worked",
                CROWDING: "Check crowding", ROBUST: "Check robustness",
                WORK: "Measure work", RSID: "Check RSIDs", RELIEFS: "List crew reliefs",
                CANCELS: "List cancellations", CREWCHECK: "Check crew prints",
                SCHED: "Check against Network Rail",
                LATE: "Report late running"}.get(mode, MODE_TEXT[cmp][1])
    return Look(section, cmp, SIDES[cmp], multi, cmp == "prints", cmp in ("s4docs", "tprs"), cmp == "tprcheck",
                cmp not in ("print_tt", "tprcheck"), mode not in (ASSOC, TOVR, DELAYS, CHANGES, CHECK,
                                                                  CROWDING, ROBUST, WORK, RSID, RELIEFS, CANCELS,
                                                                  CREWCHECK, SCHED, LATE),
                run_text)


def fits(cmp: str, side: int, text: str) -> bool:
    """The files in a box are of the kind the comparison takes on that side (else the box is emptied)."""
    return all(p.lower().endswith(EXTS[cmp][side]) for p in split_paths(text))


def rule_set_text(pdf_text: str) -> str:
    """Which Section 4 rules the check will use: the PDFs chosen, else the rule set in use."""
    from rstools import rules
    info = rules.active_set_info()
    if split_paths(pdf_text):
        return "The PDFs chosen above are used." + (f" Leave the box blank to use the rule set {info['name']}."
                                                   if info else "")
    if info:
        return (f"With the PDF box blank, the check uses the rule set {info['name']}: "
                f"{plural(int(info['possessions']), 'possession row')}.")
    return "No Section 4 rule set has been added. Choose the PDFs, or add them once as a rule set."


def name_hint(mode: str, a: str, b: str, s4_xml: str, as_xml: str, running: Optional[Dict[str, Any]] = None) -> str:
    """The name the output gets if the name box is left blank."""
    if mode == S4:
        xml = s4_xml.strip()
        return f"Section 4 check – {os.path.splitext(os.path.basename(xml))[0] if xml else '[XML name]'}"
    if mode == CHANGES:
        from rstools.changesummary import default_name as cs_name
        st = running or {}
        old, new = (split_paths(str(st.get(k, "") or ""))[:1] for k in ("cs_old", "cs_new"))
        return cs_name(old[0] if old else "[earlier XML]", new[0] if new else "[new XML]")
    if mode == CHECK:
        from rstools.changecheck import default_name as cc_name
        summary = split_paths(str((running or {}).get("cc_summary", "") or ""))[:1]
        return cc_name(summary[0] if summary else "[change summary]")
    if mode == CROWDING:
        from rstools.crowdreport import default_name as cr_name
        xmls = split_paths(str((running or {}).get("cr_xml", "") or ""))[:1]
        return cr_name(xmls or ["[timetable]"])
    if mode == WORK:
        return "Timetable work – [first timetable] to [last timetable]"
    if mode == RSID:
        from rstools.rsid import default_name as rs_name
        chosen = split_paths(str((running or {}).get("rs_file", "") or ""))[:1]
        return rs_name(chosen[0] if chosen else "")
    if mode == RELIEFS:
        from rstools.crewstands import default_name as kr_name
        chosen = split_paths(str((running or {}).get("kr_xml", "") or ""))[:1]
        return kr_name(chosen[0] if chosen else "[XML name]")
    if mode == CREWCHECK:
        from rstools.crewcheck import default_name as ck_name
        return ck_name(str((running or {}).get("ck_xml", "") or "").strip().strip('"') or "[XML name]")
    if mode == SCHED:
        from rstools.schedulecheck import default_name as nr_name
        chosen = split_paths(str((running or {}).get("nr_xml", "") or ""))[:1]
        try:
            return nr_name(chosen[0] if chosen else "[XML name]", schedule_day(running or {}))
        except ValueError:                              # (a date still being typed)
            return nr_name(chosen[0] if chosen else "[XML name]")
    if mode == LATE:
        from rstools.livefeed.report import STEM
        return STEM
    if mode == CANCELS:
        from rstools.crewcancels import default_name as kc_name
        try:
            return kc_name(cancel_dates(running or {}))
        except ValueError:
            return "Crew cancellations – [first date] to [last date]"
    if mode == ROBUST:
        from rstools.robust import Query as RobustQuery
        from rstools.robustreport import default_name as rb_name
        run = running or {}
        xmls = split_paths(str(run.get("rb_xml", "") or ""))[:1]
        check = str(run.get("rb_check") or "turnarounds")
        return rb_name(RobustQuery(tuple(xmls) or ("[timetable]",), check if check in dict(RB_CHECKS) else
                                   "turnarounds"))
    if mode == TOVR:
        from .tovr import default_stem as tovr_stem
        report = (running or {}).get("tv_report", "").strip().strip('"')
        tracker = (running or {}).get("tv_tracker", "").strip().strip('"')
        if tracker:
            return tovr_stem(report, tracker)
        return tovr_stem(report) if report else "[report name] – Changes sheet"
    if mode == DELAYS:
        from rstools.livefeed.delays import default_name as dl_name
        from rstools.statspack.period import PeriodError, parse_date
        st = running or {}
        try:
            d1 = parse_date(str(st.get("dl_d1", "") or ""), "first date")
            d2 = parse_date(str(st.get("dl_d2", "") or ""), "last date")
        except PeriodError:
            if by_stations(st):
                return "Delays [from] to [to] [first date] to [last date]"
            return "Delays [trains] [first date] to [last date]"
        if by_stations(st):
            frm, to = crs_of(str(st.get("dl_from", "") or "")), crs_of(str(st.get("dl_to", "") or ""))
            return dl_name("FROM to TO", d1, d2).replace("FROM to TO", f"{frm or '[from]'} to {to or '[to]'}", 1)
        picks = str(st.get("dl_trains", "") or "").strip()      # (none yet: '[trains]', kept as a hint)
        return dl_name(picks, d1, d2) if picks else dl_name("TRAINS", d1, d2).replace("TRAINS", "[trains]", 1)
    if mode == ASSOC:
        from rstools.associations.names import default_stem
        return default_stem(as_xml.strip()) if as_xml.strip() else "[XML name] – Associations and RSIDs"
    if mode == "timetables":
        return "[NR timetable] Consolidated Timetable Comparison"
    if mode == "print_tt":
        return "[reference] vs [timetable] Consolidated Timetable Comparison"
    from .engine import OUTPUT_NAMES, default_name
    got = default_name(mode, split_paths(a), split_paths(b))
    if got:
        return got
    if mode == "tprcheck":
        return "[XML name] TPR Check"
    return f"[today's date] [original] vs [updated] {OUTPUT_NAMES.get(mode, OUTPUT_NAMES['lists'])}"


def task_name(mode: str) -> str:
    """The task's name as the Task list shows it."""
    return next((text for _g, tasks in TASK_GROUPS for key, text in tasks if key == mode), mode)


def done_title(mode: str) -> str:
    """A finished run's result and notification title ('' where it is '<task name> finished': widgets.finish_title)."""
    return DONE_TITLES.get(mode, "")


def failed_title(mode: str) -> str:
    return FAILED_TITLES.get(mode, f"{task_name(mode)} failed")


def warnings_note(count: int) -> str:
    """The line a result adds for the warnings its run logged ('' for none)."""
    return f"{plural(count, 'warning')}, listed under Details." if count else ""


def plain_warnings(warnings: Sequence[str]) -> List[str]:
    """Warnings without the log's 'Warning: ', for the result bar."""
    return [w.removeprefix("Warning: ") for w in to_heed(warnings)]


def section4_unchecked(count: int) -> str:
    """The line a Section 4 check adds for its warnings that need a look: what they name is in the report's own
    list."""
    return f"{plural(count, 'warning')}: see 'Not Checked' in the report, or Details." if count else ""


def hsp_key_text(has_key: bool) -> Tuple[str, str]:
    """The running check's key row: what it says, and its Settings > Accounts and keys button's words."""
    if has_key:
        return "Added.", "Change key..."
    return "Not added yet.", "Add key..."


def choose_title(cmp: str, side: int) -> str:
    """The file dialog's title for a comparison's box: 'Choose the original Section 4 PDFs' where the box takes
    several files, 'Choose the Attune XML' where it takes one."""
    words = file_label(SIDES[cmp][side])
    if MULTI.get(cmp, (False, False))[side]:
        import re
        words = re.sub(r"\b(print|PDF|XML|VPT)\b", r"\1s", words)
    return "Choose the " + words


def unique(paths: Sequence[str]) -> List[str]:
    """The files once each (the same file typed or added twice is read once), in order."""
    seen, out = set(), []
    for p in paths:
        key = os.path.normcase(os.path.normpath(p))
        if key not in seen:
            seen.add(key)
            out.append(p)
    return out


# ------------------------------------------------------------------------------------------------------ drops
@dataclass
class Placed:
    """Where dropped files go: a warning (nothing usable), the task to show, the boxes' new text, a status line."""
    warning: str = ""
    mode: str = ""
    files: Dict[str, str] = field(default_factory=dict)      # 'a' / 'b', 's4_xml'..., 'as_base'...
    status: str = ""


def drop_route(paths: Sequence[str], mode: str, on_s4: bool = False) -> str:
    """Which placing dropped files need: 'assoc', 's4', 'pdfs' (all PDFs: read them to tell Section 4 PDFs from
    train prints, off the window's thread) or 'files'."""
    xmls = [p for p in paths if p.lower().endswith(".xml")]
    tovr_exts = tuple(dict.fromkeys(e for _k, _t, exts, _ft in TOVR_BOXES for e in exts))
    if mode == TOVR and paths and all(p.lower().endswith(tovr_exts) for p in paths) and not on_s4:
        return "tovr"
    if mode == DELAYS and len(paths) == 1 and paths[0].lower().endswith(".xml") and not on_s4:
        return "delays"
    if mode == CHANGES and paths and not on_s4:
        return "changesum"
    if mode == CHECK and paths and not on_s4:
        return "changecheck"
    if mode == CROWDING and paths and not on_s4:
        return "crowding"
    if mode == WORK and paths and not on_s4:
        return "work"
    if mode == RSID and paths and not on_s4:
        return "rsids"
    if mode == ROBUST and paths and not on_s4:
        return "robustness"
    if mode == CREWCHECK and paths and not on_s4:
        return "crewcheck"
    if mode == SCHED and paths and not on_s4:
        return "schedule"
    if mode in (RELIEFS, CANCELS, LATE) and paths and not on_s4:
        return "crew"
    if mode == "tprcheck" and paths and all(p.lower().endswith((".xml", ".pdf")) for p in paths) and not on_s4:
        return "files"                                 # (its own boxes: the XML and the route TPRs)
    if mode == ASSOC or (xmls and any(p.lower().endswith(ASSOC_BOXES[0][2]) for p in paths)):
        return "assoc"
    if on_s4 or xmls or (mode == S4 and any(p.lower().endswith(".vpt") for p in paths)):
        return "s4"
    if paths and all(p.lower().endswith(".pdf") for p in paths):
        return "pdfs"
    return "files"


def all_section4(paths: Sequence[str]) -> bool:
    """Every PDF is a Section 4 document (stops at the first that is not; reads the PDFs: off the window's thread)."""
    from .sniff import is_section4
    try:
        return all(is_section4(p) for p in paths)
    except Exception:                                  # a PDF that cannot be read is not one
        return False


def place_section4(paths: Sequence[str], boxes: Dict[str, str], key: str = "") -> Placed:
    """The Attune XML, Section 4 PDFs and VPTs into the Section 4 check's boxes (`boxes`: their text, by key;
    `key`: the box they were dropped on, if one: every file Other operators takes, dropped on it, goes there).
    The boxes for several files (the PDFs, other operators) add the files dropped to their own."""
    if key == "others":
        theirs = [p for p in paths if p.lower().endswith(OTHERS_EXTS)]
        if theirs:
            return Placed(mode=S4, files={"others": join(boxes.get("others", ""), theirs)})
    xmls = [p for p in paths if p.lower().endswith(".xml")]
    pdfs = [p for p in paths if p.lower().endswith(".pdf")]
    vpts = [p for p in paths if p.lower().endswith(".vpt")]
    if not xmls and not pdfs and not vpts:
        return Placed(warning=S4_DROP)
    out: Dict[str, str] = {}
    if vpts:                       # the first goes in "GTR VPT" when it is empty, the rest are other operators'
        if key != "others" and (key == "vpt" or not boxes.get("vpt", "").strip()):
            out["vpt"] = vpts.pop(0)
        if vpts:
            out["others"] = join(boxes.get("others", ""), vpts)
    if xmls:
        out["xml"] = xmls[0]
    if pdfs:
        out["pdf"] = join(boxes.get("pdf", ""), pdfs)
    return Placed(mode=S4, files=out)


def place_associations(paths: Sequence[str]) -> Placed:
    out = {}
    for key, _text, exts, _ft in ASSOC_BOXES:
        found = [p for p in paths if p.lower().endswith(exts)]
        if found:
            out[key] = found[0]
    return Placed(mode=ASSOC, files=out) if out else Placed(warning=ASSOC_DROP)


def place_changes(paths: Sequence[str], boxes: Dict[str, str], box: str = "") -> Placed:
    """Files dropped for the change summary: on a box, there (when it takes that type); on the page, XMLs to the
    old timetable while it is empty, else the new one, loading workbooks and earlier summaries to their boxes."""
    exts_of = {key: exts for key, _text, exts, _ft in CS_BOXES}
    if box in exts_of:
        fits = [p for p in paths if p.lower().endswith(exts_of[box])]
        return Placed(mode=CHANGES, files={box: SEP.join(dict.fromkeys(fits))}) if fits else Placed(warning=CS_DROP)
    out: Dict[str, str] = {}
    xmls = [p for p in paths if p.lower().endswith((".xml", ".vpt"))]
    if xmls:
        old = split_paths(boxes.get("old", ""))
        only_vpts = all(p.lower().endswith(".vpt") for p in xmls)
        old_vpts = [p for p in old if p.lower().endswith(".vpt")]
        # (a VPT dropped alone joins the old timetable's XMLs until it has a VPT of its own; XMLs go there while it
        # has none, whether or not its VPT came first)
        to_old = (not old_vpts) if only_vpts else len(old_vpts) == len(old)
        box = "old" if to_old else "new"
        keep = split_paths(boxes.get(box, ""))
        out[box] = SEP.join(dict.fromkeys(keep + xmls if only_vpts else
                                          [p for p in keep if p.lower().endswith(".vpt")] + xmls))
    for key in ("loadings", "reasons"):
        fits = [p for p in paths if p.lower().endswith(exts_of[key])]
        if fits:
            out[key] = SEP.join(fits)
    return Placed(mode=CHANGES, files=out) if out else Placed(warning=CS_DROP)


def place_checks(paths: Sequence[str], boxes: Dict[str, str], box: str = "") -> Placed:
    """Files dropped for the change check: on a box, there (when it takes that type); on the page, the change
    summary to its box, XMLs to the old timetable while it is empty, else the new one, loadings to the first empty
    loadings box."""
    exts_of = {key: exts for key, _text, exts, _ft in CC_BOXES}
    if box in exts_of:
        fits = [p for p in paths if p.lower().endswith(exts_of[box])]
        if box == "summary":
            fits = fits[:1]
        return Placed(mode=CHECK, files={box: SEP.join(dict.fromkeys(fits))}) if fits else Placed(warning=CC_DROP)
    out: Dict[str, str] = {}
    docs = [p for p in paths if p.lower().endswith(".docx")]
    if docs:
        out["summary"] = docs[0]
    xmls = [p for p in paths if p.lower().endswith(".xml")]
    if xmls:
        out["old" if not boxes.get("old", "").strip() else "new"] = SEP.join(xmls)
    loads = [p for p in paths if p.lower().endswith(".xlsx")]
    if loads:
        out["old_load" if not boxes.get("old_load", "").strip() else "new_load"] = SEP.join(loads)
    return Placed(mode=CHECK, files=out) if out else Placed(warning=CC_DROP)


def place_rsids(paths: Sequence[str], box: str = "", filled: Sequence[str] = ()) -> Placed:
    """Files dropped for the RSID check: on a box, the first it takes; elsewhere the first to the timetable's box
    (or, when that is `filled`, to the earlier timetable's) and a second to the earlier timetable's."""
    fits = [p for p in dict.fromkeys(paths) if p.lower().endswith(RS_BOXES[0][2])]
    if not fits:
        return Placed(warning=RS_DROP)
    if box in ("file", "earlier"):
        return Placed(mode=RSID, files={box: fits[0]}, warning=ONE_FILE if len(fits) > 1 else "")
    keys = ["earlier"] if "file" in filled and len(fits) == 1 else ["file", "earlier"]
    return Placed(mode=RSID, files=dict(zip(keys, fits)))


def place_crew(paths: Sequence[str], mode: str) -> Placed:
    """Files dropped for a crew task: the Attune XMLs to the crew reliefs' box. The cancellations and the late
    running report take none."""
    fits = [p for p in dict.fromkeys(paths) if p.lower().endswith(".xml")] if mode == RELIEFS else []
    if not fits:
        return Placed(warning=KR_DROP if mode == RELIEFS else KC_DROP)
    return Placed(mode=mode, files={"xml": SEP.join(fits)})


def place_work(paths: Sequence[str], box: str = "") -> Placed:
    """Files dropped for the work measure: XMLs to the timetables box, Word crew prints to the prints box (on a
    box, only the files it takes)."""
    out: Dict[str, str] = {}
    for key, _text, exts, _ft in WK_BOXES:
        if box and box != key:
            continue
        fits = [p for p in paths if p.lower().endswith(exts)]
        if fits:
            out[key] = SEP.join(dict.fromkeys(fits))
    return Placed(mode=WORK, files=out) if out else Placed(warning=WK_DROP)


def place_crewcheck(paths: Sequence[str], box: str = "") -> Placed:
    """Files dropped for the crew print check: the XML to its box and Word prints to theirs (on a box, only the files
    it takes)."""
    out: Dict[str, str] = {}
    more = False
    for key, _text, exts, _ft in CK_BOXES:
        found = [p for p in dict.fromkeys(paths) if p.lower().endswith(exts) and box in ("", key)]
        if found:
            out[key] = SEP.join(found) if key in CK_MULTI else found[0]
            more = more or key not in CK_MULTI and len(found) > 1
    return (Placed(mode=CREWCHECK, files=out, warning=ONE_FILE if more else "") if out else Placed(warning=CK_DROP))


def place_schedule(paths: Sequence[str], box: str = "") -> Placed:
    """Files dropped for the check against Network Rail's timetable: XMLs to their box and a SCHEDULE file to its own
    (on a box, only the files it takes)."""
    out: Dict[str, str] = {}
    more = False
    for key, _text, exts, _ft in NR_BOXES:
        found = [p for p in dict.fromkeys(paths) if p.lower().endswith(exts) and box in ("", key)]
        if found:
            out[key] = SEP.join(found) if key in NR_MULTI else found[0]
            more = more or key not in NR_MULTI and len(found) > 1
    return (Placed(mode=SCHED, files=out, warning=ONE_FILE if more else "") if out else Placed(warning=NR_DROP))


def place_crowding(paths: Sequence[str], box: str = "") -> Placed:
    """Files dropped for the crowding check: on a box, there (when it takes that type); on the page, XMLs to the XML
    box and loading files to the loadings box."""
    out: Dict[str, str] = {}
    for key, _text, exts, _ft in CR_BOXES:
        if box and box != key:
            continue
        fits = [p for p in paths if p.lower().endswith(exts)]
        if fits:
            out[key] = SEP.join(dict.fromkeys(fits))
    return Placed(mode=CROWDING, files=out) if out else Placed(warning=CR_DROP)


def place_robust(paths: Sequence[str], box: str = "", have_xml: bool = False) -> Placed:
    """Files dropped for the robustness check: on a box, there (when it takes that type); on the page, the first XML
    to the timetable that ran (unless it has one: then the new timetable), the next XMLs to the new timetable, and
    PDFs to the TPRs."""
    out: Dict[str, List[str]] = {"xml": [], "new": [], "tprs": []}
    for p in paths:
        low = p.lower()
        if box:
            exts = next((e for k, _t, e, _f in RB_BOXES if k == box), ())
            if low.endswith(exts):
                out[box].append(p)
        elif low.endswith(".pdf"):
            out["tprs"].append(p)
        elif low.endswith(".xml"):
            out["new" if have_xml or out["xml"] else "xml"].append(p)
    files = {k: SEP.join(dict.fromkeys(v)) for k, v in out.items() if v}
    return Placed(mode=ROBUST, files=files) if files else Placed(warning=RB_DROP)


def place_tovr(paths: Sequence[str], box: str = "") -> Placed:
    """Files dropped for the changes sheet: on a box, there (when it takes that type), else each to the box its type
    goes to (a list of trains to check only ever by dropping it on its own box: an .xlsx or .vpt is taken as the
    tracker or the plan's VPT)."""
    exts_of = {key: exts for key, _text, exts, _ft in TOVR_BOXES}
    if box in exts_of:
        fits = [p for p in paths if p.lower().endswith(exts_of[box])]
        if fits:
            return Placed(mode=TOVR, files={box: SEP.join(dict.fromkeys(fits)) if box in TOVR_MULTI else fits[0]})
    out = {}
    for key in TOVR_BY_TYPE:
        found = [p for p in paths if p.lower().endswith(exts_of[key])]
        if found:
            out[key] = found[0]
    return Placed(mode=TOVR, files=out) if out else Placed(warning=TOVR_DROP)


def operators_text(chosen: Sequence[str]) -> str:
    """The operators ticked, as kept in timetable.json ('' for all of them)."""
    from rstools.trackmap.operators import ORDER
    return "" if set(chosen) >= set(ORDER) else ", ".join(o for o in ORDER if o in chosen)


def operators_chosen(text: str) -> List[str]:
    """timetable.json's operators read back: every GTR operator when blank, or none known."""
    from rstools.trackmap.operators import ORDER
    got = [o for o in ORDER if o in [w.strip() for w in str(text or "").split(",")]]
    return got or list(ORDER)


def _older_newer(paths: Sequence[str], boxes: Dict[str, str], key: Optional[str] = None) -> Dict[str, str]:
    """Files of two versions: the older half are the originals, the newer half the updated ones; one file goes in
    the box it was dropped on (`key`), else in the empty box (the original one when both are empty, the updated
    one when both are filled)."""
    found = sorted(paths, key=os.path.getmtime)
    if len(found) >= 2:
        half = len(found) // 2
        return {"a": SEP.join(found[:half]), "b": SEP.join(found[half:])}
    if key in ("a", "b"):
        return {key: found[0]}
    empty = [k for k in ("a", "b") if not boxes.get(k, "").strip()]
    return {(empty or ["b"])[0]: found[0]}


def kept(boxes: Dict[str, str], mode: str) -> Dict[str, str]:
    """The boxes as they are once the task is switched to `mode`: a box whose files that task does not take there is
    emptied (as the window does), so a dropped file then goes in the box left empty."""
    if mode not in MODE_TEXT:
        return dict(boxes)
    return {k: (text if fits(mode, 0 if k == "a" else 1, text) else "") if k in ("a", "b") else text
            for k, text in boxes.items()}


def place_files(paths: Sequence[str], mode: str, boxes: Dict[str, str], key: Optional[str] = None) -> Placed:
    """Dropped timetables, train lists, prints or VPTs into the comparison's boxes, switching the comparison when the
    files say so (timetables are told apart by reading them: rstools.timetable.sniff)."""
    from .sniff import sniff_timetable
    if mode == "tprcheck" and paths and all(p.lower().endswith((".xml", ".pdf")) for p in paths):
        xmls = [p for p in paths if p.lower().endswith(".xml")]
        pdfs = [p for p in paths if p.lower().endswith(".pdf")]
        out = {"b": join(boxes.get("b", ""), pdfs)} if pdfs else {}
        if xmls:
            out["a"] = xmls[0]
        return Placed(mode="tprcheck", files=out, status=ONE_FILE if len(xmls) > 1 else "")
    prints = [p for p in paths if p.lower().endswith(PR)]
    vpts = [p for p in paths if p.lower().endswith(".vpt")]
    sheets = [p for p in paths if p.lower().endswith(LI)]
    if not prints and not sheets and not vpts:
        return Placed(warning=FILES_DROP)
    cur = mode if mode in MODE_TEXT else ""
    if key and cur:                 # dropped on a box that takes these files: they go there (added to its own where
        side = 0 if key == "a" else 1                   # it takes several, as every such box but a TRENT print's)
        good = [p for p in paths if p.lower().endswith(EXTS[cur][side])]
        if cur == "print_tt" and side == 0 and all(p in sheets and sniff_timetable(p) for p in good):
            good = []                                   # (a timetable dropped on the reference: it is the one to check)
        if good and len(good) == len(paths):
            if cur == "print_tt" and side == 0:
                return Placed(mode=cur, files={key: SEP.join(reference.added(split_paths(boxes.get(key, "")), good))},
                              status=ONE_FILE if len(good) > 1 and reference.is_list(good) else "")
            many = MULTI.get(cur, (False, False))[side]
            return Placed(mode=cur, files={key: join(boxes.get(key, ""), good) if many else good[0]},
                          status=ONE_FILE if not many and len(good) > 1 else "")
    if vpts:                                            # VPT exports are compared as train prints
        return Placed(mode="prints", files=_older_newer(vpts + prints, kept(boxes, "prints"), key))
    if cur in ("s4docs", "tprs") and all(p.lower().endswith(".pdf") for p in paths):
        return Placed(mode=cur, files=_older_newer(paths, boxes, key))
    kinds = {p: sniff_timetable(p) for p in sheets}
    tts = sorted((p for p in sheets if kinds[p]), key=lambda p: kinds[p] != "gtr")      # GTR first
    lists = [p for p in sheets if not kinds[p]]
    if prints and (tts or cur == "print_tt"):
        there = [] if tts else split_paths(kept(boxes, "print_tt").get("a", ""))
        out = {"a": SEP.join(reference.added(there, prints))}
        if tts:
            out["b"] = tts[0]
        return Placed(mode="print_tt", files=out)
    if prints:
        return Placed(mode="prints", files=_older_newer(prints, kept(boxes, "prints"), key))
    if tts and lists:
        return Placed(mode="print_tt", files={"a": lists[0], "b": tts[0]})
    if tts:
        if cur == "print_tt" and len(tts) == 1:
            return Placed(mode=cur, files={"b": tts[0]})
        out = {}
        gtr = [p for p in tts if kinds[p] == "gtr"]
        nr = [p for p in tts if kinds[p] == "nr"]
        if gtr:
            out["a"] = gtr[0]
        if nr:
            out["b"] = nr[0]
        return Placed(mode="timetables", files=out)
    if cur == "print_tt" and len(lists) == 1:
        return Placed(mode=cur, files={"a": lists[0]})
    if len(lists) >= 2:
        older, newer = sorted(lists[:2], key=os.path.getmtime)
        return Placed(mode="lists", files={"a": older, "b": newer})
    held = kept(boxes, "lists")
    empty = [k for k in ("a", "b") if not held.get(k, "").strip()]
    return Placed(mode="lists", files={(empty or ["b"])[0]: lists[0]})


# ------------------------------------------------------------------------------------------------------ settings
def defaults() -> Dict[str, Any]:
    return {"mode": "timetables", "a": "", "b": "", "s4_xml": "", "s4_pdf": "", "s4_vpt": "", "s4_others": "",
            "as_base": "", "as_xml": "", "as_vpt": "", "tv_report": "", "tv_vpt": "", "tv_tracker": "",
            "tv_xml": "", "tv_trains": "", "tv_previous": "", "tv_merge": False, "tv_other": "", "tv_ops": "",
            "tv_opcol": False,
            "fmt": "xlsx",
            "output_dir": "", "output_name": "",
            "last_dir": "", "passenger_only": False, "highlight_pdfs": False, "tpr_stations": False,
            "dl_by": "xml", "dl_xml": "",
            **{k: "" for k in (*DL_KEYS, *DL_STATION_KEYS)}, **{k: False for k in DL_FLAGS},
            "dl_days": "01234", "dl_source": "both", "dl_ops": "", **{f"cs_{k}": "" for k, *_r in CS_BOXES},
            "cs_real": True, "cs_crew": False, "cs_put_away": False, **CS_VIEW_KEYS,
            **{f"cc_{k}": "" for k, *_r in CC_BOXES},
            **{k: "" for k in CC_DATES},
            "cc_days": "01234", "cc_source": "both", **{f"cr_{k}": "" for k, *_r in CR_BOXES},
            **{k: "" for k in CR_DATES}, "cr_days": "01234", "cr_source": "live",
            **{f"rb_{k}": "" for k, *_r in RB_BOXES}, **{k: "" for k in RB_DATES}, "rb_days": "01234",
            "rb_source": "live", "rb_check": "turnarounds", **{f"wk_{k}": "" for k, *_r in WK_BOXES},
            **{k: "" for k in WK_TEXTS}, "wk_rework": False,
            **{f"rs_{k}": "" for k, *_r in RS_BOXES}, "rs_fill": False,
            **{f"kr_{k}": "" for k, *_r in KR_BOXES}, "kr_days": "01234", "kr_least": KR_LEAST[2], "kr_ops": "",
            **{k: "" for k in KC_DATES}, "kc_days": "0123456",
            **{f"ck_{k}": "" for k, *_r in CK_BOXES},
            **{f"nr_{k}": "" for k, *_r in NR_BOXES}, "nr_day": "", "nr_stp": False,
            **{k: "" for k in LR_DATES}, "lr_days": "0123456"}


FILE_KEYS = ("a", "b", "s4_xml", "s4_pdf", "s4_vpt", "s4_others", "as_base", "as_xml", "as_vpt", "tv_report",
             "tv_vpt", "tv_xml", "tv_trains", "tv_previous", "tv_tracker", "dl_xml") + tuple(
    f"cs_{k}" for k, *_r in CS_BOXES) + tuple(f"cc_{k}" for k, *_r in CC_BOXES) + tuple(
    f"cr_{k}" for k, *_r in CR_BOXES) + tuple(f"rb_{k}" for k, *_r in RB_BOXES) + tuple(
    f"wk_{k}" for k, *_r in WK_BOXES) + tuple(
    f"rs_{k}" for k, *_r in RS_BOXES) + tuple(f"kr_{k}" for k, *_r in KR_BOXES) + tuple(
    f"ck_{k}" for k, *_r in CK_BOXES) + tuple(f"nr_{k}" for k, *_r in NR_BOXES)


def from_settings(s: Any) -> Dict[str, Any]:
    """timetable.json read back: what is missing or not valid keeps the default."""
    out = defaults()
    if not isinstance(s, dict):
        return out
    s = _from_running(s)
    if task_now("timing", s.get("mode")) in MODES_ALL:
        out["mode"] = task_now("timing", s["mode"])
    if s.get("fmt") in dict(FORMATS):
        out["fmt"] = s["fmt"]
    for key in ("output_dir", "last_dir"):
        if isinstance(s.get(key), str):
            out[key] = s[key]
    for key in ("passenger_only", "highlight_pdfs", "tpr_stations", "tv_merge", "tv_opcol"):
        if isinstance(s.get(key), bool):
            out[key] = s[key]
    if isinstance(s.get("tv_ops"), str):
        out["tv_ops"] = operators_text(operators_chosen(s["tv_ops"]))
    _running_from(s, out)
    return out


_RUNNING_KEYS = {"rn_from": "dl_from", "rn_to": "dl_to", "rn_t1": "dl_t1", "rn_t2": "dl_t2", "rn_tocs": "dl_tocs"}
_RUNNING_DAYS = {"WEEKDAY": "01234", "SATURDAY": "5", "SUNDAY": "6"}


def _from_running(s: Dict[str, Any]) -> Dict[str, Any]:
    """Settings from before 5.0.49, when Check running against the plan was a task of its own: its stations, times
    and operators as the delay check's. Where it was the task saved, or the delay check had not been filled in, the
    delay check opens on the two stations with its dates and days, and the dwells it always gave."""
    if s.get("mode") != "running" and "rn_from" not in s:
        return s
    out = {**{new: s.get(old, "") for old, new in _RUNNING_KEYS.items()}, **s}
    if s.get("mode") == "running" or s.get("rn_from") and not (s.get("dl_trains") or s.get("dl_xml")):
        out.update(dl_by="stations", dl_dwells=True, dl_d1=s.get("rn_d1", ""), dl_d2=s.get("rn_d2", ""),
                   dl_days=_RUNNING_DAYS.get(str(s.get("rn_days")), "01234"))
    return out


def by_stations(state: Dict[str, Any]) -> bool:
    """The delay check looks at every train between two stations, with no XML."""
    return state.get("dl_by") == "stations"


def delay_source(state: Dict[str, Any]) -> str:
    """Where the delay check reads real running from: HSP alone between two stations."""
    return "hsp" if by_stations(state) else str(state.get("dl_source") or "both")


def _running_from(s: Dict[str, Any], out: Dict[str, Any]) -> None:
    if s.get("dl_by") in dict(DL_BY):
        out["dl_by"] = s["dl_by"]
    for key in (*DL_KEYS, *DL_STATION_KEYS):
        if isinstance(s.get(key), str):
            out[key] = s[key]
    for key in DL_FLAGS:
        if isinstance(s.get(key), bool):
            out[key] = s[key]
    days = s.get("dl_days")
    if isinstance(days, str) and days and set(days) <= set(dict(DL_DAYS)):
        out["dl_days"] = "".join(sorted(set(days)))
    if s.get("dl_source") in dict(DL_SOURCES):
        out["dl_source"] = s["dl_source"]
    if isinstance(s.get("dl_ops"), str):
        out["dl_ops"] = ",".join(delay_operators(s["dl_ops"]))
    for key in ("cs_real", "cs_crew", "cs_put_away", "cs_pax", "cs_major"):
        if isinstance(s.get(key), bool):
            out[key] = s[key]
    if s.get("cs_layout") in dict(CS_LAYOUTS):
        out["cs_layout"] = s["cs_layout"]
    if s.get("cs_order") in dict(CS_ORDERS):
        out["cs_order"] = s["cs_order"]
    if isinstance(s.get("cs_groups"), str):
        out["cs_groups"] = s["cs_groups"]
    for key in CC_DATES:
        if isinstance(s.get(key), str):
            out[key] = s[key]
    days = s.get("cc_days")
    if isinstance(days, str) and days and set(days) <= set(dict(DL_DAYS)):
        out["cc_days"] = "".join(sorted(set(days)))
    if s.get("cc_source") in dict(DL_SOURCES):
        out["cc_source"] = s["cc_source"]
    for key in CR_DATES:
        if isinstance(s.get(key), str):
            out[key] = s[key]
    days = s.get("cr_days")
    if isinstance(days, str) and days and set(days) <= set(dict(DL_DAYS)):
        out["cr_days"] = "".join(sorted(set(days)))
    if s.get("cr_source") in dict(CR_SOURCES):
        out["cr_source"] = s["cr_source"]
    for key in RB_DATES:
        if isinstance(s.get(key), str):
            out[key] = s[key]
    days = s.get("rb_days")
    if isinstance(days, str) and days and set(days) <= set(dict(DL_DAYS)):
        out["rb_days"] = "".join(sorted(set(days)))
    if s.get("rb_source") in dict(RB_SOURCES):
        out["rb_source"] = s["rb_source"]
    if s.get("rb_check") in dict(RB_CHECKS):
        out["rb_check"] = s["rb_check"]
    for key in (*WK_TEXTS, *KC_DATES, *LR_DATES, "nr_day"):
        if isinstance(s.get(key), str):
            out[key] = s[key]
    for key in ("nr_stp", "wk_rework", "rs_fill"):
        if isinstance(s.get(key), bool):
            out[key] = s[key]
    for key in ("kr_days", "kc_days", "lr_days"):
        days = s.get(key)
        if isinstance(days, str) and days and set(days) <= set(dict(DL_DAYS)):
            out[key] = "".join(sorted(set(days)))
    if isinstance(s.get("kr_ops"), str):
        out["kr_ops"] = ",".join(delay_operators(s["kr_ops"]))
    least = s.get("kr_least")
    if isinstance(least, int) and not isinstance(least, bool) and KR_LEAST[0] <= least <= KR_LEAST[1]:
        out["kr_least"] = least


def saved_choices() -> Dict[str, Any]:
    """timetable.json as kept (the defaults when there is none or it cannot be read)."""
    from rstools.fsutil import read_json
    try:
        return from_settings(read_json(settings_path(), "SETTINGS_MAX_BYTES"))
    except (OSError, ValueError, TypeError, AttributeError):
        return defaults()


def from_saved(s: Any, base: Dict[str, Any]) -> Dict[str, Any]:
    """A saved setting loaded: its files, folder and name replace the tab's (blank where it has none)."""
    out = dict(base)
    if not isinstance(s, dict):
        return out
    s = _from_running(s)
    if task_now("timing", s.get("mode")) in MODES_ALL:
        out["mode"] = task_now("timing", s["mode"])
    for key in FILE_KEYS + ("output_dir", "output_name"):
        out[key] = s.get(key, "") if isinstance(s.get(key), str) else ""
    if s.get("fmt") in dict(FORMATS):
        out["fmt"] = s["fmt"]
    out["passenger_only"] = s.get("passenger_only") is True
    out["highlight_pdfs"] = s.get("highlight_pdfs") is True
    out["tpr_stations"] = s.get("tpr_stations") is True
    out["tv_merge"] = s.get("tv_merge") is True
    out["tv_opcol"] = s.get("tv_opcol") is True
    out["tv_other"] = s.get("tv_other", "") if isinstance(s.get("tv_other"), str) else ""
    out["tv_ops"] = operators_text(operators_chosen(s.get("tv_ops", ""))) if isinstance(s.get("tv_ops"), str) else ""
    _running_from(s, out)
    return out


def settings_of(state: Dict[str, Any]) -> Dict[str, Any]:
    """What timetable.json keeps."""
    return {"mode": state["mode"], "fmt": state["fmt"], "output_dir": state["output_dir"].strip(),
            "last_dir": state["last_dir"], "passenger_only": state["passenger_only"],
            "highlight_pdfs": state["highlight_pdfs"], "tpr_stations": bool(state.get("tpr_stations")),
            "tv_merge": state["tv_merge"], "tv_ops": state["tv_ops"],
            "tv_opcol": state["tv_opcol"], **_delay_settings(state), "cs_real": bool(state.get("cs_real", True)),
            "cs_crew": bool(state.get("cs_crew", False)),
            "cs_put_away": bool(state.get("cs_put_away", False)),
            **{k: state.get(k, v) for k, v in CS_VIEW_KEYS.items()}, **_check_settings(state)}


def saved_state(state: Dict[str, Any]) -> Dict[str, Any]:
    """A saved setting (Saved settings > Save)."""
    return {"mode": state["mode"], **{k: state[k] for k in FILE_KEYS}, "fmt": state["fmt"],
            "output_dir": state["output_dir"], "output_name": state["output_name"],
            "passenger_only": state["passenger_only"], "highlight_pdfs": state["highlight_pdfs"],
            "tpr_stations": bool(state.get("tpr_stations")),
            "tv_merge": state["tv_merge"], "tv_other": state["tv_other"], "tv_ops": state["tv_ops"],
            "tv_opcol": state["tv_opcol"], **_delay_settings(state), "cs_real": bool(state.get("cs_real", True)),
            "cs_crew": bool(state.get("cs_crew", False)),
            "cs_put_away": bool(state.get("cs_put_away", False)),
            **{k: state.get(k, v) for k, v in CS_VIEW_KEYS.items()}, **_check_settings(state)}


def _delay_settings(state: Dict[str, Any]) -> Dict[str, Any]:
    return {"dl_by": state.get("dl_by", "xml"),
            **{k: str(state.get(k, "")).strip() for k in (*DL_KEYS, *DL_STATION_KEYS)},
            **{k: bool(state.get(k)) for k in DL_FLAGS},
            "dl_days": state.get("dl_days", "01234"), "dl_source": state.get("dl_source", "both"),
            "dl_ops": ",".join(delay_operators(state.get("dl_ops", "")))}


def _check_settings(state: Dict[str, Any]) -> Dict[str, Any]:
    return {**{k: str(state.get(k, "") or "").strip() for k in CC_DATES},
            "cc_days": state.get("cc_days", "01234"), "cc_source": state.get("cc_source", "both"),
            **{k: str(state.get(k, "") or "").strip() for k in CR_DATES},
            "cr_days": state.get("cr_days", "01234"), "cr_source": state.get("cr_source", "live"),
            **{k: str(state.get(k, "") or "").strip() for k in RB_DATES},
            "rb_days": state.get("rb_days", "01234"), "rb_source": state.get("rb_source", "live"),
            "rb_check": state.get("rb_check", "turnarounds"),
            **{k: str(state.get(k, "") or "").strip() for k in (*WK_TEXTS, *KC_DATES, *LR_DATES, "nr_day")},
            "nr_stp": bool(state.get("nr_stp")), "wk_rework": bool(state.get("wk_rework")),
            "rs_fill": bool(state.get("rs_fill")),
            "kr_days": state.get("kr_days", "01234"), "kr_least": state.get("kr_least", KR_LEAST[2]),
            "kr_ops": ",".join(delay_operators(state.get("kr_ops", ""))), "kc_days": state.get("kc_days", "0123456"),
            "lr_days": state.get("lr_days", "0123456")}


def delay_operators(text: Any) -> List[str]:
    """The delay check's operators (SNGX, TLGN, Other: rstools.statspack.model.OPERATORS) from their saved text,
    in that order; unknown ones left out."""
    from rstools.statspack.model import OPERATORS
    got = {o.strip().upper() for o in str(text or "").split(",")}
    return [o for o in OPERATORS if o.upper() in got]


def files_in_state(s: Dict[str, Any]) -> List[str]:
    if s.get("mode") == S4:
        return (split_paths(s.get("s4_xml", "")) + split_paths(s.get("s4_pdf", ""))
                + split_paths(s.get("s4_vpt", "")) + split_paths(s.get("s4_others", "")))
    if s.get("mode") == ASSOC:
        return [p for key, *_r in ASSOC_BOXES for p in split_paths(s.get(f"as_{key}", ""))]
    if s.get("mode") == TOVR:
        return [p for key, *_r in TOVR_BOXES for p in split_paths(s.get(f"tv_{key}", ""))]
    if task_now("timing", s.get("mode")) == DELAYS:
        return [] if by_stations(_from_running(s)) else split_paths(s.get("dl_xml", ""))
    if s.get("mode") == CHANGES:
        return [p for key, *_r in CS_BOXES for p in split_paths(s.get(f"cs_{key}", ""))]
    if s.get("mode") == CHECK:
        return [p for key, *_r in CC_BOXES for p in split_paths(s.get(f"cc_{key}", ""))]
    if s.get("mode") == CROWDING:
        return [p for key, *_r in CR_BOXES for p in split_paths(s.get(f"cr_{key}", ""))]
    if s.get("mode") == ROBUST:
        return [p for key, *_r in RB_BOXES for p in split_paths(s.get(f"rb_{key}", ""))]
    if s.get("mode") == WORK:
        return [p for key, *_r in WK_BOXES for p in split_paths(s.get(f"wk_{key}", ""))]
    if s.get("mode") == RSID:
        return [p for key, *_r in RS_BOXES for p in split_paths(s.get(f"rs_{key}", ""))]
    if s.get("mode") == RELIEFS:
        return [p for key, *_r in KR_BOXES for p in split_paths(s.get(f"kr_{key}", ""))]
    if s.get("mode") == CREWCHECK:
        return [p for key, *_r in CK_BOXES for p in split_paths(s.get(f"ck_{key}", ""))]
    if s.get("mode") == SCHED:
        return [p for key, *_r in NR_BOXES for p in split_paths(s.get(f"nr_{key}", ""))]
    if s.get("mode") in (CANCELS, LATE):
        return []
    return split_paths(s.get("a", "")) + split_paths(s.get("b", ""))


def saved_others(s: Any) -> List[str]:
    """The other operators' files a saved setting holds, for the shared list (opts.other_files). A saved setting
    without any leaves the shared list as it is: it is every tool's, not only this setting's."""
    text = s.get("s4_others") if isinstance(s, dict) else None
    return unique(split_paths(text)) if isinstance(text, str) else []


def cleared(state: Dict[str, Any]) -> Dict[str, Any]:
    """Settings > Clear remembered inputs: every file box, typed box and date, the folder and the name emptied;
    options kept."""
    typed = (*DL_KEYS, *DL_STATION_KEYS, *CC_DATES, *CR_DATES, *RB_DATES, *KC_DATES, *LR_DATES, "wk_periods",
             "wk_cutoffs", "nr_day", "cs_groups")
    return {**state, **{k: "" for k in (*FILE_KEYS, *typed)}, "output_dir": "", "output_name": "", "last_dir": ""}


# ------------------------------------------------------------------------------------------------------ checks
def check_compare(mode: str, a: str, b: str) -> str:
    """What stops a comparison ('' when it can run)."""
    sides = {"a": split_paths(a), "b": split_paths(b)}
    for side, (key, label) in enumerate(zip(("a", "b"), SIDES[mode])):
        what = file_label(label)
        if not sides[key]:
            return f"Choose the {what}."
        if not MULTI.get(mode, (False, False))[side] and len(sides[key]) > 1:
            return f"Choose one file for the {what}."
        for p in sides[key]:
            if not os.path.isfile(p):
                return no_file(p)
            if not p.lower().endswith(EXTS[mode][side]):
                return f"The {what} should be a {' / '.join(EXTS[mode][side])} file:\n{p}"
    if mode == "print_tt" and reference.problem(sides["a"]):
        return reference.ONE_KIND
    if len(unique(sides["a"] + sides["b"])) < len(unique(sides["a"])) + len(unique(sides["b"])):
        return "The same file is chosen in both boxes. Choose two different files."
    return ""


def station_choices() -> List[str]:
    """Every station with a three-letter code, as the delay check's station boxes offer them ('Brighton (BTN)'),
    by name: the built-in CRS list (rstools.statspack.loadings) named from the station places (rstools.network.
    stations). Reads files: off the window's thread. [] when they cannot be read."""
    from rstools.network import stations
    from rstools.statspack.loadings import crs_table
    try:
        table, places = crs_table(), stations.load()
    except (OSError, ValueError):
        return []
    names = {}
    for crs, tips in table.items():
        name = next((places[t][0] for t in tips if t in places), "")
        if name:
            names[crs] = name
    return sorted((f"{name} ({crs})" for crs, name in names.items()), key=str.lower)


def crs_of(text: str) -> str:
    """A station box's code: 'Brighton (BTN)' or 'btn' -> 'BTN' (other text as typed, in capitals)."""
    import re
    text = (text or "").strip()
    m = re.search(r"\(([A-Za-z]{3})\)\s*$", text)
    return (m.group(1) if m else text).upper()


def _stations(state: Dict[str, Any]):
    """The delay check's two stations, times and operators (rstools.livefeed.delays.Stations). ValueError in plain
    words when a time cannot be read (check_delays says what else is wrong)."""
    import re
    from rstools.livefeed.delays import Stations
    get = {k: str(state.get(k, "") or "").strip() for k in DL_STATION_KEYS}
    times = []
    for key, what in (("dl_t1", "first"), ("dl_t2", "last")):
        t = get[key].replace(":", "").replace(".", "")
        if not re.fullmatch(r"\d{4}", t):
            raise ValueError(f"'{get[key]}' is not a time: type it as HH:MM, e.g. 07:00." if t else
                             f"Type the {what} departure time, e.g. 07:00.")
        times.append(t)
    return Stations(crs_of(get["dl_from"]), crs_of(get["dl_to"]), times[0], times[1],
                    tuple(t.strip().upper() for t in re.split(r"[,; ]+", get["dl_tocs"]) if t.strip()))


def _check_stations(state: Dict[str, Any], has_key: bool) -> str:
    """What stops the delay check between two stations ('' when it can run)."""
    import re
    from rstools.livefeed.delays import check_query
    if not has_key:
        return ("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys. Subscribe to Historical "
                "Service Performance (HSP) at raildata.org.uk first, then copy the Consumer key from its API access "
                "page.")
    try:
        q = delays_query(state)
    except ValueError as exc:
        return str(exc)
    for code, what in ((q.stations.frm, "first"), (q.stations.to, "second")):
        if not re.fullmatch(r"[A-Z]{3}", code):
            return f"Pick the {what} station from the list, or type its three-letter code, e.g. BTN."
    if any(not re.fullmatch(r"[A-Z0-9]{2}", t) for t in q.stations.tocs):
        return "Type the operators as Darwin's two-letter codes, e.g. GX, SN (or leave the box blank for all)."
    return check_query(q)


def delays_query(state: Dict[str, Any]):
    """The delay check's query from its boxes (rstools.livefeed.delays.Query). ValueError in plain words when a
    date cannot be read."""
    from rstools.livefeed.delays import Query
    from rstools.statspack.period import PeriodError, parse_date
    get = {k: str(state.get(k, "") or "").strip() for k in DL_KEYS}
    stations = _stations(state) if by_stations(state) else None
    try:
        d1, d2 = parse_date(get["dl_d1"], "first date"), parse_date(get["dl_d2"], "last date")
        compare = ((parse_date(get["dl_c1"], "second range's first date"),
                    parse_date(get["dl_c2"], "second range's last date"))
                   if state.get("dl_compare") and not stations else None)
    except PeriodError as exc:
        raise ValueError(str(exc)) from None
    days = tuple(sorted(int(d) for d in set(str(state.get("dl_days") or "")) if d in dict(DL_DAYS)))
    return Query(str(state.get("dl_xml", "") or "").strip().strip('"'), get["dl_trains"], d1, d2, days,
                 delay_source(state), bool(state.get("dl_daily")), bool(state.get("dl_sections")),
                 compare, () if stations else tuple(delay_operators(state.get("dl_ops", ""))),
                 bool(state.get("dl_dwells")), bool(state.get("dl_runs")), stations,
                 bool(state.get("dl_plats")) and not stations and delay_source(state) != "hsp")


def check_delays(state: Dict[str, Any], has_key: bool) -> str:
    """What stops the delay check ('' when it can run)."""
    from rstools.livefeed.delays import DelayError, check_query, parse_picks
    if by_stations(state):
        return _check_stations(state, has_key)
    xml = str(state.get("dl_xml", "") or "").strip().strip('"')
    if not xml:
        return "Choose the Attune XML of the timetable that ran."
    if not os.path.isfile(xml):
        return no_file(xml)
    if not xml.lower().endswith(".xml"):
        return f"The Attune XML should be a .xml file:\n{xml}"
    try:
        q = delays_query(state)
        parse_picks(q.picks, [g.name for g in _corridors()])
    except (ValueError, DelayError) as exc:
        return str(exc)
    if q.source != "live" and not has_key:
        return ("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys, or choose Live records "
                "only.")
    return check_query(q)


def _corridors() -> list:
    from rstools.statspack.choices import corridor_list
    return corridor_list()


def check_section4(xml: str, pdfs: Sequence[str], vpt: str, others: Sequence[str]) -> str:
    from rstools import rules
    if not xml:
        return "Choose the Attune XML."
    if not pdfs and not rules.active_set_info():
        return ("Choose the Section 4 PDFs, or add a Section 4 rule set in Settings > Section 4 rules.\n\n"
                f"The latest rules can be downloaded from Network Rail:\n{rules.RULES_URL}")
    for p in [xml, *pdfs]:
        if not os.path.isfile(p):
            return no_file(p)
    if not xml.lower().endswith(".xml"):
        return f"The Attune XML should be a .xml file:\n{xml}"
    bad = [p for p in pdfs if not p.lower().endswith(".pdf")]
    if bad:
        return f"The Section 4 files should be PDFs:\n{bad[0]}"
    for p in ([vpt] if vpt else []) + list(others):
        if not os.path.isfile(p):
            return no_file(p)
        if p == vpt and not p.lower().endswith(".vpt"):
            return f"The VPT should be a .vpt file:\n{p}"
        if p != vpt and not p.lower().endswith(OTHERS_EXTS):
            return ("Other operators' files should be VPTs (.vpt), Attune XMLs (.xml), F3 prints (.pdf / .docx) or "
                    f"CIF files (.cif):\n{p}")
    return ""


def check_associations(files: Dict[str, str]) -> str:
    for key, text, exts, _ft in ASSOC_BOXES:
        p = files.get(key, "")
        what = file_label(text)
        if not p:
            return f"Choose the {what}."
        if not os.path.isfile(p):
            return no_file(p)
        if not p.lower().endswith(exts):
            return f"The {what} should be a {' / '.join(exts)} file:\n{p}"
    return ""


def check_tovr(files: Dict[str, str], operator_column: bool = False) -> str:
    for key, text, exts, _ft in TOVR_BOXES:
        what = file_label(text)
        paths = split_paths(files.get(key, "")) if key in TOVR_MULTI else [files.get(key, "")]
        for p in paths:
            if not p:
                if key in TOVR_OPTIONAL:
                    continue
                return f"Choose the {what}."
            if not os.path.isfile(p):
                return no_file(p)
            if not p.lower().endswith(exts):
                return f"The {what} should be a {' / '.join(exts)} file:\n{p}"
    if operator_column and not files.get("xml"):
        return "The Operator column needs the plan's Attune XML: choose it, or untick Add an Operator column."
    return ""


def changes_inputs(state: Dict[str, Any]) -> Dict[str, List[str]]:
    """Each box's files (several to a box), in the order given."""
    return {key: unique(split_paths(str(state.get(f"cs_{key}", "") or ""))) for key, *_r in CS_BOXES}


def check_changes(files: Dict[str, List[str]]) -> str:
    """What stops the change summary ('' when it can run)."""
    for key, text, exts, _ft in CS_BOXES:
        what = file_label(text)
        if key in ("old", "new") and not files.get(key):
            return f"Choose the {what}."
        for p in files.get(key, []):
            if not os.path.isfile(p):
                return no_file(p)
            if not p.lower().endswith(exts):
                return f"The {what} should be {' / '.join(exts)} files:\n{p}"
    for old, new, what in CS_PAIRS:
        if bool(files.get(old)) != bool(files.get(new)):
            return f"Give the {what} of both timetables, or of neither."
    vpts = {k: [p for p in files[k] if p.lower().endswith(".vpt")] for k in ("old", "new")}
    for key in ("old", "new"):
        if len(vpts[key]) == len(files[key]):
            return f"Choose the {file_label(dict((k, t) for k, t, *_r in CS_BOXES)[key])}: its Attune XML as well."
    if bool(vpts["old"]) != bool(vpts["new"]):
        return "Give the VPT of both timetables, or of neither."
    return _same_sides(files)


def _same_sides(files: Dict[str, List[str]]) -> str:
    """The same file given for the old and the new timetable ('' when each has its own)."""
    if given_twice([*files["old"], *files["new"]]):
        return "The same XML is in both timetables. Choose the earlier timetable's XML and the new one's."
    return ""


def check_inputs(state: Dict[str, Any]) -> Dict[str, List[str]]:
    """The change check's files, by box."""
    return {key: unique(split_paths(str(state.get(f"cc_{key}", "") or ""))) for key, *_r in CC_BOXES}


def check_dates(state: Dict[str, Any], today: Optional[_dt.date] = None) -> Dict[str, str]:
    """The change check's four dates to show, as dd/mm/yyyy: those kept; when none are (or all four are one day, as
    the boxes once started, which no check can use) the 12 weeks up to the last timetable change with a day run
    since, and from that change to yesterday (12 weeks at most)."""
    from rstools.rules import change_dates
    kept = {k: str(state.get(k, "") or "").strip() for k in CC_DATES}
    if len(set(kept.values())) > 1:
        return kept
    last = (today or _dt.date.today()) - _dt.timedelta(days=1)
    change = max(d for year in (last.year - 1, last.year) for d in change_dates(year) if d <= last)
    weeks = _dt.timedelta(weeks=12)
    day = _dt.timedelta(days=1)
    dates = (change - weeks, change - day, change, min(last, change + weeks - day))
    return {k: f"{d:%d/%m/%Y}" for k, d in zip(CC_DATES, dates)}


def check_periods(state: Dict[str, Any]):
    """The change check's dates and days (rstools.changecheck.Periods). ValueError in plain words when a date cannot
    be read."""
    from rstools.changecheck import Periods
    from rstools.statspack.period import PeriodError, parse_date
    get = {k: str(state.get(k, "") or "").strip() for k in CC_DATES}
    try:
        before = (parse_date(get["cc_b1"], "first date before the change"),
                  parse_date(get["cc_b2"], "last date before the change"))
        after = (parse_date(get["cc_a1"], "first date after the change"),
                 parse_date(get["cc_a2"], "last date after the change"))
    except PeriodError as exc:
        raise ValueError(str(exc)) from None
    days = tuple(sorted(int(d) for d in set(str(state.get("cc_days") or "")) if d in dict(DL_DAYS)))
    return Periods(before, after, days)


def check_check(state: Dict[str, Any], has_key: bool) -> str:
    """What stops the change check ('' when it can run)."""
    from rstools.changecheck import check_periods as dates_problem
    files = check_inputs(state)
    for key, text, exts, _ft in CC_BOXES:
        what = file_label(text)
        if key in ("summary", "old", "new") and not files.get(key):
            return f"Choose the {what}."
        for p in files.get(key, []):
            if not os.path.isfile(p):
                return no_file(p)
            if not p.lower().endswith(exts):
                return f"The {what} should be {' / '.join(exts)} files:\n{p}"
    if len(files["summary"]) > 1:
        return "Choose one change summary."
    same = _same_sides(files)
    if same:
        return same
    try:
        periods = check_periods(state)
    except ValueError as exc:
        return str(exc)
    if (state.get("cc_source") or "both") != "live" and not has_key:
        return ("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys, or choose Live records "
                "only.")
    return dates_problem(periods)


def crowding_inputs(state: Dict[str, Any]) -> Dict[str, List[str]]:
    """The crowding check's files, by box."""
    return {key: unique(split_paths(str(state.get(f"cr_{key}", "") or ""))) for key, *_r in CR_BOXES}


def crowding_query(state: Dict[str, Any]):
    """The crowding check's question (rstools.crowding.Query) from Timing Tools' state: the XMLs, the loading files,
    the days, where real running comes from and its dates (both blank: the loadings' own). ValueError in plain words
    when a date cannot be read, only one is given or they are the wrong way round."""
    from rstools.crowding import SOURCES, Query
    from rstools.statspack.period import PeriodError, parse_date
    files = crowding_inputs(state)
    first, last = (str(state.get(k, "") or "").strip() for k in CR_DATES)
    dates = None
    if first or last:
        try:
            dates = (parse_date(first, "first running date"), parse_date(last, "last running date"))
        except PeriodError as exc:
            raise ValueError(str(exc)) from None
        if dates[0] > dates[1]:
            raise ValueError(RUNNING_WRONG_WAY)
    days = tuple(sorted(int(d) for d in set(str(state.get("cr_days") or "")) if d in dict(DL_DAYS)))
    source = str(state.get("cr_source") or "live")
    return Query(tuple(files["xml"]), tuple(files["loads"]), days, source if source in SOURCES else "live", dates,
                 tprs=tuple(files["tprs"]))


def check_crowding(state: Dict[str, Any], has_key: bool = True) -> str:
    """What stops the crowding check ('' when it can run)."""
    from rstools.crowding import check_query
    files = crowding_inputs(state)
    for key, text, exts, _ft in CR_BOXES:
        what = file_label(text)
        if not files.get(key) and key not in CR_OPTIONAL:
            return f"Choose the {what}."
        for p in files[key]:
            if not os.path.isfile(p):
                return no_file(p)
            if not p.lower().endswith(exts):
                return f"The {what} should be {' / '.join(exts)} files:\n{p}"
    try:
        q = crowding_query(state)
    except ValueError as exc:
        return str(exc)
    if q.source in ("hsp", "both") and not has_key:
        return ("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys, or choose Live records "
                "only.")
    return check_query(q)


def robust_inputs(state: Dict[str, Any]) -> Dict[str, List[str]]:
    """The robustness check's files, by box."""
    return {key: unique(split_paths(str(state.get(f"rb_{key}", "") or ""))) for key, *_r in RB_BOXES}


def robust_query(state: Dict[str, Any]):
    """The robustness check's question (rstools.robust.Query) from Timing Tools' state. ValueError in plain words
    when a date cannot be read, only one is given or they are the wrong way round."""
    from rstools.robust import CHECKS, SOURCES, Query
    from rstools.statspack.period import PeriodError, parse_date
    files = robust_inputs(state)
    first, last = (str(state.get(k, "") or "").strip() for k in RB_DATES)
    dates = None
    if first or last:
        try:
            dates = (parse_date(first, "first running date"), parse_date(last, "last running date"))
        except PeriodError as exc:
            raise ValueError(str(exc)) from None
        if dates[0] > dates[1]:
            raise ValueError(RUNNING_WRONG_WAY)
    days = tuple(sorted(int(d) for d in set(str(state.get("rb_days") or "")) if d in dict(DL_DAYS)))
    source = str(state.get("rb_source") or "live")
    check = str(state.get("rb_check") or "turnarounds")
    return Query(tuple(files["xml"]), check if check in CHECKS else "turnarounds", tuple(files["new"]), days,
                 source if source in SOURCES else "live", dates, tprs=tuple(files["tprs"]))


def check_robust(state: Dict[str, Any], has_key: bool = True) -> str:
    """What stops the robustness check ('' when it can run)."""
    from rstools.robust import check_query
    files = robust_inputs(state)
    for key, text, exts, _ft in RB_BOXES:
        what = file_label(text)
        if not files.get(key) and key not in RB_OPTIONAL:
            return f"Choose the {what}."
        for p in files[key]:
            if not os.path.isfile(p):
                return no_file(p)
            if not p.lower().endswith(exts):
                return f"The {what} should be {' / '.join(exts)} files:\n{p}"
    try:
        q = robust_query(state)
    except ValueError as exc:
        return str(exc)
    problem = check_query(q)
    if problem:
        return problem
    if q.source in ("hsp", "both") and not has_key:
        return ("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys, or choose Live records "
                "only.")
    return ""


def places_query(state: Dict[str, Any]):
    """The trains at locations' question (rstools.placelist.Query) from its choices (cwn_compare.stock_state.
    places_state: Stock Tools' task since 5.0.8, read with the pl_ keys it had on Timing Tools). ValueError in plain
    words when a date cannot be read."""
    from rstools.placelist import Query
    from rstools.statspack.period import PeriodError, parse_date
    files = {key: unique(split_paths(str(state.get(f"pl_{key}", "") or ""))) for key, *_r in PL_BOXES}
    get = {k: str(state.get(k, "") or "").strip() for k in PL_TEXTS}
    try:
        d1 = parse_date(get["pl_d1"], "first date")
        d2 = parse_date(get["pl_d2"], "last date") if get["pl_d2"] else d1
        on = parse_date(get["pl_cdate"], "date to compare with") if get["pl_cdate"] else None
    except PeriodError as exc:
        raise ValueError(str(exc)) from None
    days = tuple(sorted(int(d) for d in set(str(state.get("pl_days") or "")) if d in dict(DL_DAYS)))
    shown = tuple(k for k, _t in PL_SHOW if k in str(state.get("pl_show") or "").split(","))
    real = str(state.get("pl_real") or "none")
    return Query(tuple(files["files"]), tuple(p.strip() for p in get["pl_places"].split(";") if p.strip()), d1, d2,
                 days, shown, tuple(delay_operators(state.get("pl_ops", ""))), tuple(files["compare"]), on,
                 "" if real == "none" else real)


def places_problem(state: Dict[str, Any], has_key: bool = True) -> Tuple[str, str]:
    """(what stops the trains at locations, the choice it is about: files, compare, places, d1, days, show or real),
    or ('', '')."""
    from rstools.placelist import check_query
    for key, text, exts, _ft in PL_BOXES:
        what = file_label(text)
        paths = unique(split_paths(str(state.get(f"pl_{key}", "") or "")))
        if not paths and key not in PL_OPTIONAL:
            return "Choose the timetable's files: its Attune XML, with any STP XMLs.", key
        for p in paths:
            if not os.path.isfile(p):
                return no_file(p), key
            if not p.lower().endswith(exts):
                return f"The {what} should be {' / '.join(exts)} files:\n{p}", key
    if not str(state.get("pl_d1", "") or "").strip():
        return "Type the date to list (and a last date for a range).", "d1"
    try:
        q = places_query(state)
    except ValueError as exc:
        return str(exc), "d1"
    if not q.weekdays:
        return "Choose at least one day of the week.", "days"
    problem = check_query(q)
    if problem:
        where = ("places" if "location" in problem else "show" if problem.startswith("Tick") else
                 "real" if "real dwells" in problem else
                 "files" if "files" in problem else "d1")
        return problem, where
    if q.real in ("hsp", "both") and not has_key:
        return ("Add your Rail Data Marketplace key for HSP in Settings > Accounts and keys, or choose Live records "
                "only."), "real"
    return "", ""


def work_inputs(state: Dict[str, Any]) -> Dict[str, List[str]]:
    """The work measure's files, by box."""
    return {key: unique(split_paths(str(state.get(f"wk_{key}", "") or ""))) for key, *_r in WK_BOXES}


def check_work(state: Dict[str, Any]) -> str:
    """What stops the work measure ('' when it can run)."""
    from rstools import workload
    files = work_inputs(state)
    for key, text, exts, _ft in WK_BOXES:
        what = file_label(text)
        if not files.get(key) and key not in WK_OPTIONAL:
            return f"Choose the {what}."
        for p in files.get(key, []):
            if not os.path.isfile(p):
                return no_file(p)
            if not p.lower().endswith(exts):
                return f"The {what} should be {' / '.join(exts)} files:\n{p}"
    try:
        periods = workload.parse_periods([str(state.get("wk_periods", "") or "")])
        workload.parse_weights(str(state.get("wk_weights", "") or ""))
        workload.parse_cutoffs(str(state.get("wk_cutoffs", "") or ""))
    except workload.WorkError as exc:
        return str(exc)
    if len(files["xml"]) < 2 and not periods:
        return "Choose two or more timetables' Attune XMLs, or name a scheme or period to count."
    return ""


def rsid_inputs(state: Dict[str, Any]) -> Dict[str, str]:
    """The RSID check's two files ('' for none)."""
    return {key: str(state.get(f"rs_{key}", "") or "").strip().strip('"') for key, *_r in RS_BOXES}


def check_rsids(state: Dict[str, Any]) -> str:
    """What stops the RSID check ('' when it can run)."""
    files = rsid_inputs(state)
    for key, text, exts, _ft in RS_BOXES:
        what, p = file_label(text), files[key]
        if not p:
            if key not in RS_OPTIONAL:
                return f"Choose the {what}."
            continue
        if not os.path.isfile(p):
            return no_file(p)
        if not p.lower().endswith(exts):
            return f"The {what} should be a {' / '.join(exts)} file:\n{p}"
    if state.get("rs_fill") and not files["file"].lower().endswith(".vpt"):
        from rstools.rsid import FILL_NEEDS_VPT
        return FILL_NEEDS_VPT
    if given_twice(list(files.values())):
        return ("The same file is chosen as the timetable and the earlier timetable.\nChoose the earlier one's own "
                "file, or leave that box empty.")
    return ""


def _weekdays(text: Any) -> Tuple[int, ...]:
    """The days chosen on a task's Days pills ('0' is Monday)."""
    return tuple(sorted(int(d) for d in set(str(text or "")) if d in dict(DL_DAYS)))


def relief_inputs(state: Dict[str, Any]) -> Dict[str, Any]:
    """The crew reliefs' files and choices, as rstools.crewstands.run takes them (the least stand in seconds)."""
    return {"xmls": unique(split_paths(str(state.get("kr_xml", "") or ""))),
            "weekdays": _weekdays(state.get("kr_days")), "operators": delay_operators(state.get("kr_ops", "")),
            "least": int(state.get("kr_least") or KR_LEAST[2]) * 60}


def check_reliefs(state: Dict[str, Any]) -> str:
    """What stops the crew reliefs ('' when they can be listed)."""
    get = relief_inputs(state)
    what = file_label(KR_BOXES[0][1])
    if not get["xmls"]:
        return f"Choose the {what}."
    for p in get["xmls"]:
        if not os.path.isfile(p):
            return no_file(p)
        if not p.lower().endswith(".xml"):
            return f"The {what} should be .xml files:\n{p}"
    return "" if get["weekdays"] else "Choose at least one day."


def crewcheck_inputs(state: Dict[str, Any]) -> Dict[str, List[str]]:
    """The crew print check's files, by box."""
    return {key: unique(split_paths(str(state.get(f"ck_{key}", "") or ""))) for key, *_r in CK_BOXES}


def check_crewcheck(state: Dict[str, Any]) -> str:
    """What stops the crew print check ('' when it can run)."""
    files = crewcheck_inputs(state)
    for key, text, exts, _ft in CK_BOXES:
        what = file_label(text)
        if not files[key]:
            return f"Choose the {what}."
        for p in files[key]:
            if not os.path.isfile(p):
                return no_file(p)
            if not p.lower().endswith(exts):
                return (f"The {what} should be {' / '.join(exts)} files:\n{p}" if key in CK_MULTI else
                        f"The {what} should be a {' / '.join(exts)} file:\n{p}")
    return "Choose one Attune XML: the timetable's LTP." if len(files["xml"]) > 1 else ""


def schedule_day(state: Dict[str, Any]) -> Optional[_dt.date]:
    """The date typed for the check against Network Rail's timetable (None when blank). ValueError in plain words
    when it cannot be read."""
    from rstools.statspack.period import PeriodError, parse_date
    text = str(state.get("nr_day", "") or "").strip()
    try:
        return parse_date(text, "date") if text else None
    except PeriodError as exc:
        raise ValueError(str(exc)) from None


def schedule_inputs(state: Dict[str, Any]) -> Dict[str, List[str]]:
    """The files of the check against Network Rail's timetable, by box."""
    return {key: unique(split_paths(str(state.get(f"nr_{key}", "") or ""))) for key, *_r in NR_BOXES}


def check_schedule(state: Dict[str, Any]) -> str:
    """What stops the check against Network Rail's timetable ('' when it can run): Network Rail's file is on this PC
    only when Live trains has fetched it or one is given."""
    from rstools.schedulecheck import ScheduleCheckError, source
    files = schedule_inputs(state)
    if not files["xml"]:
        return "Choose the Attune XML."
    for key, text, exts, _ft in NR_BOXES:
        for p in files[key]:
            if not os.path.isfile(p):
                return no_file(p)
            if not p.lower().endswith(exts):
                return f"The {file_label(text)} should be a {' / '.join(exts)} file:\n{p}"
    if len(files["file"]) > 1:
        return "Choose one SCHEDULE file."
    try:
        source((files["file"] or [""])[0])
        schedule_day(state)
    except (ScheduleCheckError, ValueError) as exc:
        return str(exc)
    return ""


def _typed_dates(state: Dict[str, Any], keys: Sequence[str]) -> Optional[Tuple[_dt.date, _dt.date]]:
    """A task's first and last dates as kept (None when both are blank). ValueError in plain words when one cannot be
    read."""
    from rstools.statspack.period import PeriodError, parse_date
    first, last = (str(state.get(k, "") or "").strip() for k in keys)
    if not first and not last:
        return None
    try:
        return parse_date(first, "first date"), parse_date(last, "last date")
    except PeriodError as exc:
        raise ValueError(str(exc)) from None


def _weeks_to_yesterday(today: Optional[_dt.date] = None) -> Tuple[_dt.date, _dt.date]:
    end = (today or _dt.date.today()) - _dt.timedelta(days=1)
    return end - _dt.timedelta(days=27), end


def cancel_dates(state: Dict[str, Any], today: Optional[_dt.date] = None) -> Tuple[_dt.date, _dt.date]:
    """The crew cancellations' first and last dates: those kept, else the four weeks to yesterday. ValueError in
    plain words when one cannot be read."""
    return _typed_dates(state, KC_DATES) or _weeks_to_yesterday(today)


def cancel_days(state: Dict[str, Any]) -> Tuple[int, ...]:
    return _weekdays(state.get("kc_days"))


def check_cancels(state: Dict[str, Any]) -> str:
    """What stops the crew cancellations ('' when they can be listed)."""
    try:
        first, last = cancel_dates(state)
    except ValueError as exc:
        return str(exc)
    if first > last:
        return DATES_WRONG_WAY
    return "" if cancel_days(state) else "Choose at least one day."


def late_dates(state: Dict[str, Any]) -> Optional[Tuple[_dt.date, _dt.date]]:
    """The late running report's first and last dates (None: every day kept). ValueError in plain words when one
    cannot be read."""
    return _typed_dates(state, LR_DATES)


def late_span() -> Tuple[_dt.date, _dt.date]:
    """The dates shown when none are chosen: the first and last days kept on this PC, else the four weeks to
    yesterday."""
    from rstools.livefeed.report import kept_dates
    return kept_dates() or _weeks_to_yesterday()


def late_days(state: Dict[str, Any]) -> Tuple[int, ...]:
    return _weekdays(state.get("lr_days"))


def check_late(state: Dict[str, Any]) -> str:
    """What stops the late running report ('' when it can be made)."""
    try:
        dates = late_dates(state)
    except ValueError as exc:
        return str(exc)
    if dates is not None and dates[0] > dates[1]:
        return DATES_WRONG_WAY
    return "" if late_days(state) else "Choose at least one day."


def tovr_inputs(state: Dict[str, Any]) -> Dict[str, str]:
    return {key: state[f"tv_{key}"].strip().strip('"') for key, *_r in TOVR_BOXES}


def section4_inputs(state: Dict[str, Any]) -> Tuple[str, List[str], str, List[str]]:
    """(xml, pdfs, vpt, others) from the boxes."""
    vpt = state["s4_vpt"].strip().strip('"')
    others = [p for p in unique(split_paths(state["s4_others"]))       # (the GTR VPT is not another operator's too)
              if not vpt or len(unique([p, vpt])) == 2]
    return state["s4_xml"].strip().strip('"'), unique(split_paths(state["s4_pdf"])), vpt, others


def associations_inputs(state: Dict[str, Any]) -> Dict[str, str]:
    return {key: state[f"as_{key}"].strip().strip('"') for key, *_r in ASSOC_BOXES}


# ------------------------------------------------------------------------------------------------------ summaries
def compare_summary(differences: int) -> str:
    return f"{plural(differences, 'difference')} found." if differences else "No differences found."


def section4_summary(res: Any, st: Any) -> Tuple[List[str], str, int]:
    """(the log lines, the summary, how many warnings need a look: section4.CheckResult.look) of a Section 4 check's
    result."""
    every = sum(1 for c in res.clashes if c.all_lines)
    lines = [f"{plural(len(st.possessions), 'possession row')} read; {res.checked:,} checked against the XML "
             f"(periods: {', '.join(p.name for p in res.periods) or 'none'})."]
    lines += [warned(w) for w in st.warnings + res.warnings]
    clashes = nonzero([(every, lambda n: "clash" + "es" * (n != 1) + " where every line is blocked"),
                       (len(res.clashes) - every, lambda n: "clash" + "es" * (n != 1) + " where only some lines are "
                        "blocked (check the line used)")])
    summary = (f"{plural(res.trains, 'train')} {agree(res.trains, 'runs', 'run')} in a Section 4 possession "
               f"window: {clashes}." if res.clashes else "No train runs in a Section 4 possession window.")
    if res.nothing():                         # (never 'No train runs...' of a check that checked nothing)
        summary = res.nothing()
    if res.by_line:
        summary += f" {plural(res.by_line, 'clash')} cleared by the running lines in the VPT."
    more = nonzero([(len(res.exempt), lambda n: "clash" + "es" * (n != 1) + " cleared by the possession remarks"),
                    (len(res.skipped), lambda n: "train" + "s" * (n != 1) + " not checked (runs as required or "
                     "MAINT)")])
    if more:
        summary += f" {more}."
    return lines, summary, len(res.look)


def readable_error(exc: BaseException, readers: bool = True) -> str:
    """A run's error for the window: the tool's own message (and, with `readers`, any file reader's or file check's:
    rstools.errors.own_words, the window's own list), else the error log's description (which keeps the details
    there)."""
    from rstools import errorlog
    from rstools.errors import own_words
    from .engine import TimetableRunError
    from .section4 import Section4Error
    if isinstance(exc, (TimetableRunError, Section4Error)) or (readers and isinstance(exc, own_words())):
        return str(exc)
    return errorlog.describe(exc)
