# Associations, RSIDs and short dwells - Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.
> (The owner asked for it to be built in this session: native execution.)

**Goal:** For each new timetable, list the passenger attach / detach associations to create, delete or amend in
TPS, check their RSIDs and split dwells, and write the next tracker workbook with all of it flagged.

**Architecture:** A backend package `rstools/associations/` reads the Attune XML (unit diagrams, through
`rstools.attune_xml.records`) and the VPT (RSIDs, through `rstools.timetable.vpt`), finds the en-route joins and
splits, compares them with the base tracker workbook, and writes the output workbook. The window (Timing Tools),
the Live View and the command line all call one engine function.

**Tech Stack:** Python 3.14, openpyxl (through the app's loader and `xlsave`), tkinter for the window, pytest.

**Spec:** `docs/superpowers/specs/2026-12-02-associations-design.md`

## Global Constraints

- Passenger: headcode class 1, 2 or 9 on both trains; LTP plan only (`L`, and Attune drafts `D`).
- RSID plan: 1st digit 1 SX up, 2 SX down, 3 SO up, 4 SO down, 5 Su up, 6 Su down; 2nd digit 1 none, 2 HHE, 3 HRH,
  4 WRH, 5 EBN, 6 TBD, 7 BAA, 8 LEW, 9 PUR, 0 RDH. Portion 1 through, 2 attaching / detaching.
- Split dwell: the portion's departure minus the through train's departure, when more than the 1-minute default.
- Project rules (`CLAUDE.md`): one reader per thing, `check_office_file` / `safexml`, `clean_cell` on copied text,
  `unique_stem` + atomic save, deterministic output, no `tkinter` in the backend, synthetic tests only.

## Review Focus

1. A base tracker with blank rows, merged notes, a stray value in an unused column or a row whose days do not
   match its tab: read without error, the odd row listed under Tracker issues.
2. A train running past midnight (a split at 00:10 of a train that left at 23:40): times unrolled, dwell and date
   indicator right.
3. The same headcode in several date-range versions in one timetable (BS twice): one association, its days the
   union, a version without it listed.
4. A VPT or XML from a different timetable from the other (dates not overlapping): refused with a message.
5. An association whose station has no CRS in the VPT: shown by TIPLOC and listed, not dropped.

---

### Task 1: Find the joins and splits (`rstools/associations/find.py`)

- Produces: `Assoc` dataclass (`kind` "ATT"/"DET", `tiploc`, `through` and `portion` train ids, `days`
  frozenset 0=Mon, `through_time` / `portion_time` seconds (through: its time at the station; portion: arrival
  for ATT, departure for DET), `order_before` / `order_after` unit lists, `marked` bool); `find(path, log) ->
  (List[Assoc], List[str] cross_check)`.
- Tests (`tests/test_associations.py`, synthetic XML built in the test): an attach and a split are found with both
  trains, station, times and days; a portion starting at the through train's origin, both trains ending together,
  and a class 5 partner are not; an unmarked join is in the cross-check list.

### Task 2: RSIDs and stations from the VPT (`rstools/timetable/vpt.py`)

- Produces: `headers(path) -> Dict[str, List[Header]]` (Header: id, days, valid from / until, plan, rsid, portion,
  origin TIPLOC + CRS + time, dest TIPLOC + CRS + time, first-leg departure) reusing `_records`.
- Tests: a synthetic VPT's RSID (field 35) and portion (field 44) and CRS fields are read.

### Task 3: The tracker workbook (`rstools/associations/tracker.py`)

- Produces: `Row` (tab, row number, rsid, portion, headcode, partner, time, from, to, location, days, kind, note,
  live, extra columns); `read(path) -> Tracker`; `write(rows, issues, changes, plan_tab_source, out)`.
- Tests: a synthetic tracker (made in the test with openpyxl, grey italic rows, a SUN row on the SO tab) reads back;
  the written workbook has the tabs, flags and extra columns, and reads back as a base with the extra columns.

### Task 4: Compare and check (`rstools/associations/check.py`)

- Produces: `changes(base, found) -> List[Change]` (new, removed, changed, renumbered, timing only);
  `rsid_issues(found, headers, base)`; `short_dwells(found)`; `tracker_issues(base, found, headers)`.
- Tests: each change kind and each RSID rule from the spec on synthetic data; the 12:06 against 12:03 split needs
  3 minutes; a 1-minute gap needs nothing.

### Task 5: Engine, errors, command line

- `rstools/associations/engine.py`: `run(base, xml, vpt, out_dir="", name="", log=print) -> Result`;
  `AssociationsError` added to `rstools.errors.user_errors`.
- `TrainPlanningTools.py associations --base --xml --vpt [--out] [--name]`; smoke test in the workflow and
  `build_windows.bat`; README flags; `COMMANDS`.
- Tests: a whole synthetic run end to end; the CLI refuses a missing file before reading.

### Task 6: Window and Live View

- Timing Tools: a task "Associations and RSIDs" (base, XML, VPT boxes) beside the Section 4 check.
- Live View: an `associations` mode in `rstools/live/adapters.py` / `gui_tab.py` showing the changes.
- User guide section in `rstools/guide.py`.
- Tests: the task runs from the tab on synthetic files; the Live View mode lists a new and a removed one.

### Task 7: Real files and release

- Run the May 26 baseline and Dec 26 against it on the owner's real files (outside the repository), compare the
  Dec 26 output with the owner's hand-made Dec 26 tracker, and report what differs and what looks wrong in the
  trackers. Full checks, version bump, README history, push, watch the build.
