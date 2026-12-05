# Audit 3 (from 3.42.128)

Working notes for the third audit: changes since 3.42.111, the whole window, and every function. Removed when the
audit closes; open items then go to the README's *Known issues* or *Parked for later* in `CHANGELOG.md`.

IDs carry on from earlier audits (IMP-43, TEST-54 and UX-1 are the first new ones; BUG, SEC, DOC and PKG start at
1). Severity: high / medium / low / nit.

## Baseline

- Branch `claude/audit-3` from 3.42.128 (5b5b15b). Python 3.14.10, Tcl/Tk 9.0.4. PC: Ryzen 7 7800X3D, 2560 x 1440.
- Output baseline: every command-line mode run on the real test files with the 3.42.111 code and the 3.42.128 code
  (source trees, not the release exes), and the outputs compared cell by cell (values, fills, fonts, notes, merged
  cells, validations, conditional formats, sheet order; dates masked). Scripts kept outside the repo.

## Commits reviewed (v3.42.111..3.42.128)

| Commit | Subject | Checked |
|---|---|---|
| d34e04f | 3.42.112: smoother changes between tools | Start-up / change of tool: reviewed (BUG-1, BUG-5, PKG-1, IMP-43) |
| c1fc96a | 3.42.113: help tips share one set of bindings | Drawing / theme: reviewed (BUG-6 to BUG-10, IMP-44) |
| 578d6b0 | 3.42.114: focus outline restyles only the control reached with Tab | Drawing / theme: reviewed (BUG-6 to BUG-10, IMP-44) |
| b6be7fa | 3.42.114: quicker drawing; tips close when Live View moves | Drawing / theme: reviewed (BUG-6 to BUG-10, IMP-44) |
| fc60a84 | Live View closes help tips after it moves; leak test pointer-proof | Drawing / theme: reviewed (BUG-6 to BUG-10, IMP-44) |
| 7943a31 | Leak test: close help tips after the settling loop, not before it | Drawing / theme: reviewed (BUG-6 to BUG-10, IMP-44) |
| b956b05 | 3.42.115: Help > Measure drawing speed... | Measure drawing speed: reviewed (BUG-4) |
| 446f0da | 3.42.116: buttons and tick boxes draw in fewer calls | Drawing / theme: reviewed (BUG-6 to BUG-10, IMP-44) |
| 12577a1 | 3.42.117: plain layout frames; icon check stays in Tcl | Drawing / theme: reviewed (BUG-6 to BUG-10, IMP-44) |
| b0e22f7 | Live View: keep Tk's stale focus record pointing at the frame itself | Drawing / theme: reviewed (BUG-6 to BUG-10, IMP-44) |
| adc5f68 | 3.42.118: measure show_page step by step | Start-up / change of tool: reviewed (BUG-1, BUG-5, PKG-1, IMP-43) |
| 7bb986e | 3.42.119: repaint only the pages and the tools list on a change of tool | Start-up / change of tool: reviewed (BUG-1, BUG-5, PKG-1, IMP-43) |
| 10efb3b | 3.42.120: the change table drawn as one control (widgets.CheckGrid) | Self-drawn controls: reviewed against 3.42.111 (BUG-2, BUG-3, UX-1 to UX-4) |
| 5c3eb12 | Test the change table's keys through its handlers | Self-drawn controls: reviewed against 3.42.111 (BUG-2, BUG-3, UX-1 to UX-4) |
| 2c9553d | 3.42.121: days, formats and fleets drawn as pills (widgets.Pills) | Self-drawn controls: reviewed against 3.42.111 (BUG-2, BUG-3, UX-1 to UX-4) |
| 01f4d9c | 3.42.122: buttons drawn from an image their own height (3 calls, not 9) | Drawing / theme: reviewed (BUG-6 to BUG-10, IMP-44) |
| 11792e9 | Hold the mouse before moving the window off screen in the test | Tests / release notes only: reviewed |
| dd8fa02 | 3.42.123: text and drop-down boxes drawn from an image their own height | Drawing / theme: reviewed (BUG-6 to BUG-10, IMP-44) |
| 26f7eda | Track map test of other operators' files picks a Monday | Tests / release notes only: reviewed |
| 406ca5f | 3.42.123: section cards drawn in three bands (9 calls, not 20) | Drawing / theme: reviewed (BUG-6 to BUG-10, IMP-44) |
| 19e4d92 | 3.42.124: tools list, tick boxes and progress bar without empty draw calls | Drawing / theme: reviewed (BUG-6 to BUG-10, IMP-44) |
| 9dc2935 | Wording: one name for each task, box and folder; plain messages | Wording: reviewed against the Words rules; no output text changed (DOC-1) |
| 02da729 | Layout: line up labels and boxes, no jumps between tasks; 3.42.125 | Wording: reviewed against the Words rules; no output text changed (DOC-1) |
| 40894b4 | Test: find Days to check by its text, not its grid row | Tests / release notes only: reviewed |
| 7e5f58b | Cards: a middle wide enough for a full-screen Run card | Drawing / theme: reviewed (BUG-6 to BUG-10, IMP-44) |
| 33c22ab | Live View: the key of colours drawn as one control; plain frames for the toolbar and panes | Self-drawn controls: reviewed against 3.42.111 (BUG-2, BUG-3, UX-1 to UX-4) |
| de06e63 | Plain frames for the scroll pages and the colour picker | Drawing / theme: reviewed (BUG-6 to BUG-10, IMP-44) |
| 5110b31 | 3.42.126: fewer controls in Live View, plain frames, wide cards in one piece | Drawing / theme: reviewed (BUG-6 to BUG-10, IMP-44) |
| f6159c6 | Test: change themes through the app, so a focus event can't undo it | Tests / release notes only: reviewed |
| e8d0caa | 3.42.127: steadier drag-and-drop test; layouts checked at every text size | Tests / release notes only: reviewed |
| 22d151b | Load less at start-up: web code, traceback and tkdnd's platform queries | Start-up / change of tool: reviewed (BUG-1, BUG-5, PKG-1, IMP-43) |
| ce1d4be | Build the tools not shown at start-up a part at a time | Start-up / change of tool: reviewed (BUG-1, BUG-5, PKG-1, IMP-43) |
| 5b5b15b | 3.42.128: quicker start, window answers at once | Start-up / change of tool: reviewed (BUG-1, BUG-5, PKG-1, IMP-43) |
| b465624 | Import each tool's window code by name, so the exe bundles it | Start-up / change of tool: reviewed (BUG-1, BUG-5, PKG-1, IMP-43) |

