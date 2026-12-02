# Associations, RSIDs and short dwells - design

Status: draft for the owner's approval (2026-12-02). Real files still to come: fresh XML + VPT for May 26, Dec 26
and May 27, the May 26 tracker workbook, and a PIF and CIF from Attune.

## Why

Southern's planners keep TPS associations (passenger attaches and detaches) and RSIDs up to date by hand for every
new timetable, using a tracker workbook (one per timetable: SX, SO and Sun tabs and an RSID plan tab) as the check
sheet. TPS cannot import associations, so every change has to be found and keyed by hand, and mistakes are only
found later. The tool finds, for each new timetable, every association to create, delete or amend, every RSID that
is missing or wrong, and every split whose dwell must be lengthened before TPS will accept the association, and it
writes the next tracker workbook with all of it flagged.

## Goals

1. **Association changes** between the previous timetable and the new one: new, removed, changed in the
   association itself, and timing changes only (for information).
2. **RSID check** for every train in an en-route attach or detach.
3. **Short dwell check** for splits.
4. **The tracker workbook as the base**: each run reads the previous base and writes the new one in the same layout,
   with changes and issues flagged on it; that output is the next run's base.
5. **Cross-check** of the joins and splits found in the unit diagrams against the diagrams' ATTTT / DETTT marks.
6. **Issues in the tracker itself** (the first run especially): rows that disagree with the timetable files.

## Non-goals

- Operating (non-passenger) associations, NP (next working) associations, and empty stock moves.
- Attaches or splits that are not en route: two trains that both end somewhere and form a new train there, or
  portions that start or finish together.
- Writing to TPS or to Attune. The tool only reports.
- STP: only the LTP plan (L, with Attune drafts counted as LTP) is compared.

## Anti-goals (would make it a failure even if it runs)

- A change hidden: any association in the files but not on the base, or on the base but gone from the files, must
  be listed. When unsure, list it as an issue rather than leave it out.
- The planner's own notes and layout lost: the base's rows, notes and grey "no longer exists" rows carry over.
- Real timetable data committed to the repository: tests use synthetic fixtures only.

## The terms

- **Attach (ATT)**: a passenger train ends at a station and its units join a passenger train already running
  through it. The train that carries on is the **through** (main) train, portion 1; the one that ended is the
  **attaching portion**, portion 2.
- **Detach (DET)**: a passenger train running through a station leaves units there, and those units start another
  passenger train from that station (including the Eastbourne case: one half detaches, the other carries on). The
  train that carries on is the through train (portion 1), the one that starts is the detaching portion (portion 2).
- **Passenger**: a headcode of class 1, 2 or 9 on both trains (owner's scope: passenger only; class 5 empty stock is
  out). *Builder's call, to confirm against the real files.*
- **RSID**: four characters in the VPT train header (field 35, e.g. `4313`) and the portion (field 44, `1` or `2`).
  NRS builds `SN` + RSID + `01` / `02` / `03` from them. Plan (from the tracker's RSID plan tab): 1st digit day and
  direction (1 SX up, 2 SX down, 3 SO up, 4 SO down, 5 Su up, 6 Su down); 2nd digit the station (1 no split or
  attach, 2 HHE, 3 HRH, 4 WRH, 5 EBN, 6 TBD, 7 BAA, 8 LEW, 9 PUR, 0 RDH); 3rd and 4th digits in order only.

## Inputs, per timetable

- The **Attune XML** (unit diagrams: who joins whom, where, when, in which order; trains' legs and times).
- The **VPT** (RSID and portion; CRS codes for each train's origin and destination, used to turn TIPLOCs into the
  tracker's three-letter codes; legs and dwells).
- Optional **PIF / CIF** from Attune, if one of them records the dwell at a train's starting point (see Short
  dwells). *To confirm when the files arrive.*
- The **base tracker workbook** (the previous timetable's output, or the hand-made May 26 sheet for the first run).

Both XML and VPT are needed: the XML has no RSIDs and the VPT has no unit diagrams. They must be the same timetable
(the tool checks the dates overlap and says so if not).

## The runs

1. **Baseline (May 26)**: the hand-made May 26 tracker + the May 26 XML and VPT. No "previous timetable": the
   output lists where the tracker and the files disagree (missing associations, ones that no longer exist, wrong
   RSIDs, short dwells) and writes the May 26 base with its extra columns filled in (below).
2. **Each later timetable** (Dec 26 against the May 26 base, May 27 against the Dec 26 base, ...): the base + the
   new XML and VPT. Association changes are found against the base; RSID, short dwell and cross-check issues
   against the new files.

The base carries everything the next run needs, so the previous timetable's own XML and VPT are not needed again.

## Approaches

1. **Find joins and splits in the unit diagrams** (chosen). A unit that ends one passenger train at a station and
   next works a passenger train that runs through it is an attach; a unit that leaves a train running through a
   station and next starts a passenger train there is a detach. Gives both trains, the station, times and the unit
   order, with nothing extra from the planner.
2. Use only the ATTTT / DETTT marks: simpler, but a mark sits on one diagram without naming the partner train, and a
   missing mark would hide an association.
3. **Option 1 with the marks as a cross-check** - the owner's pick: option 1, plus a list of joins or splits with no
   mark and marks with no join or split, to catch slips in Attune.

## How it works

### Finding associations (from the XML)

- Read trains and unit diagrams through `rstools.attune_xml.records` (the one reader; no second copy).
- For each LTP diagram, walk consecutive moves at the same station: the attach and detach rules above. One
  association per (category, station, through train, portion train), with the days it runs (the union of the
  diagrams' days on which it happens; a weekday-only subset such as MO is kept and flagged, see the tabs below).
- Record for each: both trains' ids, the station (TIPLOC and three-letter code), each train's time there (arrival
  of the one that ends or the through train, departure of the one that starts or carries on), the platform, the
  unit order before and after (front / rear), and the **date indicator** (S, N or P: whether the portion's time
  there is the same day as the through train's, after midnight continuation with `rstools.clock.unroll`).
- Times past midnight follow the project rule (`clock.unroll`); days from `rstools.days`.

### Association changes (new files against the base)

Matched on (category, station, through headcode, portion headcode) and days; headcodes are the four characters the
tracker uses.

- **New**: in the files, not on the base -> create in TPS.
- **Removed**: on the base (live), not in the files -> delete in TPS; the row goes grey italic.
- **Changed in the association itself** -> amend in TPS: a different partner train, the through and portion trains
  the other way round, a different station, different days, or a date indicator that changed (a retiming across
  midnight).
- **Renumbered**: a removed and a new one at the same station, same category, days overlapping and times within
  a few minutes -> shown as one renumbering, not a removal plus a new one.
- **Timing changes only** (information): the trains' times at the station moved, but nothing in the association
  did. Also a front / rear swap of the portions (the unit order at the station reversed), which TPS associations do
  not carry but the planner may want to know about.

### RSID check (from the VPT)

For every train in a live association, on its days:

- RSID missing (blank) or not four digits; portion missing.
- Portion wrong: the through train must be 1 and the attaching / detaching portion 2.
- The two portions' RSIDs differ.
- The RSID does not follow the plan: 1st digit against the train's days and direction, 2nd digit against the
  station. Direction (up / down) is taken from the base row where it exists; for a new association it is *the
  builder's call* (for example from the train's direction towards / away from London) and flagged if unsure.
- Two trains with the same RSID and portion on the same day (date ranges overlapping).
- A train with an attach/detach-style RSID (2nd digit not 1, or portion 2) that is in no association (left over).
- The RSID differs from the base row's (a change to record), and the base row's RSID digits differ from the VPT
  (this catches the grey column A digits seen on the May 27 sheet).

### Short dwells (splits)

For a detach to be accepted by TPS, the detaching portion's arrival at the split station (its departure there
minus its starting dwell) must be no later than the through train's departure. TPS and Attune give a starting
dwell of one minute. The check lists each detach where the portion's departure is more than one minute after the
through train's, and the dwell it needs: the portion's departure minus the through train's departure (e.g. 12:06
against 12:03 -> 3 minutes).

- The dwell actually set is taken from the PIF or CIF if either records it, else one minute is assumed and the
  report says so. *To settle when the files arrive.*
- Attaches: the owner's note covers splits only. *Open: whether attaches have an equivalent rule.* Until then,
  splits only.

### Cross-check (marks)

Joins or splits found in the diagrams with no ATTTT / DETTT mark on any of their diagrams at that station and time,
and marks with no join or split found. Information, not an error.

## The output workbook

Written with the project's writers (unique name, atomic write, `clean_cell` on all copied text):

- **SX, SO, Sun tabs**: the tracker's layout - columns A-D the RSID digits, E-F the portion (`0` + `1` / `2`), G
  headcode, H partner headcode (`X` on MAIN rows), I time (the train's departure from its origin, `hh.mm`), J from,
  K to, L location, M days, N MAIN / ATT / DET, O the planner's notes (kept). Each association is a MAIN row for the
  through train and an ATT or DET row for the portion. Removed ones in grey italics (kept, as the tracker does).
  Rows run on only some weekdays go on the SX tab with their days written out.
- **Flags on those tabs**: a fill colour and a short note in a new column for new, changed, removed, renumbered,
  RSID issue and short dwell, with a key at the top.
- **Extra columns** to the right (grouped and collapsed): station TIPLOC, partner's full id, times at the station,
  platform, unit order, date indicator, the timetable it was found in. These let the next run work from the
  workbook alone.
- **Changes** tab (the TPS to-do list): new, removed, changed, renumbered, then timing changes only.
- **RSID issues**, **Short dwells**, **Cross-check** and **Tracker issues** tabs.
- **SN RSID Plan** tab carried over from the base unchanged.

## Where it lives

- Backend: `rstools/associations/` (find, compare, rsid, dwell, tracker read / write, engine). No `tkinter`.
- Window: a new part of the Timing Tools tab (base workbook, XML, VPT, optional PIF / CIF, Run).
- Live View: a matching mode in `rstools/live/adapters.py` and `rstools/live/gui_tab.py` showing the changes.
- Command line: `TrainPlanningTools.exe associations --base BASE.xlsx --xml NEW.xml --vpt NEW.vpt [--pif FILE]
  [--cif FILE] [--out FOLDER] [--name NAME]`, with exe smoke tests in the workflow and `build_windows.bat`.
- The user guide section in `rstools/guide.py`; the flags in the README.

## Constraints

- The project rules in `CLAUDE.md`: one reader per thing (`attune_xml`, `vpt`, `clock`, `days`), Office inputs
  checked with `check_office_file`, XML through `safexml`, size limits in `limits.py`, outputs never overwritten,
  deterministic output.
- Tests synthetic only. The real files stay outside the repository; the first run against them is checked by hand
  with the owner, and what it finds in the May 26 tracker is reported to the owner before anything is taken as
  right.

## Calls made for the builder (from reading the tracker and the files)

- **Reading a hand-made base**: a row is "no longer exists" when its headcode cell is in grey font (`7F7F7F`) or
  italic; colour on other cells alone (the grey column A digits) does not grey the row. MAIN rows name no partner
  (`X`), so a MAIN row is paired with the ATT / DET row on the same tab whose partner (H) is the MAIN row's headcode
  (G), at the same location (L). A through train with two associations has two MAIN rows.
- **Time column**: the train's own departure from its origin (checked: the May 27 tracker's times match the VPT's
  origin times).
- **Date ranges**: a timetable can hold more than one version of a train (different date ranges). An association
  is kept when it runs in any of them; one that runs in only some of the date ranges is listed as an issue with the
  dates, since TPS associations carry dates.
- **Station codes**: three-letter codes come from the VPT's origin / destination CRS fields; any station not found
  there is shown as its TIPLOC and listed as an issue.

## Left to the builder

- The exact passenger headcode classes (1, 2, 9 proposed) once checked against the real files.
- Direction for a new association's RSID first digit.
- The renumbering time window (a few minutes).
- The colours and wording of the flags.
- How a base made by hand (no extra columns) is matched: by headcodes, days and station from columns G-N.

## Open, waiting on the owner's files

- Whether the PIF or CIF records the starting dwell.
- Whether attaches have a dwell rule like splits.