## Findings

| ID | Area | Where | Severity | What | Status |
|---|---|---|---|---|---|
| BUG-1 | Start-up | `gui.py` `_make_rest`, `_make_tab` | medium | A tool whose build fails part-way (e.g. a hand-edited rules index with a bad possession count, read by `show_rule_set`) keeps its dead build steps: choosing it gives "Unexpected error: 'timing'" every time, and F5, Esc and Saved settings fail on every tool (`_tabs()` reads all three). | fixed |
| BUG-2 | Self-drawn controls | `widgets.py` `CheckGrid._left`, `Pills._left` | medium | After the mouse leaves and comes back over a part with no tip, the last tip shows again, placed under the keyboard cursor's row or pill. | fixed |
| UX-1 | Self-drawn controls | `widgets.py` `Pills._draw` | medium | The pills' focus outline is drawn over the pill's own 2 px edge: in high contrast it can't be seen. | fixed |
| UX-2 | Self-drawn controls | `widgets.py` `Pills._image` | low | Greyed ticked and greyed unticked pills look almost the same (fills about 1.1:1). Shows on Live View's days and Stats Pack's days in mileage mode. | fixed |
| BUG-3 | Self-drawn controls | `widgets.py` CheckGrid / Pills `_draw` | low | `focus_get()` unguarded (raises KeyError with focus in a drop-down list); CheckGrid's queued redraw runs after the control is destroyed. | fixed |
| UX-3 | Self-drawn controls | `widgets.py` Pills keys | low | Up / Down move along the row like Left / Right instead of to the line above / below; Shift+Tab into pills starts at the first, not the last. | fixed |
| UX-4 | Self-drawn controls | `widgets.py` Pills / CheckGrid | low | Keyboard users lost the per-pill tip (e.g. the station book's SX tip when reached with Tab). | fixed |
| PKG-1 | Start-up | `gui_shell.require_tkdnd` | low | The quicker tkdnd load never applies in the exe: it needs `tkdnd/win-x64`, and the exe keeps only `win-x64-tcl9`. Drag and drop works; the 40 ms isn't saved. | fixed |
| BUG-4 | Measure drawing speed | `gui_timing.py`, `gui_dialogs.py` | low | Closing the window during the measurement writes a misleading traceback and raises again from the error dialog; a second measurement can start inside the first and zero its numbers. | fixed |
| BUG-5 | Start-up | `gui.py` `_make_tab` / `_grow_for_tabs` | low (unverified) | A tool built late that grows the window does so while painting is held, so newly exposed edges may be left unpainted. | fixed |
| IMP-43 | Start-up | `gui_shell._tabs` | nit | Esc, F5 and Saved settings build every unfinished tool at once (about 0.6 s in the first second). | fixed |
| BUG-6 | Theme | `theme._caption` | medium (latent) | Since the shared tip bind tag (3.42.113), a caption's tip opened with a click, Enter or Space is hidden again at once by the tag's key / click handlers. No caption is used in the app today. | fixed (bindings return "break"; test) |
| BUG-7 | Theme | `theme._indicators`, `icons.refresh` | medium | With *Use Windows setting*, a change of Windows accent alone redraws buttons but not tick boxes, radio dots, the change table or accent icons (their image keys left the accent out). Also in 3.42.111. | fixed |
| BUG-8 | Theme | `theme.py` element tags | low | The card's border size wasn't in the element names, so at some odd scalings (e.g. 166 % against 167 %) a card element made for one border was reused with another's images. | fixed |
| BUG-9 | Theme | `theme.keyboard_focus` | nit | The control last reached with Tab kept its closed dialog in memory until the next click or Tab. | fixed (weak reference) |
| BUG-10 | Theme | `widgets.ScrollPage` docstring | nit | `\b` in the docstring was a backspace character. | fixed |
| IMP-44 | Theme | `theme.py` box images | nit (latent) | Box images are named by their rank among the heights in use, not by height; harmless while every box is one height (checked at every scaling, size and theme). | left (noted) |
| BUG-11 | Section 4 check (output) | `timetable/section4.check` | high | Places are matched to the XML by name, so "Reedham Station Area" (EA1470 Norwich to Lowestoft) matched REEDHMS, Reedham in Surrey: 18 false clashes for 2P75BV / 2P77BR in the Dec 26 SNGX check. Also in 3.42.111. Reported to the owner. | fixed in 3.42.131 (owner's OK: "Yes, go ahead") |
| IMP-45 | Timetable compare (output) | `timetable/compare.py` | low | Comparing two timetable periods marks every paired train as changed, as the From / Until dates always differ (5,852 of 5,852 for May 26 against Dec 26). An option to leave the dates out would make "unchanged" useful. | for the improvements list |
| UX-5 | Inputs | `TrainPlanningTools.py` stationbook | medium | `--station "London Bridge [10-15]"` (the form the help shows) was refused after the whole XML was read. | fixed |
| UX-6 | Inputs | `TrainPlanningTools.py` timetable | medium | `--lists A --vs B C` dropped C silently. | fixed |
| UX-7 | Inputs | `stock_book.py`, `stock_drop.py` | low | Station book: platforms checked only inside the run; a ";" in the platforms box split the station list; `.docm` F3 prints hidden. | fixed |
| UX-8 | Inputs | `statspack/gui_tab.py` | low | Stats Pack refused `.xlsm` packs (Live View takes them). | fixed |
| UX-9 | Inputs | several | low | Left for the improvements list: the station book window takes no VPT as its main file (the CLI does); the berthing round's colour defaults to yellow in the window, green on the command line; F3 prints not offered for berthing / other operators / platform workings; Stats Pack mileage month, capacity names and flag threshold checked later or less than on the command line; the same file in both boxes not refused in Stats Pack and Live View; the timetable CLI checks no file types up front. | open (improvements) |
| UX-10 | Run messages | `timetable/engine.py`, `TrainPlanningTools.py`, `associations/engine.py` | nit | Counts without thousands separators or with the wrong plural ("5852 changed", "notes on 1 tracker rows"). | fixed |
| PKG-2 | Packaging | `TrainPlanningTools.py` selftest, spec | high (caught before release) | A local 3.42.128 build crashed on opening ("No module named 'rstools.timetable.gui_tab'"): the tools were loaded through `importlib`, and every test runs from source while the exe smoke tests are command-line only. Found and fixed by the releasing session (direct imports, hygiene test). `collect_submodules("rstools")` does list the three modules now; most likely they were skipped while the shared `.venv` was being rebuilt. The exe's `selftest` (run by the workflow and `build_windows.bat`) now opens the app's window and builds every tool. | fixed in 3.42.131 |
| BUG-12 | CWN compare (output) | `cwn_compare/compare.py` `match_blocks` | high | A day variant that stops running (2N80BS ThO, with MO and FO carrying on) was taken as merged into the closest variant: the unchanged Friday row was marked with Thursday's platform and inward time as changes, and nothing said Thursday no longer ran. Found by editing a copy of the real SX May 27 Proof 2 CWN. Also in 3.42.111. Owner approved the fix. | fixed |
| UX-11 | CWN compare (command line) | `TrainPlanningTools.py` | low | A CWN comparison ended by printing a raw Python dict (`{'cwn': ..., 'changes': 44, ...}`). Also in 3.42.111. | fixed |
| UX-12 | Berthing compare (output) | `berthing/compare.py` | nit | A removed cell's *Was* text drops the old *L* count marker while an added cell keeps it (the marker itself is not counted as a change, by design). | left (output wording) |
| UX-13 | Keyboard | `widgets._watch_tab` | high | Shift+Tab moved nowhere anywhere in the app: a `<Shift-KeyPress-Tab>` binding on the 'all' tag (timing Tab presses for help tips, since the UI audit around 3.42.97) outranked Tk's own `<<PrevWindow>>`. Found in the keyboard-only walk on the real screen. | fixed |
| DOC-1 | Wording | `live/specs.run_label`, README | low | Live View's run button says *Compare* for the two *Add...* tasks (Stock Tools says *Add round* / *Add changes to chart*); the README still says *data folder* in three places. | fixed |

## Other checks

- Pictures of every tab and window (light, dark, high contrast; 100 % and 150 %), 3.42.111, 3.42.128 and now:
  against 3.42.128 the only changes are the pills (room for the focus ring, filled greyed pills) and the version.
  The changes since 3.42.111 are the intended ones of 3.42.112-128 (pills, change table, wording, layout).
- `trackmap_check.py check` on the real books and timetables: no change.
- Damaged-input test: 450 randomly damaged excerpts of real XML, VPT and CIF files, each read or refused with a
  plain message; no unexpected error.
- Exe built locally (`build_windows.bat`): tests, SBOM check and smoke tests pass.
- On the owner's screen (with their OK): keyboard-only walk through Stock Tools (Tab order, focus outline, the
  pills' ring and arrows, the change table, tips), Ctrl+2 to Ctrl+4, F1 (guide at the tool's section), Esc, F5
  with no files, Alt+H; the window moved to the second display and redrawn. Pictures at 200 % on the hidden
  desktop (`ui_snapshots.py --scaling 200`): nothing cut off. `draw_timing.py`: 5-7 ms to change tool, 12-19 ms
  to draw a page, as before. Not done: two displays at different scalings (would mean changing Windows display
  settings) and memory after an hour.

## Output accuracy

| Output | How it was checked | Result |
|---|---|---|
| CWN compare (real SX May 27 Proof 2) | A re-saved copy (no edits) against the original; then a copy with 6 known edits (time, platform, unit, days, destination, a variant removed) | 0 changes for the copy. Each edit found exactly, nothing else on its tab, after the BUG-12 fix (a removed variant now reads "No longer runs on Thursday") |
| Reorder (real SX, SO, SUN May 27 Proof 2) | Every row of every tab kept, only the order changed | SX: all 65,251 rows on 120 tabs kept, 110 tabs reordered as reported; SO and SUN already in order (no copy saved, as the app said) |
| Berthing chart compare (real May 27 and Summer 27 Proof 1) | Independent cell-by-cell comparison of the two charts against the change report | All 93 reported changes are real differences; the rest are the cover note, the count formulas and the old *L* marker, left out by design |
| Stats Pack, unit / capacity reports, mileage | The TRENT prints added are VehicleLayout23; the app reads VehicleLayout29 only | not checked: needs VL29 prints |
| Every command-line mode with real inputs (18 runs: station books x4, berthing x6, Section 4 x2, VPT compare, associations, stats pack compare, reorder, CWN compare) | 3.42.111 against 3.42.128, cell by cell | identical |
| Station book, Brighton and London Victoria (Dec 26 SNGX XML) | Independent reader (regex over the XML, not the app's parser): every departure per day group, and every passenger row's calling points and public times | every XML departure is in the book; 1,543 of 1,543 rows' calling points and times match. Trains just after midnight go on the previous day's sheet (by design); `N` stops are left out of public calls; arrivals with no public time are rounded up |
| Berthing chart, SNGX built-in layout (Dec 26 SNGX XML) | Independent count of unit diagrams ending each night at each sheet's TIPLOCs (raw XML) against the units on each FINISH column (coupled units counted, units standing all day left out) | every sheet matches on all 7 nights. `MAINT` diagrams are rightly left off; Lovers Walk depot has no sheet in the traffic layout (by design) |
| Timetable compare, May 26 VPT against Dec 26 VPT | Summary counts read back; sample of trains | correct, but every paired train counts as changed because the From / Until dates differ between timetable periods (see IMP-45) |
